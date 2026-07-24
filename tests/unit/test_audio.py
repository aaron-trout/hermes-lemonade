"""Unit tests for hermes_lemonade.audio.normalize_for_whisper.

Lemonade's Whisper backend only decodes a narrow set of formats, so inbound
voice notes (Opus/OGG, AAC/M4A) must be transcoded to WAV before upload. These
tests mock ffmpeg (subprocess) — no real transcoding or server calls.
"""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from hermes_lemonade.audio import normalize_for_whisper


@pytest.mark.parametrize("filename", ["voice.wav", "clip.mp3", "CLIP.MP3", "a.WaV"])
def test_passthrough_formats_are_untouched_and_skip_ffmpeg(filename):
    with patch("hermes_lemonade.audio.shutil.which") as which:
        out_bytes, out_name = normalize_for_whisper(b"original-bytes", filename)
    assert (out_bytes, out_name) == (b"original-bytes", filename)
    which.assert_not_called()


def test_non_passthrough_format_is_transcoded_to_wav():
    fake = SimpleNamespace(returncode=0, stdout=b"RIFF-wav-bytes", stderr=b"")
    with patch("hermes_lemonade.audio.shutil.which", return_value="/usr/bin/ffmpeg"), \
        patch("hermes_lemonade.audio.subprocess.run", return_value=fake) as run:
        out_bytes, out_name = normalize_for_whisper(b"opus-bytes", "note.ogg")

    assert out_bytes == b"RIFF-wav-bytes"
    assert out_name == "note.wav"
    # ffmpeg was fed the original bytes on stdin.
    _, kwargs = run.call_args
    assert kwargs["input"] == b"opus-bytes"


def test_missing_ffmpeg_returns_original_bytes():
    with patch("hermes_lemonade.audio.shutil.which", return_value=None):
        out = normalize_for_whisper(b"opus-bytes", "note.ogg")
    assert out == (b"opus-bytes", "note.ogg")


def test_ffmpeg_failure_falls_back_to_original_bytes():
    fake = SimpleNamespace(returncode=1, stdout=b"", stderr=b"boom")
    with patch("hermes_lemonade.audio.shutil.which", return_value="/usr/bin/ffmpeg"), \
        patch("hermes_lemonade.audio.subprocess.run", return_value=fake):
        out = normalize_for_whisper(b"opus-bytes", "note.ogg")
    assert out == (b"opus-bytes", "note.ogg")


def test_ffmpeg_raising_falls_back_to_original_bytes():
    with patch("hermes_lemonade.audio.shutil.which", return_value="/usr/bin/ffmpeg"), \
        patch("hermes_lemonade.audio.subprocess.run", side_effect=OSError("no exec")):
        out = normalize_for_whisper(b"opus-bytes", "note.ogg")
    assert out == (b"opus-bytes", "note.ogg")


def test_extensionless_filename_is_transcoded_with_audio_wav_name():
    fake = SimpleNamespace(returncode=0, stdout=b"wav", stderr=b"")
    with patch("hermes_lemonade.audio.shutil.which", return_value="/usr/bin/ffmpeg"), \
        patch("hermes_lemonade.audio.subprocess.run", return_value=fake):
        _, out_name = normalize_for_whisper(b"raw", "voicemsg")
    assert out_name == "voicemsg.wav"
