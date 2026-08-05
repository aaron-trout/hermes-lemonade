"""Unit tests for hermes_lemonade.tts.LemonadeTTSProvider."""

from __future__ import annotations

import logging
from unittest.mock import patch

import pytest

from hermes_lemonade import config
from hermes_lemonade.client import LemonadeError
from hermes_lemonade.tts import LemonadeTTSProvider

# Built-in TTS provider names that a plugin-registered provider must NOT
# collide with (see agent/tts_provider.py docstring) -- registration
# rejects a name match against this set.
BUILTIN_TTS_PROVIDER_NAMES = {
    "edge",
    "openai",
    "elevenlabs",
    "minimax",
    "gemini",
    "mistral",
    "xai",
    "piper",
    "kittentts",
    "neutts",
}


@pytest.fixture
def provider() -> LemonadeTTSProvider:
    return LemonadeTTSProvider()


def test_name_is_lemonade_and_does_not_collide_with_builtins(provider):
    assert provider.name == "lemonade"
    assert provider.name not in BUILTIN_TTS_PROVIDER_NAMES


def test_happy_path_writes_bytes_and_uses_default_voice(provider, tmp_path):
    out_path = str(tmp_path / "out.wav")

    with patch(
        "hermes_lemonade.tts.LemonadeClient.speech", return_value=b"fake-wav-bytes"
    ) as mock_speech:
        result_path = provider.synthesize("hello", out_path, format="wav")

    assert result_path == out_path
    with open(result_path, "rb") as f:
        assert f.read() == b"fake-wav-bytes"

    mock_speech.assert_called_once()
    _, kwargs = mock_speech.call_args
    assert kwargs["voice"] == config.DEFAULT_TTS_VOICE
    assert kwargs["model"] == config.DEFAULT_TTS_MODEL
    assert kwargs["response_format"] == "wav"


def test_explicit_voice_and_speed_are_passed_through(provider, tmp_path):
    out_path = str(tmp_path / "out.mp3")

    with patch(
        "hermes_lemonade.tts.LemonadeClient.speech", return_value=b"audio"
    ) as mock_speech:
        provider.synthesize(
            "hello", out_path, voice="am_adam", speed=1.5, format="mp3"
        )

    mock_speech.assert_called_once()
    _, kwargs = mock_speech.call_args
    assert kwargs["voice"] == "am_adam"
    assert kwargs["speed"] == 1.5


def test_unsupported_format_falls_back_to_wav(provider, tmp_path, caplog):
    out_path = str(tmp_path / "out.ogg")

    with patch(
        "hermes_lemonade.tts.LemonadeClient.speech", return_value=b"audio"
    ) as mock_speech:
        with caplog.at_level(logging.WARNING):
            result_path = provider.synthesize("hello", out_path, format="ogg")

    assert result_path.endswith(".wav")
    _, kwargs = mock_speech.call_args
    assert kwargs["response_format"] == "wav"
    assert any("fallback" in r.message.lower() or "wav" in r.message.lower() for r in caplog.records)


def test_synthesize_propagates_lemonade_error(provider, tmp_path):
    out_path = str(tmp_path / "out.wav")

    with patch(
        "hermes_lemonade.tts.LemonadeClient.speech", side_effect=LemonadeError("boom")
    ):
        with pytest.raises(LemonadeError):
            provider.synthesize("hello", out_path, format="wav")


def test_config_block_reaches_wire(provider, tmp_path, lemonade_config):
    lemonade_config(
        {
            "tts": {
                "lemonade": {
                    "voice": "configured-voice",
                    "model": "configured-model",
                    "speed": 2.0,
                }
            }
        }
    )
    out_path = str(tmp_path / "out.wav")

    with patch(
        "hermes_lemonade.tts.LemonadeClient.speech", return_value=b"audio"
    ) as mock_speech:
        provider.synthesize("hello", out_path, format="wav")

    _, kwargs = mock_speech.call_args
    assert kwargs["voice"] == "configured-voice"
    assert kwargs["model"] == "configured-model"
    assert kwargs["speed"] == 2.0


def test_config_block_beats_forwarded_voice_argument(provider, tmp_path, lemonade_config):
    lemonade_config({"tts": {"lemonade": {"voice": "configured-voice"}}})
    out_path = str(tmp_path / "out.wav")

    with patch(
        "hermes_lemonade.tts.LemonadeClient.speech", return_value=b"audio"
    ) as mock_speech:
        provider.synthesize("hello", out_path, voice="forwarded-voice", format="wav")

    _, kwargs = mock_speech.call_args
    assert kwargs["voice"] == "configured-voice"
