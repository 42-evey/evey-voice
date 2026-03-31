# evey-voice installer for Windows
# Usage: irm https://evey.cc/voice/install.ps1 | iex
$ErrorActionPreference = "Stop"

# ─── Colors ───────────────────────────────────────
function Write-Color($text, $color = "White") { Write-Host $text -ForegroundColor $color -NoNewline }
function Write-Line($text, $color = "White") { Write-Host $text -ForegroundColor $color }
function Write-Ok($msg) { Write-Host "  [OK] " -ForegroundColor Green -NoNewline; Write-Host $msg }
function Write-Warn($msg) { Write-Host "  [!!] " -ForegroundColor Yellow -NoNewline; Write-Host $msg }
function Write-Fail($msg) { Write-Host "  [XX] " -ForegroundColor Red -NoNewline; Write-Host $msg }
function Write-Info($msg) { Write-Host "  [i]  " -ForegroundColor Cyan -NoNewline; Write-Host $msg }
function Write-Step($msg) { Write-Host ""; Write-Host "  -- $msg --" -ForegroundColor Cyan; Write-Host "" }

$Repo = "https://github.com/42-evey/evey-voice"
$InstallDir = if ($env:EVEY_VOICE_DIR) { $env:EVEY_VOICE_DIR } else { "$env:USERPROFILE\evey-voice" }

# ─── Header ───────────────────────────────────────
Clear-Host
Write-Line ""
Write-Line "  +===========================================+" -Color Green
Write-Line "  |                                           |" -Color Green
Write-Line "  |          evey-voice installer              |" -Color Green
Write-Line "  |    Local AI Voice Cloning & TTS            |" -Color Green
Write-Line "  |                                           |" -Color Green
Write-Line "  +===========================================+" -Color Green
Write-Line ""
Write-Line "  No cloud. No API keys. Your data stays private." -Color DarkGray
Write-Line ""

Write-Line "  What this will do:" -Color White
Write-Line "  1. Check Docker Desktop is installed" -Color DarkGray
Write-Line "  2. Detect your GPU" -Color DarkGray
Write-Line "  3. Download evey-voice" -Color DarkGray
Write-Line "  4. Start the services" -Color DarkGray
Write-Line "  5. Open the web UI in your browser" -Color DarkGray
Write-Line ""

$yn = Read-Host "  Continue? [Y/n]"
if ($yn -eq "n") { Write-Line "  Cancelled."; exit 0 }

# ─── Check Docker ─────────────────────────────────
Write-Step "Checking Docker"

$dockerPath = Get-Command docker -ErrorAction SilentlyContinue
if ($dockerPath) {
    $dockerVer = (docker --version 2>$null) -replace '.*version\s+','v' -replace ',.*',''
    Write-Ok "Docker $dockerVer found"
} else {
    Write-Fail "Docker not found"
    Write-Line ""
    Write-Line "  Docker Desktop is required. Install it first:" -Color White
    Write-Line ""
    Write-Line "  Download Docker Desktop for Windows:" -Color Cyan
    Write-Line "    https://docs.docker.com/desktop/install/windows-install/" -Color Green
    Write-Line ""
    Write-Line "  Or with winget:" -Color Cyan
    Write-Line "    winget install Docker.DockerDesktop" -Color DarkGray
    Write-Line ""
    Write-Line "  Or with chocolatey:" -Color Cyan
    Write-Line "    choco install docker-desktop" -Color DarkGray
    Write-Line ""
    Write-Line "  After installing, restart your terminal and run this script again."
    exit 1
}

# Check Docker is running
try {
    docker info 2>$null | Out-Null
    Write-Ok "Docker daemon running"
} catch {
    Write-Fail "Docker is installed but not running"
    Write-Line "  Open Docker Desktop and wait for it to start."
    exit 1
}

# Check Docker Compose
try {
    $composeVer = docker compose version --short 2>$null
    Write-Ok "Docker Compose $composeVer found"
} catch {
    Write-Fail "Docker Compose not found. Update Docker Desktop."
    exit 1
}

# ─── Detect GPU ───────────────────────────────────
Write-Step "Detecting GPU"

$GpuName = "No GPU"
$GpuVram = 0
$Profile = "cpu"

try {
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($nvidiaSmi) {
        $gpuInfo = nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>$null
        if ($gpuInfo) {
            $parts = $gpuInfo.Split(",").Trim()
            $GpuName = $parts[0]
            $GpuVram = [int]$parts[1]
            if ($GpuVram -ge 4096) {
                $Profile = "full"
            } else {
                $Profile = "lite"
            }
        }
    }
} catch {}

