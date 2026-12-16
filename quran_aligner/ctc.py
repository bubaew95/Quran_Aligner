"""Viterbi alignment with free audio before/after the known transcript."""

from dataclasses import dataclass
from math import isqrt

import numpy as np


@dataclass(frozen=True)
class Hit:
    first: int
    stop: int
    probability: float
    greedy: bool


def forced_align(log_probs, tokens, blank):
    frames, vocab_size = log_probs.shape
    if not tokens or blank in tokens or min(tokens) < 0 or max(tokens) >= vocab_size:
        raise ValueError("Недопустимая последовательность токенов CTC")
    if frames < len(tokens) + sum(a == b for a, b in zip(tokens, tokens[1:])):
        raise ValueError("Запись слишком короткая для заданного текста и повторов букв")

    # Even states are blanks, odd states are target labels. Consecutive
    # identical labels must pass through a blank to remain distinct.
    labels = np.full(2 * len(tokens) + 1, blank, dtype=np.intp)
    labels[1::2] = tokens
    skips = (labels[2:] != blank) & (labels[2:] != labels[:-2])
    peaks = log_probs.max(axis=1)

    def step(previous, t, directions=None):
        best = previous.copy()
        advance = previous[:-1] > best[1:]
        np.maximum(best[1:], previous[:-1], out=best[1:])
        skip = skips & (previous[:-2] > best[2:])
        np.copyto(best[2:], previous[:-2], where=skip)
        if directions is not None:
            directions[1:] = advance
            directions[2:][skip] = 2
        emission = log_probs[t, labels] - peaks[t]
        # Exterior states accept other speech with a bounded cost. Making all
        # leading speech free biases the path to compress a difficult opening.
        emission[0] = emission[-1] = max(emission[0], -3.0)
        return best + emission

    # Keep score checkpoints, then recompute one short block at a time for
    # traceback. No frames-by-transcript matrix is retained for a long surah.
    block = max(1, isqrt(4 * frames))
    scores = np.full(len(labels), -np.inf, dtype=np.float32)
    scores[0] = 0
    checkpoints = []
    for t in range(frames):
        if t % block == 0:
            checkpoints.append(scores.copy())
        scores = step(scores, t)
    state = len(labels) - 2 + int(scores[-1] > scores[-2])
    if not np.isfinite(scores[state]):
        raise ValueError("Не удалось найти полный путь CTC для этой записи")
    first = np.full(len(tokens), -1, dtype=int)
    stop = first.copy()
    for index in reversed(range(len(checkpoints))):
        begin = index * block
        length = min(block, frames - begin)
        trace = np.zeros((length, len(labels)), dtype=np.uint8)
        scores = checkpoints[index]
        for j in range(length):
            scores = step(scores, begin + j, trace[j])
        for j in reversed(range(length)):
            if state % 2:
                token = state // 2
                first[token] = begin + j
                if stop[token] < 0:
                    stop[token] = begin + j + 1
            state -= int(trace[j, state])
    best_ids = log_probs.argmax(axis=1)
    hits = []
    for label, a, b in zip(tokens, first, stop, strict=True):
        if a < 0 or b <= a:
            raise ValueError("CTC пропустил токен при восстановлении пути")
        hits.append(Hit(int(a), int(b), float(np.exp(log_probs[a:b, label].max())),
                        bool(np.any(best_ids[a:b] == label))))
    return hits
