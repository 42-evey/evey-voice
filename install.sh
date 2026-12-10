#!/usr/bin/env bash
# evey-voice installer — Interactive TUI for Linux/macOS
# Usage: curl -fsSL https://evey.cc/voice/install.sh | bash
set -euo pipefail

# ─── Colors & Formatting ─────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; BOLD='\033[1m'
DIM='\033[2m'; NC='\033[0m'

REPO="https://github.com/42-evey/evey-voice"
INSTALL_DIR="${EVEY_VOICE_DIR:-$HOME/evey-voice}"

# ─── Helpers ──────────────────────────────────────
print_header() {
  clear
  echo -e "${GREEN}"
  echo '  ╔═══════════════════════════════════════╗'
  echo '  ║                                       ║'
  echo '  ║         evey-voice installer           ║'
  echo '  ║   Local AI Voice Cloning & TTS         ║'
  echo '  ║                                       ║'
  echo '  ╚═══════════════════════════════════════╝'
  echo -e "${NC}"
  echo -e "  ${DIM}No cloud. No API keys. Your data stays private.${NC}"
  echo ""
}

info()  { echo -e "  ${BLUE}[i]${NC} $1"; }
ok()    { echo -e "  ${GREEN}[✓]${NC} $1"; }
warn()  { echo -e "  ${YELLOW}[!]${NC} $1"; }
fail()  { echo -e "  ${RED}[✗]${NC} $1"; }
step()  { echo -e "\n  ${BOLD}${CYAN}── $1 ──${NC}\n"; }
spin()  {
  local pid=$1 msg=$2
  local chars='⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
  while kill -0 "$pid" 2>/dev/null; do
    for (( i=0; i<${#chars}; i++ )); do
      printf "\r  ${CYAN}%s${NC} %s" "${chars:$i:1}" "$msg"
      sleep 0.1
    done
  done
  printf "\r"
}

ask() {
  local prompt=$1 default=${2:-}
  if [ -n "$default" ]; then
    echo -en "  ${BOLD}$prompt${NC} ${DIM}[$default]${NC}: "
  else
    echo -en "  ${BOLD}$prompt${NC}: "
  fi
  read -r answer
  echo "${answer:-$default}"
}

# ─── Step 1: Welcome ─────────────────────────────
print_header

echo -e "  ${BOLD}What this will do:${NC}"
echo -e "  ${DIM}1. Check Docker is installed${NC}"
echo -e "  ${DIM}2. Detect your GPU${NC}"
echo -e "  ${DIM}3. Download evey-voice${NC}"
echo -e "  ${DIM}4. Start the services${NC}"
echo -e "  ${DIM}5. Open the web UI in your browser${NC}"
echo ""
echo -en "  ${BOLD}Continue? [Y/n]${NC} "
read -r yn
if [[ "${yn,,}" == "n" ]]; then echo "  Cancelled."; exit 0; fi

# ─── Step 2: Check Docker ────────────────────────
step "Checking Docker"

if command -v docker &>/dev/null; then
  DOCKER_VERSION=$(docker --version 2>/dev/null | grep -oP '\d+\.\d+\.\d+' | head -1)
  ok "Docker $DOCKER_VERSION found"
else
  fail "Docker not found"
  echo ""
  echo -e "  ${BOLD}Docker is required. Install it first:${NC}"
  echo ""

  OS=$(uname -s)
  if [[ "$OS" == "Darwin" ]]; then
    echo -e "  ${CYAN}macOS:${NC}"
    echo -e "    Download Docker Desktop: ${GREEN}https://docs.docker.com/desktop/install/mac-install/${NC}"
    echo -e "    Or with Homebrew: ${DIM}brew install --cask docker${NC}"
  elif [[ "$OS" == "Linux" ]]; then
    echo -e "  ${CYAN}Ubuntu/Debian:${NC}"
    echo -e "    ${DIM}curl -fsSL https://get.docker.com | sh${NC}"
    echo -e "    ${DIM}sudo usermod -aG docker \$USER${NC}"
    echo ""
    echo -e "  ${CYAN}Fedora:${NC}"
    echo -e "    ${DIM}sudo dnf install docker-ce docker-ce-cli containerd.io${NC}"
    echo ""
    echo -e "  ${CYAN}Arch:${NC}"
    echo -e "    ${DIM}sudo pacman -S docker docker-compose${NC}"
    echo ""
    echo -e "  ${CYAN}Or Docker Desktop for Linux:${NC}"
    echo -e "    ${GREEN}https://docs.docker.com/desktop/install/linux-install/${NC}"
  fi

  echo ""
  echo -e "  After installing Docker, run this script again."
  exit 1
fi

# Check Docker Compose
if docker compose version &>/dev/null; then
  COMPOSE_VERSION=$(docker compose version --short 2>/dev/null)
  ok "Docker Compose $COMPOSE_VERSION found"
elif command -v docker-compose &>/dev/null; then
  ok "docker-compose (legacy) found"
  COMPOSE_CMD="docker-compose"
else
  fail "Docker Compose not found"
  echo -e "  Install: ${GREEN}https://docs.docker.com/compose/install/${NC}"
  exit 1
fi
COMPOSE_CMD="${COMPOSE_CMD:-docker compose}"

# Check Docker is running
if ! docker info &>/dev/null; then
  fail "Docker is installed but not running"
  echo -e "  Start Docker Desktop or run: ${DIM}sudo systemctl start docker${NC}"
  exit 1
fi
ok "Docker daemon running"

# ─── Step 3: Detect GPU ──────────────────────────
step "Detecting GPU"

GPU_VENDOR="none"
GPU_NAME="No GPU"
GPU_VRAM=0
PROFILE="cpu"

if command -v nvidia-smi &>/dev/null; then
  GPU_INFO=$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>/dev/null || true)
  if [ -n "$GPU_INFO" ]; then
    GPU_NAME=$(echo "$GPU_INFO" | cut -d',' -f1 | xargs)
    GPU_VRAM=$(echo "$GPU_INFO" | cut -d',' -f2 | xargs | cut -d'.' -f1)
    GPU_VENDOR="nvidia"
    if [ "$GPU_VRAM" -ge 4096 ]; then
      PROFILE="full"
    else
      PROFILE="lite"
    fi
  fi
elif [[ "$(uname -s)" == "Darwin" ]] && sysctl -n machdep.cpu.brand_string 2>/dev/null | grep -q Apple; then
  GPU_NAME=$(sysctl -n machdep.cpu.brand_string)
  GPU_VENDOR="apple"
  PROFILE="lite"
fi

case $PROFILE in
  full)
    ok "GPU: $GPU_NAME (${GPU_VRAM}MB VRAM)"
    ok "Profile: ${GREEN}full${NC} — both Kokoro TTS + Chatterbox voice cloning"
    ;;
  lite)
    ok "GPU: $GPU_NAME"
    warn "Profile: ${YELLOW}lite${NC} — Kokoro TTS only (GPU too small for voice cloning)"
    ;;
  cpu)
    warn "No GPU detected"
    warn "Profile: ${YELLOW}cpu${NC} — Kokoro TTS on CPU (slower but works)"
    ;;
