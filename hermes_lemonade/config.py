"""Configuration and constants for the Lemonade plugin.

Base URL and (optional) API key come from environment variables so the
plugin can point at any Lemonade instance without code changes. Models are
hardcoded for this iteration (see project docs for why).
"""

import os
from typing import Dict, Optional

BASE_URL_ENV = "LEMONADE_BASE_URL"
API_KEY_ENV = "LEMONADE_API_KEY"
DEFAULT_BASE_URL = "http://localhost:13305"

# Hardcoded models for this iteration (config-driven selection is a follow-up).
IMAGE_MODEL = "Flux-2-Klein-4B"
IMAGE_STEPS = 4
IMAGE_CFG_SCALE = 1.0
TTS_MODEL = "kokoro-v1"
TTS_DEFAULT_VOICE = "af_heart"
STT_MODEL = "Whisper-Large-v3-Turbo"

# Hermes' image_gen aspect_ratio vocabulary -> Lemonade "WIDTHxHEIGHT" size strings.
# Non-square sizes are 16:9-ish and divisible-by-64 (required by most diffusion backends).
SIZES: Dict[str, str] = {
    "landscape": "1216x832",
    "square": "1024x1024",
    "portrait": "832x1216",
}

# First call to a not-yet-loaded model can take 30-60s+ to cold-load on the
# Lemonade side; image gen is the slowest. Audio ops are comparatively fast
# once the model is resident but still get a generous timeout.
IMAGE_TIMEOUT_SECONDS = 300
AUDIO_TIMEOUT_SECONDS = 120


def base_url() -> str:
    """Return the configured Lemonade base URL, with no trailing slash."""
    value = os.environ.get(BASE_URL_ENV, DEFAULT_BASE_URL)
    return value.rstrip("/")


def api_url(path: str) -> str:
    """Build a full URL under Lemonade's /api/v1 prefix.

    ``path`` should NOT have a leading slash, e.g. api_url("images/generations").
    """
    return f"{base_url()}/api/v1/{path.lstrip('/')}"


def api_key() -> Optional[str]:
    """Return the configured Lemonade API key, or None if not set."""
    value = os.environ.get(API_KEY_ENV)
    return value if value else None


def auth_headers() -> Dict[str, str]:
    """Return an Authorization header dict, or {} if no API key is configured.

    Lemonade does not require auth by default; this only sends a header when
    the operator has explicitly configured LEMONADE_API_KEY.
    """
    key = api_key()
    if not key:
        return {}
    return {"Authorization": f"Bearer {key}"}
