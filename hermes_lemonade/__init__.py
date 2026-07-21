"""Hermes agent plugin: image generation, TTS, and STT via a Lemonade server.

Registers three provider classes against hermes-agent's native extension
points (see agent/image_gen_provider.py, agent/tts_provider.py,
agent/transcription_provider.py) so Lemonade backs Hermes' existing
image_generate / text_to_speech / transcribe_audio tools. Activate by
setting image_gen.provider / tts.provider / stt.provider to "lemonade" in
Hermes' config.yaml (see docs/DEVELOPMENT.md).
"""

from .image_gen import LemonadeImageGenProvider
from .stt import LemonadeTranscriptionProvider
from .tts import LemonadeTTSProvider

__all__ = [
    "LemonadeImageGenProvider",
    "LemonadeTTSProvider",
    "LemonadeTranscriptionProvider",
    "register",
]


def register(ctx) -> None:
    """Plugin entry point — called once by Hermes' PluginManager at startup."""
    ctx.register_image_gen_provider(LemonadeImageGenProvider())
    ctx.register_tts_provider(LemonadeTTSProvider())
    ctx.register_transcription_provider(LemonadeTranscriptionProvider())
