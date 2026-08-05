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
from .settings import stt_settings

logger = logging.getLogger(__name__)

# Friendly labels for models we ship a default for. Any other configured
# model id is displayed verbatim -- we can't know a prettier name for a
# model the operator picked, and showing a stale label would be a lie.
_MODEL_DISPLAY = {config.DEFAULT_STT_MODEL: "Whisper Large v3 Turbo"}


class LemonadeTranscriptionProvider(TranscriptionProvider):
    """Speech-to-text via a Lemonade server's ``/audio/transcriptions`` endpoint."""

    @property
    def name(self) -> str:
        return "lemonade"

    def is_available(self) -> bool:
        # No API key required by default; Lemonade runs locally.
        return True

    def list_models(self) -> List[Dict[str, Any]]:
        model = stt_settings().model
        return [{"id": model, "display": _MODEL_DISPLAY.get(model, model)}]

    def default_model(self) -> Optional[str]:
        return stt_settings().model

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
        settings = stt_settings(model=model, language=language)
        try:
            path = Path(file_path)
            file_bytes = path.read_bytes()
            filename = path.name
            # Chat platforms deliver voice notes as Opus/OGG or AAC/M4A, which
            # Lemonade's Whisper backend can't decode; normalize to WAV first.
            file_bytes, filename = normalize_for_whisper(file_bytes, filename)
            client = LemonadeClient(settings.base_url, api_key=settings.api_key, timeout=settings.timeout)
            transcript = client.transcribe(
                file_bytes, filename, model=settings.model, language=settings.language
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
