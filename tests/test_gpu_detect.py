"""Tests for GPU detection module."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'gateway'))

from gpu_detect import detect_gpu, GPUInfo, to_dict


def test_detect_gpu_returns_gpuinfo():
    info = detect_gpu()
    assert isinstance(info, GPUInfo)
    assert info.vendor in ("nvidia", "amd", "apple", "none")
    assert info.profile in ("full", "lite", "cpu")
    assert isinstance(info.reason, str)
    assert len(info.reason) > 0


def test_gpuinfo_defaults():
    info = GPUInfo()
    assert info.vendor == "none"
    assert info.profile == "cpu"
    assert info.vram_mb == 0


def test_to_dict():
    info = GPUInfo(vendor="nvidia", name="Test GPU", vram_mb=8192, profile="full")
    d = to_dict(info)
    assert isinstance(d, dict)
    assert d["vendor"] == "nvidia"
    assert d["vram_mb"] == 8192
    assert d["profile"] == "full"


def test_profile_logic():
    """Profile should be 'full' for 4GB+, 'lite' for less."""
    info = detect_gpu()
    if info.vendor == "nvidia":
        if info.vram_mb >= 4096:
            assert info.profile == "full"
        else:
            assert info.profile in ("lite", "cpu")
    elif info.vendor == "none":
        assert info.profile == "cpu"
