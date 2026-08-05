"""Unit tests for hermes_lemonade.client.LemonadeClient.

The other tests/unit/test_*.py files all mock LemonadeClient at the method
level, so the actual HTTP request-building in this module (JSON payload
keys, URL construction via config.api_url(), multipart field names,
response parsing, LemonadeError wrapping) has no direct coverage elsewhere.
This file exercises LemonadeClient itself against a mocked
requests.Session, with no real network calls.

LemonadeClient is a "dumb transport" -- it has no knowledge of default
models/steps/voices, so every test here passes distinctive sentinel wire
values explicitly and asserts the client sent exactly what it was given,
rather than asserting against hermes_lemonade.config.DEFAULT_* constants.
"""

from __future__ import annotations

from unittest.mock import Mock

import pytest
import requests

from hermes_lemonade.client import LemonadeClient, LemonadeError

BASE_URL = "http://lemonade.test:1234"
TIMEOUT = 42.0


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
    return LemonadeClient(BASE_URL, timeout=TIMEOUT, session=mock_session)


# ---------------------------------------------------------------------------
# construction / connection settings
# ---------------------------------------------------------------------------


def test_no_authorization_header_when_api_key_is_none(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image("a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5)

    headers = mock_session.post.call_args.kwargs["headers"]
    assert "Authorization" not in headers


def test_authorization_header_sent_when_api_key_given(mock_session):
    client = LemonadeClient(BASE_URL, api_key="secret-key", timeout=TIMEOUT, session=mock_session)
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image("a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5)

    headers = mock_session.post.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer secret-key"


def test_timeout_is_forwarded_to_request(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image("a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5)

    assert mock_session.post.call_args.kwargs["timeout"] == TIMEOUT


# ---------------------------------------------------------------------------
# generate_image
# ---------------------------------------------------------------------------


def test_generate_image_posts_expected_url_and_payload(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    result = client.generate_image(
        "a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5
    )

    assert result == "abc123"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url == f"{BASE_URL}/api/v1/images/generations"

    payload = call.kwargs["json"]
    assert payload["model"] == "test-model"
    assert payload["prompt"] == "a lemon"
    assert payload["size"] == "1024x1024"
    assert payload["n"] == 1
    assert payload["response_format"] == "b64_json"
    assert payload["steps"] == 7
    assert payload["cfg_scale"] == 2.5


def test_generate_image_omits_seed_by_default(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image("a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5)

    payload = mock_session.post.call_args.kwargs["json"]
    assert "seed" not in payload


def test_generate_image_includes_seed_when_given(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "abc123"}]})

    client.generate_image(
        "a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5, seed=42
    )

    payload = mock_session.post.call_args.kwargs["json"]
    assert payload["seed"] == 42


def test_generate_image_request_exception_raises_lemonade_error(client, mock_session):
    mock_session.post.side_effect = requests.exceptions.RequestException("connection refused")

    with pytest.raises(LemonadeError):
        client.generate_image("a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5)


def test_http_error_surfaces_lemonade_server_message(client, mock_session):
    # Lemonade returns an OpenAI-shaped error body naming the offending
    # model. requests' own exception text is only the status line, which is
    # useless for diagnosing a typo in <section>.lemonade.model -- the
    # server's message must reach the user.
    error_body = {
        "error": {
            "code": "model_not_found",
            "message": "Model 'Nope-9000' was not found. Available models include: ...",
        }
    }
    response = Mock()
    response.json = Mock(return_value=error_body)
    mock_session.post.side_effect = requests.exceptions.HTTPError(
        "404 Client Error: Not Found", response=response
    )

    with pytest.raises(LemonadeError) as excinfo:
        client.speech("hi", model="Nope-9000", voice="af_heart", response_format="wav", speed=1.0)

    assert "Nope-9000" in str(excinfo.value)
    assert "404 Client Error" in str(excinfo.value)


def test_http_error_with_unparseable_body_still_raises_cleanly(client, mock_session):
    # A non-JSON body (HTML error page, empty response) must not mask the
    # original failure with a parsing error of our own.
    response = Mock()
    response.json = Mock(side_effect=ValueError("not json"))
    mock_session.post.side_effect = requests.exceptions.HTTPError(
        "502 Server Error", response=response
    )

    with pytest.raises(LemonadeError) as excinfo:
        client.speech("hi", model="m", voice="v", response_format="wav", speed=1.0)

    assert "502 Server Error" in str(excinfo.value)


def test_generate_image_malformed_response_raises_lemonade_error(client, mock_session):
    # Missing "data" key entirely -- should be wrapped as LemonadeError, not
    # a raw KeyError.
    mock_session.post.return_value = _fake_response({"unexpected": "shape"})

    with pytest.raises(LemonadeError):
        client.generate_image("a lemon", "1024x1024", model="test-model", steps=7, cfg_scale=2.5)


# ---------------------------------------------------------------------------
# edit_image
# ---------------------------------------------------------------------------


def test_edit_image_posts_expected_url_files_and_data(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": [{"b64_json": "def456"}]})

    result = client.edit_image(
        "make it yellow", "1024x1024", b"raw-bytes", "source.png", model="test-model"
    )

    assert result == "def456"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url == f"{BASE_URL}/api/v1/images/edits"

    assert call.kwargs["files"] == {"image": ("source.png", b"raw-bytes")}

    data = call.kwargs["data"]
    assert data["model"] == "test-model"
    assert data["prompt"] == "make it yellow"
    assert data["size"] == "1024x1024"
    assert data["response_format"] == "b64_json"


def test_edit_image_malformed_response_raises_lemonade_error(client, mock_session):
    mock_session.post.return_value = _fake_response({"data": []})

    with pytest.raises(LemonadeError):
        client.edit_image(
            "make it yellow", "1024x1024", b"raw-bytes", "source.png", model="test-model"
        )


# ---------------------------------------------------------------------------
# speech
# ---------------------------------------------------------------------------


def test_speech_posts_expected_url_and_payload_and_returns_raw_bytes(client, mock_session):
    mock_session.post.return_value = _fake_response(content=b"raw-audio-bytes")

    result = client.speech(
        "hello world",
        model="test-tts-model",
        voice="test-voice",
        response_format="wav",
        speed=1.25,
    )

    assert result == b"raw-audio-bytes"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url == f"{BASE_URL}/api/v1/audio/speech"

    payload = call.kwargs["json"]
    assert payload["model"] == "test-tts-model"
    assert payload["input"] == "hello world"
    assert payload["voice"] == "test-voice"
    assert payload["response_format"] == "wav"
    assert payload["speed"] == 1.25


def test_speech_request_exception_raises_lemonade_error(client, mock_session):
    mock_session.post.side_effect = requests.exceptions.RequestException("timeout")

    with pytest.raises(LemonadeError):
        client.speech(
            "hello world", model="test-tts-model", voice="test-voice", response_format="wav", speed=1.0
        )


# ---------------------------------------------------------------------------
# transcribe
# ---------------------------------------------------------------------------


def test_transcribe_posts_expected_url_files_and_data_without_language(client, mock_session):
    mock_session.post.return_value = _fake_response({"text": "hello"})

    result = client.transcribe(b"audio-bytes", "clip.wav", model="test-stt-model")

    assert result == "hello"
    mock_session.post.assert_called_once()
    call = mock_session.post.call_args
    url = call.args[0] if call.args else call.kwargs["url"]
    assert url == f"{BASE_URL}/api/v1/audio/transcriptions"

    assert call.kwargs["files"] == {"file": ("clip.wav", b"audio-bytes")}

    data = call.kwargs["data"]
    assert data["model"] == "test-stt-model"
    assert data["response_format"] == "json"
    assert "language" not in data


def test_transcribe_includes_language_when_given(client, mock_session):
    mock_session.post.return_value = _fake_response({"text": "bonjour"})

    result = client.transcribe(
        b"audio-bytes", "clip.wav", model="test-stt-model", language="fr"
    )

    assert result == "bonjour"
    data = mock_session.post.call_args.kwargs["data"]
    assert data["language"] == "fr"


def test_transcribe_request_exception_raises_lemonade_error(client, mock_session):
    mock_session.post.side_effect = requests.exceptions.RequestException("connection refused")

    with pytest.raises(LemonadeError):
        client.transcribe(b"audio-bytes", "clip.wav", model="test-stt-model")


def test_transcribe_malformed_response_raises_lemonade_error(client, mock_session):
    # Missing "text" key -- should be wrapped as LemonadeError, not a raw
    # KeyError.
    mock_session.post.return_value = _fake_response({"unexpected": "shape"})

    with pytest.raises(LemonadeError):
        client.transcribe(b"audio-bytes", "clip.wav", model="test-stt-model")