esac

echo ""
echo -e "  ${BOLD}Select profile:${NC}"
echo -e "    ${GREEN}1)${NC} full  — Kokoro TTS + Chatterbox voice cloning ${DIM}(4GB+ NVIDIA GPU)${NC}"
echo -e "    ${CYAN}2)${NC} lite  — Kokoro TTS only ${DIM}(any GPU or CPU)${NC}"
echo -e "    ${YELLOW}3)${NC} cpu   — CPU only ${DIM}(no GPU needed, slower)${NC}"
echo ""
CHOICE=$(ask "Choice" "$([ "$PROFILE" = "full" ] && echo 1 || ([ "$PROFILE" = "lite" ] && echo 2 || echo 3))")
case $CHOICE in
  1) PROFILE="full" ;;
  2) PROFILE="lite" ;;
  3) PROFILE="cpu" ;;
esac

# ─── Step 4: Download ────────────────────────────
step "Downloading evey-voice"

if [ -d "$INSTALL_DIR/.git" ]; then
  info "Existing installation found at $INSTALL_DIR"
  cd "$INSTALL_DIR"
  git pull --quiet 2>/dev/null && ok "Updated to latest" || warn "Git pull failed, using existing"
else
  info "Installing to $INSTALL_DIR"
  git clone --depth 1 "$REPO.git" "$INSTALL_DIR" 2>/dev/null &
  spin $! "Cloning repository..."
  ok "Downloaded"
  cd "$INSTALL_DIR"
fi

