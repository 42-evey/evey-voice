"""GPU detection for evey-voice. Works on Linux, macOS, Windows.

Returns a GPUInfo dict with:
  vendor: "nvidia" | "amd" | "apple" | "none"
  name: str (e.g. "NVIDIA RTX 5080")
  vram_mb: int (0 if unknown)
  cuda_version: str | None
  compute_capability: str | None (e.g. "12.0")
  profile: "full" | "lite" | "cpu"
  reason: str (why this profile was chosen)
"""

import json
import platform
import shutil
import subprocess
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class GPUInfo:
    vendor: str = "none"
    name: str = "No GPU detected"
    vram_mb: int = 0
    cuda_version: Optional[str] = None
    compute_capability: Optional[str] = None
    driver_version: Optional[str] = None
    profile: str = "cpu"
    reason: str = "No GPU found — using CPU mode (Kokoro only)"


def detect_nvidia() -> Optional[GPUInfo]:
    """Detect NVIDIA GPU via nvidia-smi."""
    if not shutil.which("nvidia-smi"):
        return None

    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version,compute_cap",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode != 0:
            return None

        line = r.stdout.strip().split("\n")[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 4:
            return None

        name, vram_str, driver, compute = parts
        vram = int(float(vram_str))

        # Determine CUDA version from driver
        cuda_version = None
        try:
            r2 = subprocess.run(
                ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=5,
            )
            driver_ver = r2.stdout.strip()
            # Map driver version to CUDA version (approximate)
            major = int(driver_ver.split(".")[0])
            if major >= 570:
                cuda_version = "12.8"
            elif major >= 550:
                cuda_version = "12.4"
            elif major >= 535:
                cuda_version = "12.2"
            elif major >= 525:
                cuda_version = "12.0"
            elif major >= 520:
                cuda_version = "11.8"
            else:
                cuda_version = "11.x"
        except Exception:
            pass

        # Determine profile based on VRAM
        if vram >= 4096:
            profile = "full"
            reason = f"{name} with {vram}MB VRAM — both engines available"
        elif vram >= 2048:
            profile = "lite"
            reason = f"{name} with {vram}MB VRAM — Kokoro GPU + Chatterbox too heavy"
        else:
            profile = "lite"
            reason = f"{name} with {vram}MB VRAM — limited VRAM, Kokoro only"

        return GPUInfo(
            vendor="nvidia",
            name=f"NVIDIA {name}",
            vram_mb=vram,
            cuda_version=cuda_version,
            compute_capability=compute,
            driver_version=driver,
            profile=profile,
            reason=reason,
        )
    except Exception:
        return None


def detect_amd() -> Optional[GPUInfo]:
    """Detect AMD GPU via rocm-smi."""
    if not shutil.which("rocm-smi"):
        return None

    try:
        r = subprocess.run(
            ["rocm-smi", "--showproductname", "--json"],
            capture_output=True, text=True, timeout=10,
        )
        if r.returncode != 0:
            return None

        data = json.loads(r.stdout)
        # ROCm JSON format varies — try to extract name
        name = "AMD GPU"
        for card in data.values():
            if isinstance(card, dict) and "Card Series" in card:
                name = card["Card Series"]
                break

        return GPUInfo(
            vendor="amd",
            name=name,
            vram_mb=0,  # Hard to get reliably from rocm-smi
            profile="lite",
            reason=f"{name} detected — ROCm support (Kokoro only, Chatterbox needs CUDA)",
        )
    except Exception:
        return None


def detect_apple() -> Optional[GPUInfo]:
    """Detect Apple Silicon via sysctl."""
    if platform.system() != "Darwin":
        return None

    try:
        r = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True, text=True, timeout=5,
        )
        brand = r.stdout.strip()
        if "Apple" not in brand:
            return None

        # Get unified memory (shared with GPU)
        r2 = subprocess.run(
            ["sysctl", "-n", "hw.memsize"],
            capture_output=True, text=True, timeout=5,
        )
        total_ram_mb = int(r2.stdout.strip()) // (1024 * 1024)
        # Apple Silicon typically shares ~75% of RAM with GPU
        estimated_vram = int(total_ram_mb * 0.75)

        return GPUInfo(
            vendor="apple",
            name=f"{brand} (MPS)",
            vram_mb=estimated_vram,
            profile="lite",
            reason=f"{brand} — MPS backend (Kokoro GPU, Chatterbox not yet supported on MPS)",
        )
    except Exception:
        return None


def detect_gpu() -> GPUInfo:
    """Detect GPU and return info with recommended profile.

    Priority: NVIDIA (best support) > AMD (ROCm) > Apple (MPS) > CPU
    """
    # Try NVIDIA first (best CUDA support)
    info = detect_nvidia()
    if info:
        return info

    # Try AMD
    info = detect_amd()
    if info:
        return info

    # Try Apple Silicon
    info = detect_apple()
    if info:
        return info

    # No GPU
    return GPUInfo()


def to_dict(info: GPUInfo) -> dict:
    return asdict(info)


if __name__ == "__main__":
    info = detect_gpu()
    print(json.dumps(to_dict(info), indent=2))
