"""TTS provider that synthesizes speech via a Lemonade server (Kokoro).

Wraps :class:`hermes_lemonade.client.LemonadeClient` in hermes-agent's
``TTSProvider`` ABC (see ``agent/tts_provider.py``) so the plugin can be
registered as ``tts.provider: lemonade`` in Hermes config.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent.tts_provider import TTSProvider, resolve_output_format

from . import config
from .client import LemonadeClient
from .settings import tts_settings

logger = logging.getLogger(__name__)

# Response formats Lemonade's /api/v1/audio/speech endpoint actually accepts,
# per live-server research against a v11.0.0 instance: mp3, wav, opus, pcm.
# The ABC's VALID_OUTPUT_FORMATS also allows "ogg" and "flac", which Lemonade
# does NOT support -- those get remapped to "wav" in synthesize() below.
_LEMONADE_SUPPORTED_FORMATS = frozenset({"mp3", "wav", "opus", "pcm"})
_FORMAT_FALLBACK = "wav"

# Friendly labels for models we ship a default for. Any other configured
# model id is displayed verbatim -- we can't know a prettier name for a
# model the operator picked, and showing a stale label would be a lie.
_MODEL_DISPLAY = {config.DEFAULT_TTS_MODEL: "Kokoro v1"}


class LemonadeTTSProvider(TTSProvider):
    """Text-to-speech via a Lemonade server's Kokoro-backed /audio/speech endpoint."""

    @property
    def name(self) -> str:
        return "lemonade"

    def is_available(self) -> bool:
        # No API key is required by default (Lemonade is typically a local
        # server); LEMONADE_API_KEY is optional. Always report available --
        # actual reachability failures surface as LemonadeError at call time.
        return True

    @property
    def voice_compatible(self) -> bool:
        # Synthesized speech is a good fit for voice-bubble delivery; the
        # gateway will ffmpeg-convert to Opus if the delivery channel needs it.
        return True

    def list_voices(self) -> List[Dict[str, Any]]:
        return [{"id": tts_settings().voice}]

    def list_models(self) -> List[Dict[str, Any]]:
        model = tts_settings().model
        return [{"id": model, "display": _MODEL_DISPLAY.get(model, model)}]

    def default_model(self) -> Optional[str]:
        return tts_settings().model

    def default_voice(self) -> Optional[str]:
        return tts_settings().voice

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Lemonade",
            "badge": "local",
            "tag": "Local text-to-speech via a Lemonade server (Kokoro)",
            "env_vars": [],
        }

    def synthesize(
        self,
        text: str,
        output_path: str,
        *,
        voice: Optional[str] = None,
        model: Optional[str] = None,
        speed: Optional[float] = None,
        format: str = "mp3",
        **extra: Any,
    ) -> str:
        resolved_format = resolve_output_format(format)
        settings = tts_settings(model=model, voice=voice, speed=speed)

        target_path = output_path
        if resolved_format not in _LEMONADE_SUPPORTED_FORMATS:
            logger.warning(
                "Lemonade TTS does not support format %r; falling back to %r",
                resolved_format,
                _FORMAT_FALLBACK,
            )
            resolved_format = _FORMAT_FALLBACK
            suffix = Path(output_path).suffix.lstrip(".").lower()
            if suffix != resolved_format:
                target_path = str(Path(output_path).with_suffix(f".{resolved_format}"))

        client = LemonadeClient(settings.base_url, api_key=settings.api_key, timeout=settings.timeout)
        audio_bytes = client.speech(
            text,
            model=settings.model,
            voice=settings.voice,
            response_format=resolved_format,
            speed=settings.speed,
        )

        Path(target_path).write_bytes(audio_bytes)
        return target_path
