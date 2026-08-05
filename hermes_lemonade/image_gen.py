"""Lemonade image generation provider.

Implements hermes-agent's ``ImageGenProvider`` ABC on top of
``hermes_lemonade.client.LemonadeClient``, exposing Lemonade's Flux-backed
``/images/generations`` (text-to-image) and ``/images/edits``
(image-to-image) endpoints as a single ``image_generate`` tool backend.

Routing mirrors the ``openai`` reference provider: presence of a non-empty
``image_url`` routes to :meth:`LemonadeClient.edit_image`; otherwise
:meth:`LemonadeClient.generate_image` is used. Lemonade's edit endpoint only
accepts a single source image (see ``LemonadeClient.edit_image``'s
signature — one ``image_bytes`` blob, not a list), so ``capabilities()``
advertises ``max_reference_images: 1`` and, unlike the OpenAI provider, we
never batch multiple source images together.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional, Tuple

from agent.image_gen_provider import (
    DEFAULT_ASPECT_RATIO,
    ImageGenProvider,
    error_response,
    normalize_reference_images,
    resolve_aspect_ratio,
    save_b64_image,
    success_response,
)

from . import config
from .client import LemonadeClient, LemonadeError
from .settings import image_settings

logger = logging.getLogger(__name__)

# Friendly labels for models we ship a default for. Any other configured
# model id is displayed verbatim -- we can't know a prettier name for a
# model the operator picked, and showing a stale label would be a lie.
_MODEL_DISPLAY = {config.DEFAULT_IMAGE_MODEL: "Flux 2 Klein 4B"}


# ---------------------------------------------------------------------------
# Source-image loading (for image-to-image / edit)
# ---------------------------------------------------------------------------


def _load_image_bytes(ref: str) -> Tuple[bytes, str]:
    """Load image bytes from an ``http(s)://`` URL, a ``data:`` URI, or a
    local file path.

    Returns ``(data, filename)``. Raises on any network / IO error so the
    caller can surface a clean ``error_response``. Adapted from the
    ``openai`` image_gen provider's helper of the same name (identical
    contract kept so the two providers stay easy to diff against each
    other).
    """
    ref = ref.strip()
    lower = ref.lower()
    if lower.startswith(("http://", "https://")):
        import requests

        resp = requests.get(ref, timeout=60)
        resp.raise_for_status()
        name = ref.split("?", 1)[0].rsplit("/", 1)[-1] or "image.png"
        return resp.content, name
    if lower.startswith("data:"):
        import base64

        header, _, b64 = ref.partition(",")
        ext = "png"
        if "image/" in header:
            ext = header.split("image/", 1)[1].split(";", 1)[0] or "png"
        return base64.b64decode(b64), f"image.{ext}"
    # Local file path — enforce the shared credential-read guard before reading.
    from agent.file_safety import raise_if_read_blocked

    raise_if_read_blocked(ref)
    with open(ref, "rb") as fh:
        data = fh.read()
    name = os.path.basename(ref) or "image.png"
    return data, name


# ---------------------------------------------------------------------------
# Provider
# ---------------------------------------------------------------------------


class LemonadeImageGenProvider(ImageGenProvider):
    """Lemonade ``images/generations`` / ``images/edits`` backend (Flux)."""

    @property
    def name(self) -> str:
        return "lemonade"

    @property
    def display_name(self) -> str:
        return "Lemonade"

    def is_available(self) -> bool:
        # Lemonade requires no API key — it's a local server reachable at
        # config.resolve_base_url() by default. We don't probe connectivity
        # here; Hermes surfaces connection failures at call time via
        # error_response.
        return True

    def list_models(self) -> List[Dict[str, Any]]:
        settings = image_settings()
        return [
            {
                "id": settings.model,
                "display": _MODEL_DISPLAY.get(settings.model, settings.model),
                "speed": f"~seconds (steps={settings.steps})",
                "strengths": "Fast local generation & editing via Lemonade",
            }
        ]

    def default_model(self) -> Optional[str]:
        return image_settings().model

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": "Lemonade",
            "badge": "local",
            "tag": "Local image generation & editing via a Lemonade server (Flux)",
            "env_vars": [],
        }

    def capabilities(self) -> Dict[str, Any]:
        # Lemonade's /images/edits (see LemonadeClient.edit_image) takes a
        # single image_bytes blob, not a list — cap references at 1.
        return {"modalities": ["text", "image"], "max_reference_images": 1}

    def generate(
        self,
        prompt: str,
        aspect_ratio: str = DEFAULT_ASPECT_RATIO,
        *,
        image_url: Optional[str] = None,
        reference_image_urls: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        prompt = (prompt or "").strip()
        aspect = resolve_aspect_ratio(aspect_ratio)
        size = config.SIZES.get(aspect, config.SIZES["square"])
        settings = image_settings(model=kwargs.get("model"))

        if not prompt:
            return error_response(
                error="Prompt is required and must be a non-empty string",
                error_type="invalid_argument",
                provider="lemonade",
                aspect_ratio=aspect,
            )

        # Determine the single edit source, if any. capabilities() declares
        # max_reference_images=1, so we only ever honor one source image:
        # image_url takes priority; if absent, fall back to the first entry
        # of reference_image_urls (bonus flexibility mirroring the openai
        # provider, kept simple since we never batch beyond one image).
        source: Optional[str] = None
        if isinstance(image_url, str) and image_url.strip():
            source = image_url.strip()
        else:
            refs = normalize_reference_images(reference_image_urls)
            if refs:
                source = refs[0]

        is_edit = source is not None
        modality = "image" if is_edit else "text"

        # A fresh LemonadeClient per call: it's just a thin requests.Session
        # wrapper (see client.py), cheap to construct, and avoids any
        # cross-call state/thread-safety concerns from a module-level
        # singleton.
        client = LemonadeClient(settings.base_url, api_key=settings.api_key, timeout=settings.timeout)

        try:
            if is_edit:
                try:
                    image_bytes, filename = _load_image_bytes(source)
                except Exception as exc:
                    return error_response(
                        error=f"Could not load source image for editing: {exc}",
                        error_type="io_error",
                        provider="lemonade",
                        model=settings.model,
                        prompt=prompt,
                        aspect_ratio=aspect,
                    )
                b64_data = client.edit_image(prompt, size, image_bytes, filename, model=settings.model)
            else:
                b64_data = client.generate_image(
                    prompt, size, model=settings.model, steps=settings.steps, cfg_scale=settings.cfg_scale
                )
        except LemonadeError as exc:
            return error_response(
                error=str(exc),
                error_type="api_error",
                provider="lemonade",
                model=settings.model,
                prompt=prompt,
                aspect_ratio=aspect,
            )
        except Exception as exc:  # noqa: BLE001 - generate() must never raise
            logger.debug("Lemonade image generation failed unexpectedly", exc_info=True)
            return error_response(
                error=str(exc),
                error_type="api_error",
                provider="lemonade",
                model=settings.model,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        try:
            saved_path = save_b64_image(b64_data, prefix="lemonade_flux")
        except Exception as exc:
            return error_response(
                error=f"Could not save image to cache: {exc}",
                error_type="io_error",
                provider="lemonade",
                model=settings.model,
                prompt=prompt,
                aspect_ratio=aspect,
            )

        return success_response(
            image=str(saved_path),
            model=settings.model,
            prompt=prompt,
            aspect_ratio=aspect,
            provider="lemonade",
            modality=modality,
            extra={"size": size},
        )
