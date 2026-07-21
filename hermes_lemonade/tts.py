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

logger = logging.getLogger(__name__)

# Response formats Lemonade's /api/v1/audio/speech endpoint actually accepts,
# per live-server research against a v11.0.0 instance: mp3, wav, opus, pcm.
# The ABC's VALID_OUTPUT_FORMATS also allows "ogg" and "flac", which Lemonade
# does NOT support -- those get remapped to "wav" in synthesize() below.
_LEMONADE_SUPPORTED_FORMATS = frozenset({"mp3", "wav", "opus", "pcm"})
_FORMAT_FALLBACK = "wav"

# NOTE: this voice list is a small curated subset, NOT an exhaustive or
# confirmed enumeration from Lemonade's own docs/API. Kokoro-82M (the model
# backing kokoro-v1) ships many more voices; the ids below follow the
# underlying Kokoro naming convention (<lang><gender>_<name>) inferred from
# community references, not something Lemonade enumerates for us. Callers
# are free to pass any valid Kokoro voice string even if it isn't listed
# here -- Lemonade will accept it as long as the model recognizes it.
_KNOWN_VOICES: List[Dict[str, Any]] = [
    {"id": "af_heart", "display": "Heart (US female)", "language": "en-US", "gender": "female"},
    {"id": "af_sky", "display": "Sky (US female)", "language": "en-US", "gender": "female"},
    {"id": "am_adam", "display": "Adam (US male)", "language": "en-US", "gender": "male"},
    {"id": "am_michael", "display": "Michael (US male)", "language": "en-US", "gender": "male"},
    {"id": "bf_emma", "display": "Emma (UK female)", "language": "en-GB", "gender": "female"},
    {"id": "bm_george", "display": "George (UK male)", "language": "en-GB", "gender": "male"},
]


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
        return list(_KNOWN_VOICES)

    def list_models(self) -> List[Dict[str, Any]]:
        return [{"id": config.TTS_MODEL, "display": "Kokoro v1"}]

    def default_model(self) -> Optional[str]:
        return config.TTS_MODEL

    def default_voice(self) -> Optional[str]:
        # Matches config.TTS_DEFAULT_VOICE, which also happens to be
        # list_voices()[0]["id"] -- stated explicitly here to avoid coupling
        # the default to curated-list ordering.
        return config.TTS_DEFAULT_VOICE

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
        resolved_voice = voice or config.TTS_DEFAULT_VOICE
        resolved_speed = speed if speed is not None else 1.0
        # `model` is accepted for ABC compliance, but Lemonade only exposes a
        # single TTS model (config.TTS_MODEL); the passed-in value is ignored
        # rather than validated so callers don't need to know Lemonade's
        # single-model quirk.
        del model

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

        audio_bytes = LemonadeClient().speech(
            text,
            voice=resolved_voice,
            response_format=resolved_format,
            speed=resolved_speed,
        )

        Path(target_path).write_bytes(audio_bytes)
        return target_path
