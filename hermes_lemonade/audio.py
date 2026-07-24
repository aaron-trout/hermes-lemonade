"""Audio normalization for Lemonade speech-to-text.

Lemonade's Whisper backend only decodes a narrow set of audio containers.
Verified live against a Lemonade instance: WAV and MP3 transcribe fine, but
Opus/OGG and AAC/M4A are rejected with ``whisper-server returned status 400:
Invalid request`` (surfaced as HTTP 500). Chat platforms deliver voice messages
as Opus/OGG (Telegram, WhatsApp, Signal) or AAC/M4A, so a raw voice note reaches
this plugin in a format the server cannot read.

This module transcodes inbound audio to Whisper-standard WAV (16 kHz mono PCM)
via ``ffmpeg`` before it is POSTed to the transcription endpoint. Formats the
server accepts directly are passed through untouched. When ``ffmpeg`` is not on
PATH, the original bytes are sent as-is (best effort) with a warning — WAV/MP3
still work; other formats will surface the server's rejection.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Tuple

logger = logging.getLogger(__name__)

# Container/codec extensions Lemonade's whisper-server accepts directly
# (verified live). Everything else is transcoded to WAV when ffmpeg is present.
_PASSTHROUGH_EXTENSIONS = {"wav", "mp3"}

# Whisper models are trained on 16 kHz mono audio; normalizing to this keeps the
# payload small and matches what the backend expects.
_WHISPER_SAMPLE_RATE = "16000"
_FFMPEG_TIMEOUT_SECONDS = 60


def normalize_for_whisper(file_bytes: bytes, filename: str) -> Tuple[bytes, str]:
    """Return ``(bytes, filename)`` ready for Lemonade's transcription endpoint.

    Already-compatible formats (WAV/MP3) are returned unchanged. Anything else is
    transcoded to 16 kHz mono PCM WAV via ffmpeg. If ffmpeg is unavailable, or the
    transcode fails, the original bytes are returned unchanged (best effort) so a
    server that happens to accept the format still works.
    """
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext in _PASSTHROUGH_EXTENSIONS:
        return file_bytes, filename

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        logger.warning(
            "ffmpeg not found on PATH; sending %s audio to Lemonade unconverted. "
            "Lemonade's Whisper backend rejects Opus/OGG and AAC/M4A voice notes — "
            "install ffmpeg to transcribe them.",
            ext or "unknown-format",
        )
        return file_bytes, filename

    try:
        proc = subprocess.run(
            [
                ffmpeg, "-nostdin", "-loglevel", "error",
                "-i", "pipe:0",
                "-ar", _WHISPER_SAMPLE_RATE, "-ac", "1", "-c:a", "pcm_s16le",
                "-f", "wav", "pipe:1",
            ],
            input=file_bytes,
            capture_output=True,
            timeout=_FFMPEG_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning(
            "ffmpeg transcode of %s audio failed (%s); sending unconverted.",
            ext or "unknown-format", exc,
        )
        return file_bytes, filename

    if proc.returncode != 0 or not proc.stdout:
        stderr = proc.stderr.decode("utf-8", "replace").strip()
        logger.warning(
            "ffmpeg could not transcode %s audio (exit %s): %s; sending unconverted.",
            ext or "unknown-format", proc.returncode, stderr[:200],
        )
        return file_bytes, filename

    new_name = (Path(filename).stem or "audio") + ".wav"
    return proc.stdout, new_name
