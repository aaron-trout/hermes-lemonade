"""Unit tests for hermes_lemonade.settings.

Covers the effective-config resolution for all three sections: module
defaults, config.yaml block values, env var overrides, the block-beats-arg
precedence (image_gen / tts) vs. the arg-beats-block exception (stt), and
the type-coercion guards that protect against Hermes' ``config set``
mis-coercing untyped keys (e.g. writing YAML ``False`` for
``tts.lemonade.voice off``).

tests/conftest.py's autouse ``hermes_home`` fixture points HERMES_HOME at a
tmp dir and clears LEMONADE_BASE_URL / LEMONADE_API_KEY for every test in
this file, so config.yaml reads here never touch the developer's real
``~/.hermes/config.yaml`` or leak env vars from the host shell.
"""

from __future__ import annotations

from hermes_lemonade import config, settings


def test_hermes_cli_is_importable():
    """Guard against the ImportError-fallback path silently no-opping.

    If hermes_cli were NOT importable, every _plugin_block() call would
    return {} and every test below asserting "config block value is
    honoured" would still pass -- but for the wrong reason (the read
    failed, not "the block correctly overrode the default"). This test
    makes that failure mode visible instead of letting the whole file be
    vacuously green.
    """
    import hermes_cli  # noqa: F401


# ---------------------------------------------------------------------------
# Empty config -> defaults
# ---------------------------------------------------------------------------


def test_image_settings_defaults_when_config_empty(lemonade_config):
    lemonade_config({})
    result = settings.image_settings()
    assert result.base_url == config.DEFAULT_BASE_URL
    assert result.api_key is None
    assert result.timeout == config.DEFAULT_IMAGE_TIMEOUT_SECONDS
    assert result.model == config.DEFAULT_IMAGE_MODEL
    assert result.steps == config.DEFAULT_IMAGE_STEPS
    assert result.cfg_scale == config.DEFAULT_IMAGE_CFG_SCALE


def test_tts_settings_defaults_when_config_empty(lemonade_config):
    lemonade_config({})
    result = settings.tts_settings()
    assert result.base_url == config.DEFAULT_BASE_URL
    assert result.api_key is None
    assert result.timeout == config.DEFAULT_AUDIO_TIMEOUT_SECONDS
    assert result.model == config.DEFAULT_TTS_MODEL
    assert result.voice == config.DEFAULT_TTS_VOICE
    assert result.speed == config.DEFAULT_TTS_SPEED


def test_stt_settings_defaults_when_config_empty(lemonade_config):
    lemonade_config({})
    result = settings.stt_settings()
    assert result.base_url == config.DEFAULT_BASE_URL
    assert result.api_key is None
    assert result.timeout == config.DEFAULT_AUDIO_TIMEOUT_SECONDS
    assert result.model == config.DEFAULT_STT_MODEL
    assert result.language is None


def test_settings_defaults_when_section_totally_absent(lemonade_config):
    """No image_gen / tts / stt key at all in config.yaml."""
    lemonade_config({"unrelated": {"key": "value"}})
    assert settings.image_settings().model == config.DEFAULT_IMAGE_MODEL
    assert settings.tts_settings().voice == config.DEFAULT_TTS_VOICE
    assert settings.stt_settings().model == config.DEFAULT_STT_MODEL


def test_tts_lemonade_null_yields_defaults_without_raising(lemonade_config):
    """``tts: {lemonade: null}`` parses to None, not {} -- must not raise."""
    lemonade_config({"tts": {"lemonade": None}})
    result = settings.tts_settings()
    assert result.model == config.DEFAULT_TTS_MODEL
    assert result.voice == config.DEFAULT_TTS_VOICE
    assert result.speed == config.DEFAULT_TTS_SPEED


# ---------------------------------------------------------------------------
# Config block values honoured, for every key
# ---------------------------------------------------------------------------


def test_image_settings_honours_every_config_key(lemonade_config):
    lemonade_config(
        {
            "image_gen": {
                "lemonade": {
                    "base_url": "http://box:9999",
                    "api_key": "img-key",
                    "timeout": 42,
                    "model": "cfg-model",
                    "steps": 8,
                    "cfg_scale": 2.5,
                }
            }
        }
    )
    result = settings.image_settings()
    assert result.base_url == "http://box:9999"
    assert result.api_key == "img-key"
    assert result.timeout == 42
    assert result.model == "cfg-model"
    assert result.steps == 8
    assert result.cfg_scale == 2.5


def test_tts_settings_honours_every_config_key(lemonade_config):
    lemonade_config(
        {
            "tts": {
                "lemonade": {
                    "base_url": "http://box:8888",
                    "api_key": "tts-key",
                    "timeout": 30,
                    "model": "cfg-tts-model",
                    "voice": "am_adam",
                    "speed": 1.5,
                }
            }
        }
    )
    result = settings.tts_settings()
    assert result.base_url == "http://box:8888"
    assert result.api_key == "tts-key"
    assert result.timeout == 30
    assert result.model == "cfg-tts-model"
    assert result.voice == "am_adam"
    assert result.speed == 1.5


def test_stt_settings_honours_every_config_key(lemonade_config):
    lemonade_config(
        {
            "stt": {
                "lemonade": {
                    "base_url": "http://box:7777",
                    "api_key": "stt-key",
                    "timeout": 15,
                    "model": "cfg-stt-model",
                    "language": "fr",
                }
            }
        }
    )
    result = settings.stt_settings()
    assert result.base_url == "http://box:7777"
    assert result.api_key == "stt-key"
    assert result.timeout == 15
    assert result.model == "cfg-stt-model"
    assert result.language == "fr"


