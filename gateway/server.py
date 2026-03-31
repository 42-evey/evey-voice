"""evey-voice API Gateway — routes to Kokoro (TTS) and Chatterbox (voice cloning).

Endpoints:
  GET  /api/health          Service status + GPU info
  GET  /api/voices           List available voices (presets + cloned)
  POST /api/tts              Generate speech {text, voice, format}
  POST /api/clone            Upload audio → clone voice
  DELETE /api/voices/{id}    Delete a cloned voice
  GET  /api/settings         Current configuration
  PUT  /api/settings         Update configuration
  POST /api/engines/{name}/start   Start an engine
  POST /api/engines/{name}/stop    Stop an engine
  POST /api/update/check     Check for updates
"""

import os
import time
import uuid
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, Depends, HTTPException, Header, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from gpu_detect import detect_gpu, to_dict

app = FastAPI(title="evey-voice", version="0.1.0")

# Config from environment
KOKORO_URL = os.getenv("KOKORO_URL", "http://kokoro:8880")
CHATTERBOX_URL = os.getenv("CHATTERBOX_URL", "http://chatterbox:4123")
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "")
_default_data = "/data" if Path("/data").exists() else str(Path(__file__).parent.parent / "data")
DATA_DIR = Path(os.getenv("DATA_DIR", _default_data))
VOICES_DIR = DATA_DIR / "voices"
AUDIO_DIR = DATA_DIR / "audio"

VOICES_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

# CORS — localhost only
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# GPU info (cached at startup)
_gpu_info = None


def get_gpu_info():
    global _gpu_info
    if _gpu_info is None:
        _gpu_info = to_dict(detect_gpu())
    return _gpu_info


async def check_auth(authorization: Optional[str] = Header(None)):
    """Dependency — validates auth token on mutating endpoints."""
    if not AUTH_TOKEN:
        return
    if not authorization or authorization.replace("Bearer ", "") != AUTH_TOKEN:
        raise HTTPException(401, "Invalid or missing auth token")


async def check_engine(name: str) -> dict:
    """Check if an engine is reachable."""
    url = KOKORO_URL if name == "kokoro" else CHATTERBOX_URL
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{url}/health")
            if r.status_code == 200:
                data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                return {"status": "running", "url": url, **data}
    except Exception:
        pass
    return {"status": "stopped", "url": url}


# ─── Health ──────────────────────────────────────────

@app.get("/api/health")
async def health():
    kokoro = await check_engine("kokoro")
    chatterbox = await check_engine("chatterbox")
    return {
        "status": "ok",
        "version": "0.1.0",
        "engines": {"kokoro": kokoro, "chatterbox": chatterbox},
        "gpu": get_gpu_info(),
    }


# ─── Voices ──────────────────────────────────────────

@app.get("/api/voices")
async def list_voices():
    voices = []

    # Kokoro presets
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{KOKORO_URL}/v1/voices")
            if r.status_code == 200:
                data = r.json()
                for v in (data.get("voices", data) if isinstance(data, dict) else data):
                    name = v.get("name", v) if isinstance(v, dict) else v
                    voices.append({"id": f"kokoro:{name}", "name": name, "engine": "kokoro", "type": "preset"})
    except Exception:
        pass

    # Cloned voices from Chatterbox
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{CHATTERBOX_URL}/v1/voices")
            if r.status_code == 200:
                data = r.json()
                for v in (data.get("voices", data) if isinstance(data, dict) else data):
                    name = v.get("name", v) if isinstance(v, dict) else v
                    voices.append({"id": f"chatterbox:{name}", "name": name, "engine": "chatterbox", "type": "cloned"})
    except Exception:
        pass

    # Local cloned voice files
    for f in VOICES_DIR.glob("*.wav"):
        vid = f.stem
        if not any(v["id"] == f"cloned:{vid}" for v in voices):
            voices.append({"id": f"cloned:{vid}", "name": vid, "engine": "chatterbox", "type": "cloned"})

    return {"voices": voices, "count": len(voices)}


# ─── TTS ─────────────────────────────────────────────

