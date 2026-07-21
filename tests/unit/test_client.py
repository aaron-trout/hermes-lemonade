"""Unit tests for hermes_lemonade.client.LemonadeClient.

The other tests/unit/test_*.py files all mock LemonadeClient at the method
level, so the actual HTTP request-building in this module (JSON payload
keys, URL construction via config.api_url(), multipart field names,
response parsing, LemonadeError wrapping) has no direct coverage elsewhere.
This file exercises LemonadeClient itself against a mocked
requests.Session, with no real network calls.
"""

from __future__ import annotations

from unittest.mock import Mock

import pytest
import requests

from hermes_lemonade import config
from hermes_lemonade.client import LemonadeClient, LemonadeError


def _fake_response(json_data=None, content=b""):
    resp = Mock()
    resp.status_code = 200
    resp.json = Mock(return_value=json_data)
    resp.content = content
    resp.raise_for_status = Mock()
    return resp


@pytest.fixture
def mock_session():
    return Mock(spec=requests.Session)


@pytest.fixture
def client(mock_session):
    return LemonadeClient(session=mock_session)


# ---------------------------------------------------------------------------
# generate_image
# ---------------------------------------------------------------------------


def test_generate_image_posts_expected_url_and_payload(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    result = client.generate_image("a lemon", "1024x1024")

    assert result == "abc123"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url.endswith("/api/v1/images/generations")

    payload = call.kwargs["json"]
    assert payload["model"] == config.IMAGE_MODEL
    assert payload["prompt"] == "a lemon"
    assert payload["size"] == "1024x1024"
    assert payload["n"] == 1
    assert payload["response_format"] == "b64_json"
    assert payload["steps"] == config.IMAGE_STEPS
    assert payload["cfg_scale"] == config.IMAGE_CFG_SCALE


def test_generate_image_omits_seed_by_default(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image("a lemon", "1024x1024")

    payload = mock_session.post.call_args.kwargs["json"]
    assert "seed" not in payload


def test_generate_image_includes_seed_when_given(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image("a lemon", "1024x1024", seed=42)

    payload = mock_session.post.call_args.kwargs["json"]
    assert payload["seed"] == 42


def test_generate_image_request_exception_raises_lemonade_error(client, mock_session):
    mock_session.post.side_effect = requests.exceptions.RequestException("connection refused")

    with pytest.raises(LemonadeError):
        client.generate_image("a lemon", "1024x1024")


def test_generate_image_malformed_response_raises_lemonade_error(client, mock_session):
    # Missing "data" key entirely -- should be wrapped as LemonadeError, not
    # a raw KeyError.
    mock_session.post.return_value = _fake_response({"unexpected": "shape"})

    with pytest.raises(LemonadeError):
        client.generate_image("a lemon", "1024x1024")


# ---------------------------------------------------------------------------
# edit_image
# ---------------------------------------------------------------------------


def test_edit_image_posts_expected_url_files_and_data(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "def456"}]})

    result = client.edit_image("make it yellow", "1024x1024", b"raw-bytes", "source.png")

    assert result == "def456"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url.endswith("/api/v1/images/edits")

    assert call.kwargs["files"] == {"image": ("source.png", b"raw-bytes")}

    data = call.kwargs["data"]
    assert data["model"] == config.IMAGE_MODEL
    assert data["prompt"] == "make it yellow"
    assert data["size"] == "1024x1024"
    assert data["response_format"] == "b64_json"


def test_edit_image_malformed_response_raises_lemonade_error(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": []})

    with pytest.raises(LemonadeError):
        client.edit_image("make it yellow", "1024x1024", b"raw-bytes", "source.png")


# ---------------------------------------------------------------------------
# speech
# ---------------------------------------------------------------------------


def test_speech_posts_expected_url_and_payload_and_returns_raw_bytes(client, mock_session):
    mock_session.post.return_value = _fake_response(content=b"raw-audio-bytes")

    result = client.speech("hello world")

    assert result == b"raw-audio-bytes"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url.endswith("/api/v1/audio/speech")

    payload = call.kwargs["json"]
    assert payload["model"] == config.TTS_MODEL
    assert payload["input"] == "hello world"
    assert payload["voice"] == config.TTS_DEFAULT_VOICE
    assert payload["response_format"] == "wav"
    assert payload["speed"] == 1.0


def test_speech_request_exception_raises_lemonade_error(client, mock_session):
    mock_session.post.side_effect = requests.exceptions.RequestException("timeout")

    with pytest.raises(LemonadeError):
        client.speech("hello world")


# ---------------------------------------------------------------------------
# transcribe
# ---------------------------------------------------------------------------


def test_transcribe_posts_expected_url_files_and_data_without_language(client, mock_session):
    mock_session.post.return_value = _fake_response({"text": "hello"})

    result = client.transcribe(b"audio-bytes", "clip.wav")

    assert result == "hello"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url.endswith("/api/v1/audio/transcriptions")

    assert call.kwargs["files"] == {"file": ("clip.wav", b"audio-bytes")}

    data = call.kwargs["data"]
    assert data["model"] == config.STT_MODEL
    assert data["response_format"] == "json"
    assert "language" not in data


def test_transcribe_includes_language_when_given(client, mock_session):
    mock_session.post.return_value = _fake_response({"text": "bonjour"})

    result = client.transcribe(b"audio-bytes", "clip.wav", language="fr")

    assert result == "bonjour"
    data = mock_session.post.call_args.kwargs["data"]
    assert data["language"] == "fr"


def test_transcribe_request_exception_raises_lemonade_error(client, mock_session):
    mock_session.post.side_effect = requests.exceptions.RequestException("connection refused")

    with pytest.raises(LemonadeError):
        client.transcribe(b"audio-bytes", "clip.wav")


def test_transcribe_malformed_response_raises_lemonade_error(client, mock_session):
    # Missing "text" key -- should be wrapped as LemonadeError, not a raw
    # KeyError.
    mock_session.post.return_value = _fake_response({"unexpected": "shape"})

    with pytest.raises(LemonadeError):
        client.transcribe(b"audio-bytes", "clip.wav")
