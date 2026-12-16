import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import shutil
import tempfile
import threading
import unittest
import wave

import numpy as np

from quran_aligner.acoustic import RATE, decoded_audio
from quran_aligner.source import AudioInput, bind_recording, open_audio


def wav_bytes(samples=1600):
    payload = io.BytesIO()
    with wave.open(payload, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(np.zeros(samples, dtype="<i2").tobytes())
    return payload.getvalue()


class SourceTests(unittest.TestCase):
    def test_http_source_keeps_the_url_instead_of_a_local_file(self):
        url = "https://example.org/recitations/surah-080.mp3?token=abc"
        with open_audio(url) as audio:
            self.assertIsNone(audio.path)
            self.assertEqual(audio.name, "surah-080.mp3")
            self.assertEqual(audio.url, url)
            self.assertIsNone(audio.sha256)

    def test_local_source_still_has_a_digest(self):
        with tempfile.NamedTemporaryFile(suffix=".wav") as stream:
            stream.write(wav_bytes())
            stream.flush()
            with open_audio(stream.name) as audio:
                self.assertEqual(audio.sha256, hashlib.sha256(wav_bytes()).hexdigest())

    def test_streaming_keeps_reciter_only_for_an_unverified_same_url(self):
        url = "https://example.org/recitations/80.mp3"
        template = {"reciter": "Чтец", "recording": {"kind": "audio", "url": url, "offsetMs": 0}}
        audio = AudioInput(None, "80.mp3", url, None)
        self.assertEqual(bind_recording(template, audio)["reciter"], "Чтец")
        other = AudioInput(None, "80.mp3", "https://example.org/other.mp3", None)
        self.assertEqual(bind_recording(template, other)["reciter"], "Не указан")

    @unittest.skipUnless(shutil.which("ffmpeg"), "для проверки нужен ffmpeg")
    def test_decoded_audio_reads_an_http_url(self):
        content = wav_bytes()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/recording.wav"
            with open_audio(url) as audio, decoded_audio(audio.path or audio.url) as pcm:
                self.assertEqual(len(pcm), 1600)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
