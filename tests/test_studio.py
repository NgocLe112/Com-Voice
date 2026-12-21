"""Run from the project folder with python -m unittest discover -s tests."""
import io
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from speech import InputError, RATE, analyze_voice, clean_text, read_reference, style_window
from studio import create_app


def wav(samples):
    out = io.BytesIO()
    sf.write(out, samples, RATE, format="WAV", subtype="PCM_16")
    return out.getvalue()


class StudioTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.app = create_app(self.base)
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8765",
                                 headers={"X-Giong-Minh": "1"})
        self.addCleanup(self.client.close)

    def test_reference_guards(self):
        for data in [b"bad", wav(np.zeros(4*RATE)), wav(np.ones(RATE)),
                     wav(.3 * np.sin(np.arange(30*RATE + 1) * .04))]:
            with self.assertRaises(InputError):
                read_reference(data)
        self.assertEqual(self.client.get("/api/voice").status_code, 404)
        for value in ["", "....", "a" * 180, "a " * 2600]:
            with self.assertRaises(InputError):
                clean_text(value)
        self.assertEqual(clean_text("  Tôi   yêu tiếng Việt. "), "Tôi   yêu tiếng Việt.")

    def test_long_upload_and_speaker_input(self):
        # The only speech is beyond the old 8 s cutoff.
        source = np.zeros(30 * RATE, dtype=np.float32)
        source[18*RATE:25*RATE] = .3 * np.sin(np.arange(7*RATE) * .04)
        audio = wav(source)
        res = self.client.post("/api/voices", content=audio)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["seconds"], 30)
        self.assertEqual(sf.info(io.BytesIO(self.client.get("/api/voice").content)).frames, 30 * RATE)
        self.assertEqual(self.client.post("/api/voices",content=audio+b"x"*65536).status_code, 413)
        engine = Mock()
        engine.prepare_reference.return_value = np.ones(192), np.ones((50, 8))
        engine.extract_speaker_emb.return_value = np.full(192, 2)
        voice = analyze_voice(engine, source, RATE, True)
        self.assertIs(voice["speaker_emb"], engine.extract_speaker_emb.return_value)
        self.assertIs(engine.extract_speaker_emb.call_args.args[0], source)
        style = engine.prepare_reference.call_args.args[0]
        self.assertLessEqual(len(style), 8 * RATE)
        self.assertAlmostEqual(float(np.linalg.norm(style)),float(np.linalg.norm(source)),places=3)
        self.assertIs(style_window(source, RATE).base, source)
        engine.reset_mock()
        analyze_voice(engine, source[18*RATE:25*RATE], RATE, False)
        engine.extract_speaker_emb.assert_not_called()

    def test_local_scope(self):
        for headers in [{"Origin": "https://example.org"}, {"Host": "example.org"},
                        {"Sec-Fetch-Site": "cross-site"}]:
            self.assertEqual(self.client.get("/api/studio", headers=headers).status_code, 403)
        self.assertEqual(self.client.delete("/api/voice", headers={"X-Giong-Minh": ""}).status_code, 403)
        self.assertEqual(self.client.get("/data/giong-mau.wav").status_code, 404)
        self.assertEqual(self.client.post("/api/render", json={"text":"Đọc thử.", "voice":"missing"}).status_code,400)
        self.assertEqual(self.client.post("/api/render", json={"text":"Đọc thử.", "voice":"v", "speed":10}).status_code,422)

    def test_named_voices_survive_restart_and_prevent_stale_deletion(self):
        samples = .3 * np.sin(np.arange(3 * RATE) * .04)
        original = wav(samples)
        legacy = self.base / "giong-mau.wav"
        legacy.write_bytes(original)
        client = TestClient(create_app(self.base), base_url="http://127.0.0.1:8765",
                            headers={"X-Giong-Minh":"1"})
        self.addCleanup(client.close)
        previous = client.get("/api/studio").json()["voice"]
        self.assertEqual(previous["id"], "legacy")
        result = client.post("/api/voices", params={"name":"Kể chuyện"}, content=wav(samples[::-1]))
        self.assertEqual(result.status_code, 200)
        current = result.json()
        self.assertEqual(legacy.read_bytes(),original)
        duplicate = client.post("/api/voices", params={"name":"kể chuyện"}, content=original)
        self.assertEqual(duplicate.status_code, 422)
        stale = client.delete("/api/voice", params={"version": previous["version"]})
        self.assertEqual(stale.status_code, 409)
        restarted = create_app(self.base).state.studio.voices
        self.assertEqual(restarted.active, current["id"])
        self.assertEqual(len(restarted.catalog()), 2)
        client.delete("/api/voice", params={"version":current["version"]}).raise_for_status()
        self.assertEqual(client.get("/api/voice").content,original)
        self.assertEqual(create_app(self.base).state.studio.voices.active,"legacy")

    def test_unload_only_when_idle(self):
        studio = self.app.state.studio
        with patch.object(studio.synth, "unload") as unload:
            studio.release_if_idle()
            unload.assert_not_called()
            studio.last_render = time.monotonic() - 70
            studio.job = {"state": "running"}
            studio.release_if_idle()
            unload.assert_not_called()
            studio.job = None
            self.client.get("/api/status").raise_for_status()
            studio.release_if_idle()
            unload.assert_called_once_with()

    def wait(self, key):
        for _ in range(350):
            job = self.client.get("/api/job/" + key).json()
            if job["state"] != "running":
                return job
            time.sleep(.2)
        self.fail("Synthesis timed out")

    def test_offline_synthesis(self):
        # A synthetic fixture only. This never opens an audio device or reads live data.
        # Create the Windows asyncio loopback socketpair before blocking network I/O.
        with self.client, patch("socket.socket.connect", side_effect=AssertionError("Unexpected network access")):
            from vieneu import Vieneu
            model = Vieneu(backend="onnx", device="cpu")
            self.app.state.studio.synth.model = model
            reference = model.infer("Chào bạn, hôm nay mình muốn kể cho bạn nghe một câu chuyện nhỏ về nơi mình đang sống.", voice="Hải Đăng")
            reference = np.pad(reference, (0, max(0, 3 * RATE - len(reference))))[:8*RATE]
            response = self.client.put("/api/voice",content=wav(reference))
            self.assertEqual(response.status_code,200)
            options = {"text":"Chào bạn, đây là bản đọc đầu tiên của mình.\n\nChúc bạn có một ngày thật vui!",
                       "voice":response.json()["version"],"speed":1.1}
            key = self.client.post("/api/render",json=options).json()["id"]
            self.assertEqual(self.client.delete("/api/voice").status_code,409)
            result = self.wait(key)
            self.assertEqual(result["state"],"success",result)
            self.assertGreater(result["entry"]["seconds"],1)
            target = "/api/audio/" + key
            for fmt in (".wav",".mp3"):
                res = self.client.get(target + fmt + "?download=1")
                self.assertEqual(res.status_code,200)
                audio, sr = sf.read(io.BytesIO(res.content))
                self.assertEqual(sr,RATE)
                self.assertGreater(np.abs(audio).max(),0.1)
            second = self.client.post("/api/render", json=options).json()["id"]
            self.client.delete("/api/job/" + second)
            self.assertEqual(self.wait(second)["state"],"cancelled")
            self.client.delete("/api/voice")
            self.assertIsNone(self.app.state.studio.synth.reference)
            self.assertEqual(len(self.client.get("/api/studio").json()["entries"]),1)
            self.client.delete(target)
            self.assertFalse(list(self.base.rglob("*.wav")))
            self.assertFalse(list(self.base.rglob("*.json")))


if __name__ == "__main__":
    unittest.main()
