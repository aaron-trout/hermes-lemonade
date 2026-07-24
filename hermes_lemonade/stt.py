"""Speech-to-text provider backed by a Lemonade server.

Implements hermes-agent's ``TranscriptionProvider`` ABC
(``agent.transcription_provider.TranscriptionProvider``) so this plugin can
register itself as an STT backend under the name ``lemonade``.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent.transcription_provider import TranscriptionProvider

from . import config
from .audio import normalize_for_whisper
from .client import LemonadeClient

logger = logging.getLogger(__name__)


class LemonadeTranscriptionProvider(TranscriptionProvider):
    """Speech-to-text via a Lemonade server's ``/audio/transcriptions`` endpoint."""

    @property
    def name(self) -> str:
        return "lemonade"

    def is_available(self) -> bool:
        # No API key required by default; Lemonade runs locally.
        return True

    def list_models(self) -> List[Dict[str, Any]]:
        return [{"id": config.STT_MODEL, "display": "Whisper Large v3 Turbo"}]

    def default_model(self) -> Optional[str]:
        return config.STT_MODEL

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Lemonade",
            "badge": "local",
            "tag": "Local speech-to-text via a Lemonade server (Whisper)",
            "env_vars": [],
        }

    def transcribe(
        self,
        file_path: str,
        *,
        model: Optional[str] = None,
        language: Optional[str] = None,
        **extra: Any,
    ) -> Dict[str, Any]:
        # `model` is accepted for ABC compliance, but Lemonade only exposes a
        # single hardcoded STT model for this iteration (config.STT_MODEL) —
        # the passed value is ignored, mirroring how the TTS provider treats
        # its own `model` parameter (see project decision on hardcoded models).
        try:
            path = Path(file_path)
            file_bytes = path.read_bytes()
            filename = path.name
            # Chat platforms deliver voice notes as Opus/OGG or AAC/M4A, which
            # Lemonade's Whisper backend can't decode; normalize to WAV first.
            file_bytes, filename = normalize_for_whisper(file_bytes, filename)
            transcript = LemonadeClient().transcribe(
                file_bytes, filename, language=language
            )
        except Exception as exc:  # noqa: BLE001 - must never raise, always return envelope
            logger.exception("Lemonade transcription failed for %s", file_path)
            return {
                "success": False,
                "transcript": "",
                "error": str(exc),
                "provider": "lemonade",
            }

        return {
            "success": True,
            "transcript": transcript,
            "provider": "lemonade",
        }
