"""Decode and evaluate overlapping audio windows on one global frame grid."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

from .script import EQUIVALENT


MODEL = "jonatasgrosman/wav2vec2-large-xlsr-53-arabic"
REVISION = "af46c2d8531b8dcbb5e23b952f739b372c2e5d2d"
RATE = 16_000


@contextmanager
def decoded_audio(source):
    """Decode a local path or an HTTP(S) URL to seekable mono PCM."""
    address = str(source.resolve()) if isinstance(source, Path) else str(source)
    with tempfile.TemporaryFile() as pcm:
        command = ["ffmpeg", "-nostdin", "-v", "error", "-i", address,
                   "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"]
        try:
            run = subprocess.run(command, stdout=pcm, stderr=subprocess.PIPE)
        except FileNotFoundError as exc:
            raise ValueError("Для чтения аудио нужен ffmpeg") from exc
        if run.returncode:
            raise ValueError(f"ffmpeg: {run.stderr.decode(errors='replace').strip()}")
        length = pcm.tell() // 2
        if length == 0:
            raise ValueError("Пустая аудиодорожка")
        yield np.memmap(pcm, dtype="<i2", mode="r", shape=(length,))


@dataclass(frozen=True)
class FrameGrid:
    stride: int
    receptive: int

    def count(self, samples):
        return max(0, 1 + (samples - self.receptive) // self.stride)

    def sample_at(self, frame):
        # Midpoint between the centres of neighbouring receptive fields.
        return frame * self.stride + (self.receptive - self.stride) // 2


def windows(n_frames, grid, core_frames, context_frames):
    for first in range(0, n_frames, core_frames):
        last = min(first + core_frames, n_frames)
        left = max(0, first - context_frames)
        right = min(n_frames, last + context_frames)
        samples = slice(left * grid.stride, (right - 1) * grid.stride + grid.receptive)
        yield samples, slice(first - left, last - left), slice(first, last)


class Alphabet:
    """Pool acoustic probabilities for the writing used in the transcript."""

    def __init__(self, vocab, blank, delimiter, size):
        by_id = {i: token for token, i in vocab.items()}
        groups = {}
        for i in range(size):
            token = by_id.get(i, "")
            if i == blank or (token != delimiter and (len(token) != 1 or not token.isalpha() or token == "ـ")):
                token = ""
            groups.setdefault(token.translate(EQUIVALENT), []).append(i)
        self.vocab = {token: i for i, token in enumerate(groups)}
        self.groups = list(groups.values())
        self.blank = self.vocab[""]

    def pool(self, log_probs):
        # The model emits short vowels independently. They are painted with
        # the base glyph, so they may occupy a blank between written targets.
        return np.stack([np.logaddexp.reduce(log_probs[:, ids], axis=1)
                         for ids in self.groups], axis=1)


def checkpoint(model_id, cache, offline):
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    if Path(model_id).is_dir():
        return model_id
    options = {"repo_id": model_id, "cache_dir": str(cache),
               "allow_patterns": ["*.json", "*.safetensors", "pytorch_model*.bin"]}
    if model_id == MODEL:
        options["revision"] = REVISION
    try:
        snapshot = Path(snapshot_download(local_files_only=True, **options))
        required = ("config.json", "preprocessor_config.json", "vocab.json")
        if (all((snapshot / file).is_file() for file in required)
                and (any(snapshot.glob("*.safetensors")) or any(snapshot.glob("pytorch_model*.bin")))):
            return snapshot
    except LocalEntryNotFoundError:
        pass
    if offline:
        raise ValueError(f"В {cache} нет полного комплекта весов {model_id}. Первый запуск требует сети")
    return snapshot_download(**options)


class AcousticModel:
    def __init__(self, model_id, device, cache, offline):
        import torch
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

        mps = torch.backends.mps.is_available()
        self.device = ("mps" if mps else "cpu") if device == "auto" else device
        if self.device == "mps" and not mps:
            raise ValueError("PyTorch не видит MPS. Используйте --device cpu или auto")
        print(f"Модель {model_id} · устройство {self.device}", file=sys.stderr, flush=True)
        source = checkpoint(model_id, cache, offline)
        self.processor = Wav2Vec2Processor.from_pretrained(source, local_files_only=True)
        self.net = Wav2Vec2ForCTC.from_pretrained(source, local_files_only=True).eval().to(self.device)
        config = self.net.config
        if self.processor.feature_extractor.sampling_rate != RATE or getattr(config, "add_adapter", False):
            raise ValueError("Нужна Wav2Vec2 CTC с частотой 16 кГц и исходной сеткой свёрток")
        stride, receptive = 1, 1
        for step, kernel in zip(config.conv_stride, config.conv_kernel, strict=True):
            receptive += (kernel - 1) * stride
            stride *= step
        self.grid = FrameGrid(stride, receptive)
        tokenizer = self.processor.tokenizer
        self.delimiter = tokenizer.word_delimiter_token
        vocab = tokenizer.get_vocab()
        if config.pad_token_id is None or config.pad_token_id != tokenizer.pad_token_id or self.delimiter not in vocab:
            raise ValueError("В словаре модели не согласованы CTC blank и разделитель слов")
        self.alphabet = Alphabet(vocab, config.pad_token_id, self.delimiter, config.vocab_size)

    def emissions(self, pcm, chunk_seconds):
        import torch

        grid = self.grid
        count = grid.count(len(pcm))
        if count == 0:
            raise ValueError("Выбранный фрагмент короче одного кадра модели")
        results = np.empty((count, len(self.alphabet.groups)), dtype=np.float32)
        core = max(1, int(chunk_seconds * RATE / grid.stride))
        context = min(2 * RATE // grid.stride, core // 2)
        with torch.inference_mode():
            for samples, keep, dest in windows(count, grid, core, context):
                signal = pcm[samples].astype(np.float32) / 32768.0
                inputs = self.processor(signal, sampling_rate=RATE, return_tensors="pt")
                inputs = {key: value.to(self.device) for key, value in inputs.items()}
                logits = self.net(**inputs).logits[0]
                if len(logits) != grid.count(len(signal)):
                    raise ValueError("Размер выхода модели не совпадает с её сеткой времени")
                raw = logits[keep].float().log_softmax(dim=-1).cpu().numpy()
                results[dest] = self.alphabet.pool(raw)
                print(f"\rОбработано {dest.stop / count:.0%} аудио", end="", file=sys.stderr, flush=True)
        print(file=sys.stderr)
        if not np.isfinite(results).all():
            raise ValueError("Модель вернула некорректные оценки")
        return results


def quiet_frames(pcm, grid, count):
    """RMS on the same grid as the CTC path. Bound temporary RAM for long surahs."""
    rms = np.empty(count, dtype=np.float32)
    for start in range(0, count, 4096):
        end = min(start + 4096, count)
        samples = pcm[grid.sample_at(start):grid.sample_at(end)].astype(np.float32)
        frames = samples.reshape(-1, grid.stride)
        rms[start:end] = np.sqrt(np.mean(frames * frames, axis=1))
    high = np.percentile(rms, 90)
    if np.max(rms) < 2:
        raise ValueError("В выбранном фрагменте нет различимого сигнала")
    floor = np.percentile(rms, 10)
    threshold = max(1.0, high * 0.025, min(floor * 2.5, high * 0.12))
    return rms <= threshold
