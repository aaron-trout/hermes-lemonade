"""Unit tests for hermes_lemonade.image_gen.LemonadeImageGenProvider.

hermes_lemonade.image_gen subclasses hermes-agent's ImageGenProvider ABC, so
these tests need `agent` (and `hermes_constants`, used lazily by
save_b64_image's cache-dir helper) importable. tests/conftest.py bootstraps
sys.path with a fallback scratchpad clone if hermes-agent isn't otherwise
installed — see that file for why (a developer may run this plugin's suite
before the full hermes-agent venv is wired up).

Everything here is mocked: no real network calls, no real Lemonade server.
"""

import base64

import pytest

from hermes_lemonade import config
from hermes_lemonade.client import LemonadeError
from hermes_lemonade.image_gen import LemonadeImageGenProvider

# Any bytes work as the "PNG" payload — save_b64_image just base64-decodes
# and writes bytes to disk; it doesn't validate PNG structure.
FAKE_PNG_B64 = base64.b64encode(b"not-a-real-png-but-bytes-are-bytes").decode("ascii")


@pytest.fixture
def provider():
    return LemonadeImageGenProvider()


def test_name_is_lemonade(provider):
    assert provider.name == "lemonade"


def test_blank_prompt_is_rejected_without_calling_client(provider, mocker):
    mock_generate = mocker.patch("hermes_lemonade.image_gen.LemonadeClient.generate_image")
    mock_edit = mocker.patch("hermes_lemonade.image_gen.LemonadeClient.edit_image")

    result = provider.generate("   ")

    assert result["success"] is False
    assert result["error_type"] == "invalid_argument"
    mock_generate.assert_not_called()
    mock_edit.assert_not_called()


def test_text_to_image_happy_path(provider, mocker):
    mock_generate = mocker.patch(
        "hermes_lemonade.image_gen.LemonadeClient.generate_image",
        return_value=FAKE_PNG_B64,
    )

    result = provider.generate("a lemon wearing sunglasses")

    assert result["success"] is True
    assert result["modality"] == "text"
    mock_generate.assert_called_once()

    saved_path = result["image"]
    assert saved_path is not None
    from pathlib import Path

    assert Path(saved_path).exists()
    assert Path(saved_path).read_bytes() == base64.b64decode(FAKE_PNG_B64)


def test_image_edit_path_calls_edit_not_generate(provider, mocker):
    # _load_image_bytes() downloads http(s):// refs via requests.get.
    mock_response = mocker.Mock()
    mock_response.content = b"source-image-bytes"
    mock_response.raise_for_status = mocker.Mock()
    mocker.patch("requests.get", return_value=mock_response)

    mock_edit = mocker.patch(
        "hermes_lemonade.image_gen.LemonadeClient.edit_image",
        return_value=FAKE_PNG_B64,
    )
    mock_generate = mocker.patch("hermes_lemonade.image_gen.LemonadeClient.generate_image")

    result = provider.generate(
        "make it more lemonade-colored", image_url="https://example.com/src.png"
    )

    assert result["success"] is True
    assert result["modality"] == "image"
    mock_edit.assert_called_once()
    mock_generate.assert_not_called()

    # Sanity-check the bytes/filename that were loaded from the "URL" got
    # passed through to edit_image.
    call_args = mock_edit.call_args
    assert call_args.args[2] == b"source-image-bytes"
    assert call_args.args[3] == "src.png"


def test_backend_failure_surfaces_as_error_response(provider, mocker):
    mocker.patch(
        "hermes_lemonade.image_gen.LemonadeClient.generate_image",
        side_effect=LemonadeError("boom"),
    )

    result = provider.generate("a lemon")

    assert result["success"] is False
    assert result["error_type"] == "api_error"
    assert "boom" in result["error"]


def test_aspect_ratio_maps_to_configured_size(provider, mocker):
    mock_generate = mocker.patch(
        "hermes_lemonade.image_gen.LemonadeClient.generate_image",
        return_value=FAKE_PNG_B64,
    )

    result = provider.generate("a lemon portrait", aspect_ratio="portrait")

    assert result["success"] is True
    expected_size = config.SIZES["portrait"]
    call = mock_generate.call_args
    assert call.args == ("a lemon portrait", expected_size)
    assert call.kwargs["model"] == config.DEFAULT_IMAGE_MODEL
    assert call.kwargs["steps"] == config.DEFAULT_IMAGE_STEPS
    assert call.kwargs["cfg_scale"] == config.DEFAULT_IMAGE_CFG_SCALE
    assert result["size"] == expected_size


def test_config_block_reaches_client_call(provider, mocker, lemonade_config):
    lemonade_config(
        {
            "image_gen": {
                "lemonade": {
                    "model": "configured-model",
                    "steps": 11,
                    "cfg_scale": 3.5,
                }
            }
        }
    )
    mock_generate = mocker.patch(
        "hermes_lemonade.image_gen.LemonadeClient.generate_image",
        return_value=FAKE_PNG_B64,
    )

    result = provider.generate("a lemon")

    assert result["success"] is True
    assert result["model"] == "configured-model"
    call = mock_generate.call_args
    assert call.kwargs["model"] == "configured-model"
    assert call.kwargs["steps"] == 11
    assert call.kwargs["cfg_scale"] == 3.5
