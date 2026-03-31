# evey-voice — Spec v1.0

One-click local AI voice cloning and text-to-speech. No cloud. No API keys. Private.

## Install

```bash
# Linux/macOS
curl -fsSL https://evey.cc/voice/install.sh | bash

# Windows (PowerShell)
irm https://evey.cc/voice/install.ps1 | iex
```

One command. Pulls Docker images, detects GPU, starts services, opens browser.

## Architecture

```
┌─────────────────────────────────────┐
│           Web UI (:3000)            │
│  Upload voice / Type text / Clone   │
├─────────────────────────────────────┤
│         API Gateway (:8000)         │
│  Health / Status / Config / Auth    │
├──────────┬──────────────────────────┤
│ Kokoro   │ Chatterbox              │
│ TTS      │ Voice Cloning + TTS     │
│ (:8880)  │ (:4123)                 │
│ <2GB     │ ~4GB VRAM               │
│ CPU/GPU  │ GPU only                │
└──────────┴──────────────────────────┘
```

## Dual Engine

| Feature | Kokoro | Chatterbox |
|---------|--------|------------|
| TTS | Yes (54 presets) | Yes (any cloned voice) |
| Voice cloning | No | Yes (5-15s sample) |
| VRAM | <2GB (runs on CPU too) | ~4GB GPU |
| Speed | 210x realtime | ~10x realtime |
| Startup | Instant | 30-60s model load |
| Quality | Excellent | Excellent |

**Smart routing:**
- System detects GPU on install
- No GPU / weak GPU → Kokoro only mode
- 4GB+ VRAM → both engines available
- 8GB+ VRAM → both + high quality mode
- User can override in settings

## GPU Detection & Compatibility

Install script detects:
1. NVIDIA GPU → check VRAM → set CUDA version
2. AMD GPU → ROCm support (if available)
3. Apple Silicon → MPS backend
4. No GPU → CPU-only mode (Kokoro only, still fast)

**CUDA compatibility matrix:**
- RTX 5000 series (Blackwell) → CUDA 12.8+
- RTX 4000 series (Ada) → CUDA 12.0+
- RTX 3000 series (Ampere) → CUDA 11.8+
- RTX 2000 series (Turing) → CUDA 11.8+
- Older → CPU fallback

## Web UI

Dark theme. Three tabs:

### Tab 1: Quick TTS
- Text area + voice dropdown (Kokoro presets)
- Generate button → audio player → download
- Real-time streaming if possible

### Tab 2: Voice Cloning
- Upload voice sample (WAV/MP3, 5-15 seconds)
- Preview uploaded audio
- Clone button → creates new voice
- Then use cloned voice in TTS tab

### Tab 3: Settings / Status
- Engine status (Kokoro: running/stopped, Chatterbox: running/stopped/unavailable)
- GPU info (model, VRAM, utilization)
- Start/stop individual engines
- Update check + one-click update
- Storage usage (models, cloned voices, generated audio)
- Recovery: restart services, clear cache, reset config

## Security

- **All traffic localhost only** — services bind to 127.0.0.1
- **No external network calls** after install (models cached locally)
- **No telemetry** — zero data leaves the machine
- **Voice samples stay local** — stored in user's data directory
- **API auth** — optional token for the local API (for integration with other tools)
- **Docker isolation** — services run in containers, no host access beyond mounted volumes
- **No privilege escalation** — containers run as non-root
- **CORS restricted** — API only accepts requests from localhost

## Infrastructure Management

The web UI manages the full stack:

### Health Monitoring
- Heartbeat check every 10s on all services
- Auto-restart crashed containers
- Visual status indicators (green/yellow/red)

### Recovery
- "Fix Issues" button → stops all, clears temp, restarts
- Per-engine restart buttons
- "Factory Reset" → removes all data, re-pulls images

### Updates
- Check for new versions via GitHub releases API
- One-click update → pulls new images, restarts
- Changelog shown in UI

### Storage
- Voice library management (list, delete, rename cloned voices)
- Generated audio history (play, download, delete)
- Model cache size display + cleanup option

## File Structure

```
evey-voice/
├── docker-compose.yml          # All services
├── install.sh                  # Linux/macOS installer
├── install.ps1                 # Windows installer
├── .env.example                # Config template
├── ui/                         # Web frontend
│   ├── index.html              # Single-page app
│   ├── style.css
│   └── app.js
├── gateway/                    # API gateway (Python)
│   ├── server.py
│   ├── gpu_detect.py
│   └── health.py
├── docs/
│   ├── README.md
│   └── API.md
└── scripts/
    ├── detect-gpu.sh
    ├── update.sh
    └── uninstall.sh
```

## Install Script Flow

1. Check prerequisites (Docker, Docker Compose)
2. Detect GPU → set profile (full/kokoro-only/cpu)
3. Pull Docker images (show progress)
4. Generate random API token
5. Create data directories
6. Start services
7. Wait for health checks
8. Open browser to localhost:3000
9. Print success message with URL

## API Endpoints

```
GET  /api/health          → {engines: {kokoro: "running", chatterbox: "stopped"}, gpu: {...}}
GET  /api/voices           → [{id, name, type: "preset"|"cloned", engine}]
POST /api/tts              → {text, voice, format} → audio file
POST /api/clone            → multipart (audio file) → {voice_id, name}
DELETE /api/voices/:id     → delete cloned voice
GET  /api/settings         → current config
PUT  /api/settings         → update config
POST /api/engines/:name/start  → start engine
POST /api/engines/:name/stop   → stop engine
POST /api/update/check     → {current, latest, changelog}
POST /api/update/apply     → pull + restart
```

## v2.0 (evey-avatar)

Add image upload → animated talking character:
- Upload portrait image
- Auto-decompose into layers (See-through)
- Auto-rig (when CartoonAlive releases or we build our own)
- Audio-driven animation
- Export as video or live stream

## License

MIT — free forever, open source.
