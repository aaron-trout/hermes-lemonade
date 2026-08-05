"""Resolves effective, config-aware settings for each Lemonade capability.

Hermes plugins cannot register their own config schema, so this module
reads Hermes' ``config.yaml`` directly (via ``hermes_cli.config``) at each
call, nested under ``<section>.lemonade`` (e.g. ``image_gen.lemonade``,
``tts.lemonade``, ``stt.lemonade``) -- a root-level ``lemonade:`` key would
fail Hermes' root-key validation.

Precedence (highest wins first), for every setting EXCEPT one noted below:

1. ``LEMONADE_BASE_URL`` / ``LEMONADE_API_KEY`` env vars -- connection
   settings only, always win. These are operator-level escape hatches
   (e.g. pointing a whole box at a different Lemonade instance) and should
   not be shadowed by anything in config.yaml.
2. ``<section>.lemonade.<key>`` in Hermes' ``config.yaml``.
3. The value Hermes' dispatcher forwarded as a call argument.
4. The module default in ``config.py``.

Why (2) beats (3): Hermes' dispatcher forwards *top-level*, less-specific
config values as call args -- for TTS it forwards top-level
``tts.voice`` / ``tts.model`` / ``tts.speed`` (see
``.hermes-src/tools/tts_tool.py`` around line 544), and for image_gen it
forwards top-level ``image_gen.model`` (``.hermes-src/tools/image_generation_tool.py``
around line 1262). Both are less specific than our own provider block, and
the built-in edge/openai TTS providers likewise let their own provider
block win over the forwarded top-level value. So provider-block-beats-
forwarded-arg here is consistent with the built-ins, not an exception to
their behavior.

The ONE exception is STT, where precedence is ``arg or block or default``
(argument beats block): Hermes' STT dispatcher
(``.hermes-src/tools/transcription_tools.py`` around lines 1765-1790)
ALREADY merges ``stt.lemonade.model`` and ``stt.lemonade.language`` into
the call args before invoking us. Re-reading the block at higher priority
here would make an explicit per-call ``model`` impossible to honour, since
it would always lose to the (identical-or-stale) block value the
dispatcher already folded in.

No caching happens in this module: ``load_config_readonly()`` is already
mtime-cached by ``hermes_cli``, so editing config.yaml takes effect on the
next call without a Hermes restart, and re-reading here is cheap.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

from . import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public settings objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ImageSettings:
    base_url: str
    api_key: Optional[str]
    timeout: float
    model: str
    steps: int
    cfg_scale: float


@dataclass(frozen=True)
class TTSSettings:
    base_url: str
    api_key: Optional[str]
    timeout: float
    model: str
    voice: str
    speed: float


@dataclass(frozen=True)
class STTSettings:
    base_url: str
    api_key: Optional[str]
    timeout: float
    model: str
    language: Optional[str]


def image_settings(*, model: Optional[str] = None) -> ImageSettings:
    block = _plugin_block("image_gen")
    return ImageSettings(
        base_url=config.resolve_base_url(_as_str(block.get("base_url"), None, key="image_gen.lemonade.base_url")),
        api_key=config.resolve_api_key(_as_str(block.get("api_key"), None, key="image_gen.lemonade.api_key")),
        timeout=_as_float(
            block.get("timeout"),
            config.DEFAULT_IMAGE_TIMEOUT_SECONDS,
            key="image_gen.lemonade.timeout",
            minimum=0,
            inclusive_minimum=False,
        ),
        model=_first_str(block.get("model"), model, config.DEFAULT_IMAGE_MODEL, key="image_gen.lemonade.model"),
        steps=_as_int(block.get("steps"), config.DEFAULT_IMAGE_STEPS, key="image_gen.lemonade.steps", minimum=1),
        cfg_scale=_as_float(
            block.get("cfg_scale"),
            config.DEFAULT_IMAGE_CFG_SCALE,
            key="image_gen.lemonade.cfg_scale",
            minimum=0,
            inclusive_minimum=False,
        ),
    )


def tts_settings(
    *,
    model: Optional[str] = None,
    voice: Optional[str] = None,
    speed: Optional[float] = None,
) -> TTSSettings:
    block = _plugin_block("tts")
    return TTSSettings(
        base_url=config.resolve_base_url(_as_str(block.get("base_url"), None, key="tts.lemonade.base_url")),
        api_key=config.resolve_api_key(_as_str(block.get("api_key"), None, key="tts.lemonade.api_key")),
        timeout=_as_float(
            block.get("timeout"),
            config.DEFAULT_AUDIO_TIMEOUT_SECONDS,
            key="tts.lemonade.timeout",
            minimum=0,
            inclusive_minimum=False,
        ),
        model=_first_str(block.get("model"), model, config.DEFAULT_TTS_MODEL, key="tts.lemonade.model"),
        voice=_first_str(block.get("voice"), voice, config.DEFAULT_TTS_VOICE, key="tts.lemonade.voice"),
        speed=_first_float(
            block.get("speed"),
            speed,
            config.DEFAULT_TTS_SPEED,
            key="tts.lemonade.speed",
            minimum=0.25,
            maximum=4.0,
        ),
    )


def stt_settings(*, model: Optional[str] = None, language: Optional[str] = None) -> STTSettings:
    block = _plugin_block("stt")
    # STT is the one exception to block-beats-arg: the dispatcher already
    # merged stt.lemonade.model / .language into the forwarded args, so the
    # arg must win here (see module docstring).
    resolved_model = _as_str(model, None, key="stt.model (forwarded arg)")
    if resolved_model is None:
        resolved_model = _as_str(block.get("model"), config.DEFAULT_STT_MODEL, key="stt.lemonade.model")

    resolved_language = _as_str(language, None, key="stt.language (forwarded arg)")
    if resolved_language is None:
        resolved_language = _as_str(block.get("language"), None, key="stt.lemonade.language")

    return STTSettings(
        base_url=config.resolve_base_url(_as_str(block.get("base_url"), None, key="stt.lemonade.base_url")),
        api_key=config.resolve_api_key(_as_str(block.get("api_key"), None, key="stt.lemonade.api_key")),
        timeout=_as_float(
            block.get("timeout"),
            config.DEFAULT_AUDIO_TIMEOUT_SECONDS,
            key="stt.lemonade.timeout",
            minimum=0,
            inclusive_minimum=False,
        ),
        model=resolved_model,
        language=resolved_language,
    )


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------


def _plugin_block(section: str) -> Dict[str, Any]:
    """Read ``<section>.lemonade`` from Hermes config.yaml (``{}`` on any failure).

    Guards each level with isinstance checks: a YAML ``tts.lemonade:`` with
    no children parses to ``None``, not ``{}``, and ``hermes_cli`` may not
    be importable at all outside a real Hermes checkout.
    """
    try:
        from hermes_cli.config import load_config_readonly

        cfg = load_config_readonly()
    except Exception as exc:
        logger.debug("Could not load Hermes config (hermes_cli unavailable?): %s", exc)
        return {}

    if not isinstance(cfg, dict):
        return {}
    section_block = cfg.get(section)
    if not isinstance(section_block, dict):
        return {}
    lemonade_block = section_block.get("lemonade")
    if not isinstance(lemonade_block, dict):
        return {}
    return lemonade_block


def _first_str(config_value: Any, forwarded_arg: Any, default: str, *, key: str) -> str:
    """Block-beats-arg resolution for a string setting.

    Tries ``config_value`` (the ``<section>.lemonade.<key>`` block) first,
    then ``forwarded_arg`` (what Hermes' dispatcher passed us), then
    ``default``. The default is assumed valid and returned as-is, bypassing
    ``_as_str``'s rejection logic.
    """
    for candidate in (config_value, forwarded_arg):
        coerced = _as_str(candidate, None, key=key)
        if coerced is not None:
            return coerced
    return default


def _first_float(
    config_value: Any,
    forwarded_arg: Any,
    default: float,
    *,
    key: str,
    minimum: float,
    maximum: float,
) -> float:
    """Block-beats-arg resolution for a clamped float (speed)."""
    for candidate in (config_value, forwarded_arg):
        if candidate is None:
            continue
        if isinstance(candidate, bool):
            logger.warning("Ignoring invalid %s=%r (bool is not a valid number)", key, candidate)
            continue
        if isinstance(candidate, (int, float)):
            return _clamp_float(float(candidate), minimum, maximum)
        if isinstance(candidate, str) and candidate.strip():
            try:
                return _clamp_float(float(candidate.strip()), minimum, maximum)
            except ValueError:
                logger.warning("Ignoring invalid %s=%r (not a number)", key, candidate)
                continue
    return _clamp_float(default, minimum, maximum)


def _clamp_float(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _as_str(value: Any, default: Optional[str], *, key: str) -> Optional[str]:
    """Coerce ``value`` to a non-empty, stripped string, or return ``default``.

    Rejects bool explicitly -- ``isinstance(True, int)`` is True in Python
    but a bool is also not a str, so this is belt-and-suspenders -- and
    rejects empty/whitespace-only strings (a config author's way of
    "unsetting" a key, or Hermes' ``config set`` mis-coercion, e.g.
    ``hermes config set tts.lemonade.voice off`` writes YAML ``False``).
    """
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, str):
        logger.warning("Ignoring invalid %s=%r (expected a string)", key, value)
        return default
    stripped = value.strip()
    if not stripped:
        logger.warning("Ignoring invalid %s=%r (empty string)", key, value)
        return default
    return stripped


def _as_int(value: Any, default: int, *, key: str, minimum: int) -> int:
    """Coerce ``value`` to an int >= ``minimum``, or return ``default``."""
    if value is None:
        return default
    if isinstance(value, bool):
        logger.warning("Ignoring invalid %s=%r (bool is not a valid integer)", key, value)
        return default
    if isinstance(value, int):
        candidate = value
    elif isinstance(value, str) and value.strip():
        try:
            candidate = int(value.strip())
        except ValueError:
            logger.warning("Ignoring invalid %s=%r (not an integer)", key, value)
            return default
    else:
        logger.warning("Ignoring invalid %s=%r (expected an integer)", key, value)
        return default
    if candidate < minimum:
        logger.warning("Ignoring invalid %s=%r (must be >= %s)", key, value, minimum)
        return default
    return candidate


def _as_float(
    value: Any,
    default: float,
    *,
    key: str,
    minimum: float,
    inclusive_minimum: bool = True,
) -> float:
    """Coerce ``value`` to a float satisfying the minimum bound, or return ``default``.

    ``inclusive_minimum=False`` is used for strictly-positive settings
    (cfg_scale, timeout) where the minimum itself (0) is not a valid value.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        logger.warning("Ignoring invalid %s=%r (bool is not a valid number)", key, value)
        return default
    if isinstance(value, (int, float)):
        candidate = float(value)
    elif isinstance(value, str) and value.strip():
        try:
            candidate = float(value.strip())
        except ValueError:
            logger.warning("Ignoring invalid %s=%r (not a number)", key, value)
            return default
    else:
        logger.warning("Ignoring invalid %s=%r (expected a number)", key, value)
        return default
    valid = candidate >= minimum if inclusive_minimum else candidate > minimum
    if not valid:
        logger.warning("Ignoring invalid %s=%r (must be %s %s)", key, value, ">=" if inclusive_minimum else ">", minimum)
        return default
    return candidate
