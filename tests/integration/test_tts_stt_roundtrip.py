"""Integration test: real TTS synthesis followed by real STT transcription
against a live Lemonade server.

Instantiates LemonadeTTSProvider and LemonadeTranscriptionProvider directly
(no need to go through Hermes' full plugin registry -- that's covered by
test_plugin_loads.py). Synthesizes a short, distinctive phrase to a wav
file, sanity-checks the file looks like real audio (size + RIFF/WAVE
header), then feeds that same file into the transcription provider and
checks we get a non-empty transcript back.

Requires LEMONADE_BASE_URL to point at a reachable Lemonade instance;
silently skipped otherwise (see pytestmark below).
"""

from __future__ import annotations

import os

import pytest

from hermes_lemonade.stt import LemonadeTranscriptionProvider
from hermes_lemonade.tts import LemonadeTTSProvider

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("LEMONADE_BASE_URL"),
        reason="LEMONADE_BASE_URL not set",
    ),
]

PHRASE = "The quick brown fox jumps over the lazy dog"


def test_tts_then_stt_roundtrip(tmp_path):
    tts_provider = LemonadeTTSProvider()
    stt_provider = LemonadeTranscriptionProvider()

    wav_path = str(tmp_path / "roundtrip.wav")
    result_path = tts_provider.synthesize(PHRASE, wav_path, format="wav")

    assert os.path.exists(result_path)
    size = os.path.getsize(result_path)
    assert size > 1000, f"synthesized wav file suspiciously small ({size} bytes)"

    with open(result_path, "rb") as f:
        header = f.read(12)
    assert header[0:4] == b"RIFF", "synthesized file missing RIFF header"
    assert header[8:12] == b"WAVE", "synthesized file missing WAVE header"

    transcription = stt_provider.transcribe(result_path)

    assert transcription["success"] is True, transcription.get("error")
    assert isinstance(transcription["transcript"], str)
    assert transcription["transcript"].strip() != ""