@app.post("/api/tts")
async def generate_tts(
    text: str = Form(...),
    voice: str = Form("af_bella"),
    format: str = Form("wav"),
    _auth=Depends(check_auth),
):
    if not text.strip():
        raise HTTPException(400, "Text is required")
    if len(text) > 5000:
        raise HTTPException(400, "Text too long (max 5000 chars)")

    # Route to the right engine
    engine = "kokoro"
    voice_name = voice
    if ":" in voice:
        engine, voice_name = voice.split(":", 1)

    if engine == "kokoro":
        url = f"{KOKORO_URL}/v1/audio/speech"
        body = {"input": text, "voice": voice_name, "response_format": format}
    elif engine in ("chatterbox", "cloned"):
        url = f"{CHATTERBOX_URL}/v1/audio/speech"
        body = {"input": text, "voice": voice_name, "response_format": format}
    else:
        raise HTTPException(400, f"Unknown engine: {engine}")

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.post(url, json=body)
            if r.status_code != 200:
                raise HTTPException(502, f"Engine error: {r.text[:200]}")

            # Save a copy
            ts = int(time.time() * 1000)
            ext = "wav" if format == "wav" else "mp3"
            out = AUDIO_DIR / f"tts-{ts}.{ext}"
            out.write_bytes(r.content)

            content_type = "audio/wav" if format == "wav" else "audio/mpeg"
            return Response(content=r.content, media_type=content_type, headers={
                "Content-Disposition": f'attachment; filename="evey-voice-{ts}.{ext}"'
            })
    except httpx.TimeoutException:
        raise HTTPException(504, "TTS engine timed out")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"Engine unavailable: {str(e)[:200]}")


# ─── Voice Cloning ───────────────────────────────────

@app.post("/api/clone")
async def clone_voice(
    audio: UploadFile = File(...),
    name: str = Form(None),
    _auth=Depends(check_auth),
):
    # Validate file
    if not audio.filename:
        raise HTTPException(400, "No file uploaded")
    if audio.size and audio.size > 50 * 1024 * 1024:
        raise HTTPException(400, "File too large (max 50MB)")

    content = await audio.read()
    if len(content) < 1000:
        raise HTTPException(400, "Audio file too small")

    # Generate voice name if not provided
    if not name:
        name = f"voice-{uuid.uuid4().hex[:8]}"
    name = name.strip().replace(" ", "-").lower()[:32]

    # Save locally
    voice_path = VOICES_DIR / f"{name}.wav"
    voice_path.write_bytes(content)

    # Upload to Chatterbox if available
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                f"{CHATTERBOX_URL}/v1/voices/add",
                files={"file": (f"{name}.wav", content, "audio/wav")},
                data={"name": name},
            )
    except Exception:
        pass  # Local save is enough

    return {
        "voice_id": f"cloned:{name}",
        "name": name,
        "size_bytes": len(content),
        "path": str(voice_path),
    }


# ─── Voice Management ───────────────────────────────

@app.delete("/api/voices/{voice_id}")
async def delete_voice(voice_id: str, _auth=Depends(check_auth)):
    if not voice_id.startswith("cloned:"):
        raise HTTPException(400, "Can only delete cloned voices")

    name = voice_id.split(":", 1)[1]
    voice_path = VOICES_DIR / f"{name}.wav"

    if not voice_path.exists():
        raise HTTPException(404, "Voice not found")

    voice_path.unlink()
    return {"deleted": voice_id}


# ─── Engine Management ───────────────────────────────

@app.post("/api/engines/{name}/start")
async def start_engine(name: str):
    if name not in ("kokoro", "chatterbox"):
        raise HTTPException(400, "Unknown engine")
    # In Docker, we'd use the Docker API. For now, return status.
    return {"engine": name, "action": "start", "note": "Use docker compose to manage engines"}


@app.post("/api/engines/{name}/stop")
async def stop_engine(name: str):
    if name not in ("kokoro", "chatterbox"):
        raise HTTPException(400, "Unknown engine")
    return {"engine": name, "action": "stop", "note": "Use docker compose to manage engines"}


# ─── Settings ────────────────────────────────────────

@app.get("/api/settings")
async def get_settings():
    gpu = get_gpu_info()

    # Calculate storage usage
    voices_size = sum(f.stat().st_size for f in VOICES_DIR.glob("*") if f.is_file())
    audio_size = sum(f.stat().st_size for f in AUDIO_DIR.glob("*") if f.is_file())

    return {
        "gpu": gpu,
        "storage": {
            "voices_mb": round(voices_size / 1024 / 1024, 1),
            "audio_mb": round(audio_size / 1024 / 1024, 1),
            "voices_count": len(list(VOICES_DIR.glob("*.wav"))),
            "audio_count": len(list(AUDIO_DIR.glob("*"))),
        },
        "engines": {
            "kokoro_url": KOKORO_URL,
            "chatterbox_url": CHATTERBOX_URL,
        },
        "auth_enabled": bool(AUTH_TOKEN),
    }


# ─── Update Check ────────────────────────────────────

@app.post("/api/update/check")
async def check_update():
    current = "0.1.0"
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get("https://api.github.com/repos/42-evey/evey-voice/releases/latest")
            if r.status_code == 200:
                latest = r.json().get("tag_name", current).lstrip("v")
                return {"current": current, "latest": latest, "update_available": latest != current}
    except Exception:
        pass
    return {"current": current, "latest": current, "update_available": False}
