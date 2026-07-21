"""Generates tests/fixtures/sample.wav.

Why this exists: a lightweight, deterministic, dependency-free audio
fixture for any test that needs a valid-but-uninteresting WAV file without
depending on Lemonade's TTS being reachable (the TTS/STT integration
roundtrip test synthesizes its own audio dynamically and doesn't need this
fixture -- this is for future STT-only tests that shouldn't require
network).

Uses ONLY the stdlib (wave + math + struct) -- no external deps, no
network. Run directly to (re)generate the checked-in fixture:

    python3 tests/fixtures/generate_sample_audio.py
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 16_000
DURATION_SECONDS = 1.0
FREQUENCY_HZ = 440.0  # concert-pitch A4 -- arbitrary but recognizable
AMPLITUDE = 0.5  # fraction of full 16-bit scale, to avoid clipping
OUTPUT_PATH = Path(__file__).with_name("sample.wav")


def generate_sine_wave(
    path: Path,
    *,
    sample_rate: int = SAMPLE_RATE,
    duration_seconds: float = DURATION_SECONDS,
    frequency_hz: float = FREQUENCY_HZ,
    amplitude: float = AMPLITUDE,
) -> Path:
    """Write a mono 16-bit PCM sine-wave WAV file to ``path``."""
    n_samples = int(sample_rate * duration_seconds)
    max_amplitude = int(amplitude * 32767)

    frames = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        value = int(max_amplitude * math.sin(2 * math.pi * frequency_hz * t))
        frames += struct.pack("<h", value)

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)  # mono
        wav_file.setsampwidth(2)  # 16-bit
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(bytes(frames))

    return path


if __name__ == "__main__":
    out = generate_sine_wave(OUTPUT_PATH)
    print(f"wrote {out} ({out.stat().st_size} bytes)")
