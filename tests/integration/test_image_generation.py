"""Integration test: real text-to-image generation against a live Lemonade
server.

Requires LEMONADE_BASE_URL to point at a reachable Lemonade instance;
silently skipped otherwise (see pytestmark below).

The Flux-2-Klein-4B model may still be downloading/loading on the live
instance at test time. Rather than hard-failing on that transient state, we
detect it (via substring matches on the error message) and skip with an
explanatory message. Any OTHER failure mode (auth error, connection error,
malformed response, etc.) still fails the test normally.
"""

from __future__ import annotations

import os

import pytest

from hermes_lemonade.image_gen import LemonadeImageGenProvider

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("LEMONADE_BASE_URL"),
        reason="LEMONADE_BASE_URL not set",
    ),
]

# Case-insensitive substrings that indicate the model just isn't ready yet
# (still downloading / loading) rather than a genuine failure.
_MODEL_NOT_READY_SIGNALS = (
    "not found",
    "not downloaded",
    "not available",
    "loading",
)


def test_generate_image(tmp_path):
    provider = LemonadeImageGenProvider()

    result = provider.generate("a red circle on a white background")

    if not result["success"]:
        error = str(result.get("error", ""))
        error_lower = error.lower()
        if any(signal in error_lower for signal in _MODEL_NOT_READY_SIGNALS):
            pytest.skip(f"Flux model not ready on Lemonade server: {error}")
        pytest.fail(f"image generation failed: {error}")

    image_path = result["image"]
    assert os.path.exists(image_path), f"generated image path does not exist: {image_path}"
    size = os.path.getsize(image_path)
    assert size > 500, f"generated image suspiciously small ({size} bytes)"
