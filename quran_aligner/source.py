"""Describe a local recording or a direct HTTP(S) recording URL."""

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .script import http_url


ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class AudioInput:
    path: Path | None
    name: str
    url: str | None
    sha256: str | None

    @classmethod
    def from_path(cls, path, name, url=None):
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return cls(path, name, url, digest)


def url_name(url):
    return Path(unquote(urlsplit(url).path.rsplit("/", 1)[-1])).name


@contextmanager
def open_audio(source):
    if "://" not in source:
        path = Path(source).expanduser()
        if path.parent == Path(".") and not path.exists():
            path = ROOT / "input" / "audio" / path
        if not path.is_file():
            raise ValueError(f"Не найден аудиофайл {source}")
        yield AudioInput.from_path(path, path.name)
        return

    if not http_url(source):
        raise ValueError("Укажите локальный аудиофайл или прямую ссылку HTTP(S)")
    # FFmpeg reads the URL itself and decodes it on the fly. The recording is
    # never saved as a temporary audio file, so a long download cannot fill
    # the disk and no cleanup is required.
    name = url_name(source) or "audio"
    yield AudioInput(None, name, source, None)


def bind_recording(template, audio, reciter=None, recording_url=None, *, explicit_template=False):
    """Choose playback metadata for these exact audio bytes."""
    recording = template.get("recording") or {}
    if not isinstance(recording, dict):
        raise ValueError("В шаблоне recording должен быть объектом")
    digest = template.get("audioSha256")
    same_recording = ((audio.sha256 is not None and digest == audio.sha256)
                      or (explicit_template and digest is None and audio.url is None))
    url = recording_url if recording_url is not None else audio.url
    if url is None and same_recording:
        url = recording.get("url")
    if url is None:
        url = "http://127.0.0.1:8000/" + quote(audio.name, safe="")
    same_url = audio.url is not None and audio.url == recording.get("url")
    keep_reciter = same_recording or (same_url and (digest is None or audio.sha256 is None))
    default_reciter = template.get("reciter") if keep_reciter else None
    return {**template, "reciter": reciter if reciter is not None else default_reciter or "Не указан",
            "recording": {"kind": "audio", "url": url, "offsetMs": 0}}