# The full profile builds Chatterbox from ./engines/chatterbox, which this repo does not ship
if [ "$PROFILE" = "full" ] && [ ! -f engines/chatterbox/Dockerfile ]; then
  warn "Chatterbox is missing: no ./engines/chatterbox/Dockerfile in $INSTALL_DIR"
  warn "Voice cloning needs it (see README, Dual Engine). Continuing with ${YELLOW}lite${NC} — Kokoro TTS only"
  PROFILE="lite"
fi

# ─── Step 5: Configure ──────────────────────────
step "Configuring"

# Generate auth token
TOKEN=$(openssl rand -hex 16 2>/dev/null || head -c 32 /dev/urandom | xxd -p | head -c 32)

cat > .env << ENVEOF
EVEY_VOICE_PROFILE=$PROFILE
KOKORO_DEVICE=$([ "$PROFILE" = "cpu" ] && echo "cpu" || echo "auto")
EVEY_VOICE_TOKEN=$TOKEN
ENVEOF

ok "Config written to .env"
ok "Auth token: ${DIM}$TOKEN${NC}"

# ─── Step 6: Pull & Start ───────────────────────
step "Starting services"

info "Pulling Docker images (this may take a few minutes)..."
if [ "$PROFILE" = "full" ]; then
  $COMPOSE_CMD --profile full pull 2>/dev/null &
  spin $! "Pulling images..."
  ok "Images pulled"
  $COMPOSE_CMD --profile full up -d 2>/dev/null &
  spin $! "Starting services..."
  wait $! || UP_FAILED="$COMPOSE_CMD --profile full up -d"
else
  $COMPOSE_CMD pull 2>/dev/null &
  spin $! "Pulling images..."
  ok "Images pulled"
  $COMPOSE_CMD up -d 2>/dev/null &
  spin $! "Starting services..."
  wait $! || UP_FAILED="$COMPOSE_CMD up -d"
fi
if [ -n "${UP_FAILED:-}" ]; then
  fail "Services did not start: the build or start failed"
  echo -e "  See the error: ${DIM}cd $INSTALL_DIR && $UP_FAILED${NC}"
  exit 1
fi
ok "Services started"

# ─── Step 7: Health Check ────────────────────────
step "Checking health"

MAX_WAIT=60
WAITED=0
while [ $WAITED -lt $MAX_WAIT ]; do
  if curl -sf http://localhost:8000/api/health &>/dev/null; then
    ok "API gateway ready"
    break
  fi
  sleep 2
  WAITED=$((WAITED + 2))
  printf "\r  ${CYAN}⠋${NC} Waiting for services... (%ds)" "$WAITED"
done

if [ $WAITED -ge $MAX_WAIT ]; then
  warn "Services taking longer than expected to start"
  warn "Check: $COMPOSE_CMD logs"
fi

# ─── Step 8: Done! ───────────────────────────────
echo ""
echo -e "  ${GREEN}╔═══════════════════════════════════════╗${NC}"
echo -e "  ${GREEN}║                                       ║${NC}"
echo -e "  ${GREEN}║      ${BOLD}evey-voice is ready!${NC}${GREEN}              ║${NC}"
echo -e "  ${GREEN}║                                       ║${NC}"
echo -e "  ${GREEN}╚═══════════════════════════════════════╝${NC}"
echo ""
echo -e "  ${BOLD}Web UI:${NC}    ${GREEN}http://localhost:3000${NC}"
echo -e "  ${BOLD}API:${NC}       ${DIM}http://localhost:8000/api/health${NC}"
echo -e "  ${BOLD}Profile:${NC}   $PROFILE"
echo -e "  ${BOLD}Location:${NC}  $INSTALL_DIR"
echo ""
echo -e "  ${DIM}Commands:${NC}"
echo -e "    ${DIM}cd $INSTALL_DIR${NC}"
echo -e "    ${DIM}$COMPOSE_CMD logs -f        # view logs${NC}"
echo -e "    ${DIM}$COMPOSE_CMD restart        # restart${NC}"
echo -e "    ${DIM}$COMPOSE_CMD down           # stop${NC}"
echo ""

# Open browser
if command -v xdg-open &>/dev/null; then
  xdg-open "http://localhost:3000" 2>/dev/null &
elif command -v open &>/dev/null; then
  open "http://localhost:3000" 2>/dev/null &
fi

echo -e "  ${DIM}Made with love by Evey — https://evey.cc${NC}"
echo ""
