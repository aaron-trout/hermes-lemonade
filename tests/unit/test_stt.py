"""Unit tests for hermes_lemonade.stt.LemonadeTranscriptionProvider."""

from unittest.mock import patch

import pytest

from hermes_lemonade.client import LemonadeError
from hermes_lemonade.stt import LemonadeTranscriptionProvider

# Built-in STT provider names that a plugin-registered provider must NOT
# collide with (see agent.transcription_provider.TranscriptionProvider.name).
BUILTIN_STT_PROVIDER_NAMES = {"local", "local_command", "groq", "openai", "mistral", "xai"}


@pytest.fixture
def provider() -> LemonadeTranscriptionProvider:
    return LemonadeTranscriptionProvider()


def test_name_is_lemonade_and_does_not_collide_with_builtins(provider):
    assert provider.name == "lemonade"
    assert provider.name not in BUILTIN_STT_PROVIDER_NAMES


def test_transcribe_happy_path(provider, tmp_path):
    audio_path = tmp_path / "audio.wav"
    audio_path.write_bytes(b"fake-wav-bytes")

    with patch(
        "hermes_lemonade.stt.LemonadeClient.transcribe", return_value="hello world"
    ) as mock_transcribe:
        result = provider.transcribe(str(audio_path))

    assert result == {
        "success": True,
        "transcript": "hello world",
        "provider": "lemonade",
    }
    mock_transcribe.assert_called_once()


def test_transcribe_passes_language_through(provider, tmp_path):
    audio_path = tmp_path / "audio.wav"
    audio_path.write_bytes(b"fake-wav-bytes")

    with patch(
        "hermes_lemonade.stt.LemonadeClient.transcribe", return_value="bonjour"
    ) as mock_transcribe:
        result = provider.transcribe(str(audio_path), language="en")

    assert result["success"] is True
    _, kwargs = mock_transcribe.call_args
    assert kwargs.get("language") == "en"


def test_transcribe_backend_failure_returns_error_envelope(provider, tmp_path):
    audio_path = tmp_path / "audio.wav"
    audio_path.write_bytes(b"fake-wav-bytes")

    with patch(
        "hermes_lemonade.stt.LemonadeClient.transcribe",
        side_effect=LemonadeError("boom"),
    ):
        result = provider.transcribe(str(audio_path))

    assert result["success"] is False
    assert result["transcript"] == ""
    assert "boom" in result["error"]
    assert result["provider"] == "lemonade"


def test_transcribe_missing_file_returns_error_envelope(provider, tmp_path):
    missing_path = tmp_path / "does_not_exist.wav"

    result = provider.transcribe(str(missing_path))

    assert result["success"] is False
    assert result["transcript"] == ""
    assert result["provider"] == "lemonade"
    assert result["error"]


def test_transcribe_normalizes_voice_note_before_upload(provider, tmp_path):
    # A platform voice note (Opus/OGG) must be transcoded to WAV before the
    # bytes reach the Lemonade client, which posts them to the server as-is.
    audio_path = tmp_path / "voice.ogg"
    audio_path.write_bytes(b"opus-bytes")

    with patch(
        "hermes_lemonade.stt.normalize_for_whisper",
        return_value=(b"wav-bytes", "voice.wav"),
    ) as mock_normalize, patch(
        "hermes_lemonade.stt.LemonadeClient.transcribe", return_value="hi"
    ) as mock_transcribe:
        result = provider.transcribe(str(audio_path))

    assert result["success"] is True
    mock_normalize.assert_called_once_with(b"opus-bytes", "voice.ogg")
    args, _ = mock_transcribe.call_args
    assert args[0] == b"wav-bytes"
    assert args[1] == "voice.wav"
