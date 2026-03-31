"""Tests for the evey-voice API gateway."""

import io
import os
import sys
import pytest

# Point engines at unreachable ports so tests don't hit real services
os.environ["KOKORO_URL"] = "http://localhost:59999"
os.environ["CHATTERBOX_URL"] = "http://localhost:59998"

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "gateway"))

from fastapi.testclient import TestClient
from server import app


@pytest.fixture
def client():
    return TestClient(app)


# ─── Health ──────────────────────────────────────

class TestHealth:
    def test_health_returns_200(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200

    def test_health_has_engines(self, client):
        d = client.get("/api/health").json()
        assert "engines" in d
        assert "kokoro" in d["engines"]
        assert "chatterbox" in d["engines"]

    def test_health_has_gpu(self, client):
        d = client.get("/api/health").json()
        assert "gpu" in d
        assert "vendor" in d["gpu"]
        assert "profile" in d["gpu"]

    def test_health_has_version(self, client):
        d = client.get("/api/health").json()
        assert d["version"] == "0.1.0"

    def test_engines_show_stopped_when_unreachable(self, client):
        d = client.get("/api/health").json()
        assert d["engines"]["kokoro"]["status"] == "stopped"
        assert d["engines"]["chatterbox"]["status"] == "stopped"


# ─── Voices ──────────────────────────────────────

class TestVoices:
    def test_voices_returns_200(self, client):
        r = client.get("/api/voices")
        assert r.status_code == 200
        assert "voices" in r.json()
        assert "count" in r.json()

    def test_voices_count_matches_list(self, client):
        d = client.get("/api/voices").json()
        assert d["count"] == len(d["voices"])

    def test_delete_preset_rejected(self, client):
        r = client.delete("/api/voices/kokoro:af_bella")
        assert r.status_code == 400

    def test_delete_nonexistent_cloned(self, client):
        r = client.delete("/api/voices/cloned:nonexistent_voice_xyz")
        assert r.status_code == 404


# ─── TTS ─────────────────────────────────────────

class TestTTS:
    def test_tts_without_engine_returns_502(self, client):
        r = client.post("/api/tts", data={"text": "hello", "voice": "af_bella"})
        assert r.status_code == 502

    def test_tts_empty_text_rejected(self, client):
        r = client.post("/api/tts", data={"text": "   "})
        assert r.status_code == 400

    def test_tts_too_long_rejected(self, client):
        r = client.post("/api/tts", data={"text": "x" * 5001})
        assert r.status_code == 400

    def test_tts_missing_text_rejected(self, client):
        r = client.post("/api/tts", data={})
        assert r.status_code == 422  # FastAPI validation


# ─── Clone ───────────────────────────────────────

class TestClone:
    def test_clone_no_file_rejected(self, client):
        r = client.post("/api/clone")
        assert r.status_code == 422

    def test_clone_tiny_file_rejected(self, client):
        tiny = io.BytesIO(b"tiny")
        r = client.post("/api/clone", files={"audio": ("test.wav", tiny, "audio/wav")})
        assert r.status_code == 400

    def test_clone_valid_file_saves(self, client):
        # Generate a fake WAV (just enough bytes to pass size check)
        fake_wav = io.BytesIO(b"\x00" * 2000)
        r = client.post(
            "/api/clone",
            files={"audio": ("sample.wav", fake_wav, "audio/wav")},
            data={"name": "test-clone"},
        )
        assert r.status_code == 200
        d = r.json()
        assert d["name"] == "test-clone"
        assert d["voice_id"] == "cloned:test-clone"

        # Cleanup
        client.delete("/api/voices/cloned:test-clone")

    def test_clone_auto_generates_name(self, client):
        fake_wav = io.BytesIO(b"\x00" * 2000)
        r = client.post(
            "/api/clone",
            files={"audio": ("sample.wav", fake_wav, "audio/wav")},
        )
        assert r.status_code == 200
        name = r.json()["name"]
        assert name.startswith("voice-")
        assert len(name) == 14  # "voice-" + 8 hex chars
        client.delete(f"/api/voices/cloned:{name}")


# ─── Settings ────────────────────────────────────

class TestSettings:
    def test_settings_returns_200(self, client):
        r = client.get("/api/settings")
        assert r.status_code == 200

    def test_settings_has_gpu(self, client):
        d = client.get("/api/settings").json()
        assert "gpu" in d

    def test_settings_has_storage(self, client):
        d = client.get("/api/settings").json()
        assert "storage" in d
        assert "voices_mb" in d["storage"]
        assert "audio_mb" in d["storage"]

    def test_settings_has_auth_flag(self, client):
        d = client.get("/api/settings").json()
        assert "auth_enabled" in d


# ─── Update ──────────────────────────────────────

class TestUpdate:
    def test_update_check_returns_200(self, client):
        r = client.post("/api/update/check")
        assert r.status_code == 200
        d = r.json()
        assert "current" in d
        assert d["current"] == "0.1.0"


# ─── Engine Management ───────────────────────────

class TestEngines:
    def test_start_unknown_engine_rejected(self, client):
        r = client.post("/api/engines/unknown/start")
        assert r.status_code == 400

    def test_start_kokoro_returns_200(self, client):
        r = client.post("/api/engines/kokoro/start")
        assert r.status_code == 200

    def test_stop_chatterbox_returns_200(self, client):
        r = client.post("/api/engines/chatterbox/stop")
        assert r.status_code == 200