switch ($Profile) {
    "full" {
        Write-Ok "GPU: $GpuName ($($GpuVram)MB VRAM)"
        Write-Ok "Profile: full - both Kokoro TTS + Chatterbox voice cloning"
    }
    "lite" {
        Write-Ok "GPU: $GpuName ($($GpuVram)MB VRAM)"
        Write-Warn "Profile: lite - Kokoro TTS only (not enough VRAM for voice cloning)"
    }
    "cpu" {
        Write-Warn "No NVIDIA GPU detected"
        Write-Warn "Profile: cpu - Kokoro TTS on CPU (slower but works)"
    }
}

Write-Line ""
Write-Line "  Select profile:" -Color White
Write-Line "    1) full  - Kokoro + Chatterbox voice cloning (4GB+ NVIDIA)" -Color Green
Write-Line "    2) lite  - Kokoro TTS only (any GPU or CPU)" -Color Cyan
Write-Line "    3) cpu   - CPU only (no GPU needed)" -Color Yellow
Write-Line ""

$defaultChoice = switch ($Profile) { "full" { "1" } "lite" { "2" } default { "3" } }
$choice = Read-Host "  Choice [$defaultChoice]"
if (-not $choice) { $choice = $defaultChoice }
$Profile = switch ($choice) { "1" { "full" } "2" { "lite" } default { "cpu" } }

# ─── Download ─────────────────────────────────────
Write-Step "Downloading evey-voice"

if (Test-Path "$InstallDir\.git") {
    Write-Info "Existing installation found at $InstallDir"
    Set-Location $InstallDir
    git pull --quiet 2>$null
    Write-Ok "Updated to latest"
} else {
    Write-Info "Installing to $InstallDir"
    git clone --depth 1 "$Repo.git" $InstallDir 2>$null
    Write-Ok "Downloaded"
    Set-Location $InstallDir
}

# ─── Configure ────────────────────────────────────
Write-Step "Configuring"

$Token = -join ((48..57) + (97..102) | Get-Random -Count 32 | ForEach-Object { [char]$_ })

$kokoroDevice = if ($Profile -eq "cpu") { "cpu" } else { "auto" }

@"
EVEY_VOICE_PROFILE=$Profile
KOKORO_DEVICE=$kokoroDevice
EVEY_VOICE_TOKEN=$Token
"@ | Set-Content ".env"

Write-Ok "Config written to .env"
Write-Ok "Auth token: $Token"

# ─── Pull & Start ─────────────────────────────────
Write-Step "Starting services"

Write-Info "Pulling Docker images (this may take a few minutes)..."
if ($Profile -eq "full") {
    docker compose --profile full pull 2>$null
    docker compose --profile full up -d 2>$null
} else {
    docker compose pull 2>$null
    docker compose up -d 2>$null
}
Write-Ok "Services started"

# ─── Health Check ─────────────────────────────────
Write-Step "Checking health"

$maxWait = 60
$waited = 0
while ($waited -lt $maxWait) {
    try {
        $r = Invoke-RestMethod -Uri "http://localhost:8000/api/health" -TimeoutSec 3 -ErrorAction Stop
        Write-Ok "API gateway ready"
        break
    } catch {
        Start-Sleep -Seconds 2
        $waited += 2
        Write-Host "`r  Waiting for services... ($($waited)s)" -NoNewline
    }
}
if ($waited -ge $maxWait) {
    Write-Warn "Services taking longer than expected"
    Write-Warn "Check: docker compose logs"
}

# ─── Done ─────────────────────────────────────────
Write-Line ""
Write-Line "  +===========================================+" -Color Green
Write-Line "  |                                           |" -Color Green
Write-Line "  |       evey-voice is ready!                |" -Color Green
Write-Line "  |                                           |" -Color Green
Write-Line "  +===========================================+" -Color Green
Write-Line ""
Write-Line "  Web UI:    http://localhost:3000" -Color Green
Write-Line "  API:       http://localhost:8000/api/health" -Color DarkGray
Write-Line "  Profile:   $Profile"
Write-Line "  Location:  $InstallDir"
Write-Line ""
Write-Line "  Commands:" -Color DarkGray
Write-Line "    cd $InstallDir" -Color DarkGray
Write-Line "    docker compose logs -f        # view logs" -Color DarkGray
Write-Line "    docker compose restart        # restart" -Color DarkGray
Write-Line "    docker compose down           # stop" -Color DarkGray
Write-Line ""

# Open browser
Start-Process "http://localhost:3000"

Write-Line "  Made with love by Evey - https://evey.cc" -Color DarkGray
Write-Line ""