# ---------------------------------------------------------------------------
# Env vars beat config block (connection settings only)
# ---------------------------------------------------------------------------


def test_env_base_url_beats_config_block(lemonade_config, monkeypatch):
    lemonade_config({"image_gen": {"lemonade": {"base_url": "http://from-config:1"}}})
    monkeypatch.setenv("LEMONADE_BASE_URL", "http://from-env:2")
    assert settings.image_settings().base_url == "http://from-env:2"


def test_env_api_key_beats_config_block(lemonade_config, monkeypatch):
    lemonade_config({"tts": {"lemonade": {"api_key": "from-config-key"}}})
    monkeypatch.setenv("LEMONADE_API_KEY", "from-env-key")
    assert settings.tts_settings().api_key == "from-env-key"


def test_config_base_url_used_when_env_unset_and_trailing_slash_stripped(lemonade_config):
    lemonade_config({"stt": {"lemonade": {"base_url": "http://box:1234/"}}})
    assert settings.stt_settings().base_url == "http://box:1234"


# ---------------------------------------------------------------------------
# Precedence: config block vs. forwarded call argument
# ---------------------------------------------------------------------------


def test_image_gen_config_block_beats_forwarded_arg(lemonade_config):
    lemonade_config({"image_gen": {"lemonade": {"model": "from-block"}}})
    result = settings.image_settings(model="from-arg")
    assert result.model == "from-block"


def test_tts_config_block_beats_forwarded_arg(lemonade_config):
    lemonade_config(
        {"tts": {"lemonade": {"model": "block-model", "voice": "block-voice", "speed": 2.0}}}
    )
    result = settings.tts_settings(model="arg-model", voice="arg-voice", speed=3.0)
    assert result.model == "block-model"
    assert result.voice == "block-voice"
    assert result.speed == 2.0


def test_stt_forwarded_arg_beats_config_block(lemonade_config):
    """The one exception: STT's dispatcher already merged the block into
    the call args, so an explicit per-call value must win (see settings.py
    module docstring)."""
    lemonade_config({"stt": {"lemonade": {"model": "block-model", "language": "block-lang"}}})
    result = settings.stt_settings(model="arg-model", language="arg-lang")
    assert result.model == "arg-model"
    assert result.language == "arg-lang"


def test_image_settings_forwarded_arg_used_when_no_block_value(lemonade_config):
    lemonade_config({"image_gen": {"lemonade": {}}})
    result = settings.image_settings(model="from-arg")
    assert result.model == "from-arg"


def test_tts_settings_forwarded_arg_used_when_no_block_value(lemonade_config):
    lemonade_config({})
    result = settings.tts_settings(model="from-arg", voice="voice-arg", speed=2.0)
    assert result.model == "from-arg"
    assert result.voice == "voice-arg"
    assert result.speed == 2.0


def test_stt_settings_block_used_when_no_forwarded_arg(lemonade_config):
    lemonade_config({"stt": {"lemonade": {"model": "block-model", "language": "block-lang"}}})
    result = settings.stt_settings()
    assert result.model == "block-model"
    assert result.language == "block-lang"


# ---------------------------------------------------------------------------
# Coercion guards
# ---------------------------------------------------------------------------


def test_voice_false_falls_back_to_default(lemonade_config):
    # Simulates `hermes config set tts.lemonade.voice off` mis-coercing to
    # YAML False.
    lemonade_config({"tts": {"lemonade": {"voice": False}}})
    assert settings.tts_settings().voice == config.DEFAULT_TTS_VOICE


def test_steps_non_numeric_string_falls_back_to_default(lemonade_config):
    lemonade_config({"image_gen": {"lemonade": {"steps": "abc"}}})
    assert settings.image_settings().steps == config.DEFAULT_IMAGE_STEPS


def test_steps_zero_falls_back_to_default(lemonade_config):
    lemonade_config({"image_gen": {"lemonade": {"steps": 0}}})
    assert settings.image_settings().steps == config.DEFAULT_IMAGE_STEPS


def test_steps_numeric_string_is_coerced(lemonade_config):
    lemonade_config({"image_gen": {"lemonade": {"steps": "8"}}})
    assert settings.image_settings().steps == 8


def test_cfg_scale_negative_falls_back_to_default(lemonade_config):
    lemonade_config({"image_gen": {"lemonade": {"cfg_scale": -1}}})
    assert settings.image_settings().cfg_scale == config.DEFAULT_IMAGE_CFG_SCALE


def test_timeout_zero_falls_back_to_default(lemonade_config):
    lemonade_config({"stt": {"lemonade": {"timeout": 0}}})
    assert settings.stt_settings().timeout == config.DEFAULT_AUDIO_TIMEOUT_SECONDS


def test_speed_above_max_is_clamped(lemonade_config):
    lemonade_config({"tts": {"lemonade": {"speed": 99}}})
    assert settings.tts_settings().speed == 4.0


def test_speed_below_min_is_clamped(lemonade_config):
    lemonade_config({"tts": {"lemonade": {"speed": 0.01}}})
    assert settings.tts_settings().speed == 0.25


# ---------------------------------------------------------------------------
# hermes_cli unavailable -> defaults, never raises
# ---------------------------------------------------------------------------


def test_defaults_when_hermes_cli_import_fails(lemonade_config, monkeypatch):
    lemonade_config({"image_gen": {"lemonade": {"model": "should-not-be-seen"}}})

    import builtins

    real_import = builtins.__import__

    def _fake_import(name, *args, **kwargs):
        if name == "hermes_cli.config" or name == "hermes_cli":
            raise ImportError("simulated: hermes_cli not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _fake_import)

    result = settings.image_settings()
    assert result.model == config.DEFAULT_IMAGE_MODEL
