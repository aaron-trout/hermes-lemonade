"""Defaults and connection helpers for the Lemonade plugin.

This module holds only module-level *defaults* and parameterised helpers.
Effective, config-aware values (env > Hermes config.yaml > forwarded call
arg > these defaults) are resolved by :mod:`hermes_lemonade.settings` --
see that module's docstring for the full precedence rule.

Connection settings (base URL / API key) follow their own, simpler
precedence here: the ``LEMONADE_BASE_URL`` / ``LEMONADE_API_KEY``
environment variables win when set; otherwise the caller-supplied
``configured`` value (typically read from Hermes config.yaml by
``settings.py``) is used; otherwise :data:`DEFAULT_BASE_URL` (or ``None``
for the API key).
"""

import os
from typing import Dict, Optional

BASE_URL_ENV = "LEMONADE_BASE_URL"
API_KEY_ENV = "LEMONADE_API_KEY"
DEFAULT_BASE_URL = "http://localhost:13305"

# Module defaults -- overridable via Hermes config.yaml (see settings.py).
DEFAULT_IMAGE_MODEL = "Flux-2-Klein-4B"
DEFAULT_IMAGE_STEPS = 4
DEFAULT_IMAGE_CFG_SCALE = 1.0
DEFAULT_TTS_MODEL = "kokoro-v1"
DEFAULT_TTS_VOICE = "af_heart"
DEFAULT_TTS_SPEED = 1.0
DEFAULT_STT_MODEL = "Whisper-Large-v3-Turbo"

# Hermes' image_gen aspect_ratio vocabulary -> Lemonade "WIDTHxHEIGHT" size strings.
# Non-square sizes are 16:9-ish and divisible-by-64 (required by most diffusion backends).
# Deliberately NOT configurable -- these are protocol-level, not a user preference.
SIZES: Dict[str, str] = {
    "landscape": "1216x832",
    "square": "1024x1024",
    "portrait": "832x1216",
}

# First call to a not-yet-loaded model can take 30-60s+ to cold-load on the
# Lemonade side; image gen is the slowest. Audio ops are comparatively fast
# once the model is resident but still get a generous timeout.
DEFAULT_IMAGE_TIMEOUT_SECONDS = 300
DEFAULT_AUDIO_TIMEOUT_SECONDS = 120


def resolve_base_url(configured: Optional[str] = None) -> str:
    """Resolve the effective Lemonade base URL, with no trailing slash.

    Precedence: ``LEMONADE_BASE_URL`` env var > ``configured`` >
    :data:`DEFAULT_BASE_URL`.
    """
    value = os.environ.get(BASE_URL_ENV) or configured or DEFAULT_BASE_URL
    return value.rstrip("/")


def resolve_api_key(configured: Optional[str] = None) -> Optional[str]:
    """Resolve the effective Lemonade API key, or None if not set.

    Precedence: ``LEMONADE_API_KEY`` env var > ``configured`` > None.
    A configured value that is empty/whitespace-only is treated as unset.
    """
    env_value = os.environ.get(API_KEY_ENV)
    if env_value:
        return env_value
    if configured and configured.strip():
        return configured
    return None


def api_url(base_url: str, path: str) -> str:
    """Build a full URL under Lemonade's /api/v1 prefix.

    ``path`` should NOT have a leading slash, e.g.
    ``api_url(base_url, "images/generations")``.
    """
    return f"{base_url}/api/v1/{path.lstrip('/')}"


def auth_headers(api_key: Optional[str]) -> Dict[str, str]:
    """Return an Authorization header dict, or {} if no API key is configured.

    Lemonade does not require auth by default; this only sends a header when
    an API key has been resolved (see :func:`resolve_api_key`).
    """
    if not api_key:
        return {}
    return {"Authorization": f"Bearer {api_key}"}
