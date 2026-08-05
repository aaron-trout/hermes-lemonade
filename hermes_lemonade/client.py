"""HTTP client for a Lemonade server's OpenAI-compatible image/audio endpoints.

Lemonade API reference (verified against a live v11.0.0 instance):
  POST {base}/api/v1/images/generations  JSON   -> {"data": [{"b64_json": "..."}]}
  POST {base}/api/v1/images/edits        multipart -> same response shape
  POST {base}/api/v1/audio/speech        JSON   -> raw audio bytes
  POST {base}/api/v1/audio/transcriptions multipart -> {"text": "..."}
No auth required by default; optional bearer token resolved by callers via
config.resolve_api_key() (see config.py) and passed in as ``api_key``.

This client is a "dumb transport": it knows nothing about default models,
step counts, voices, or timeouts. Every wire parameter is a required keyword
argument supplied by the caller (see ``hermes_lemonade.settings`` for where
those effective values come from) so a caller can never silently fall back
to a stale package constant.
"""

from __future__ import annotations

from typing import Optional

import requests

from . import config


class LemonadeError(Exception):
    """Raised when a Lemonade API call fails (HTTP error, timeout, or malformed response)."""


def _error_detail(exc: requests.RequestException) -> str:
    """Extract Lemonade's own error message from a failed response, if any.

    Lemonade returns OpenAI-shaped error bodies, e.g.::

        {"error": {"code": "model_not_found",
                   "message": "Model 'X' was not found. Available models include: ..."}}

    ``requests``' own exception text is just the status line, which is close
    to useless now that models/voices are user-configurable -- a typo in
    ``tts.lemonade.model`` should say *which* model was rejected, not "404
    Client Error". Returns "" when there's no parseable body, so callers can
    append unconditionally.
    """
    response = getattr(exc, "response", None)
    if response is None:
        return ""
    try:
        error = response.json().get("error")
    except Exception:  # noqa: BLE001 - a non-JSON body is normal, not exceptional
        return ""
    if isinstance(error, dict):
        message = error.get("message")
    else:
        message = error
    if not isinstance(message, str) or not message.strip():
        return ""
    return f": {message.strip()}"


class LemonadeClient:
    """Thin wrapper over a Lemonade server's image/audio HTTP endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        api_key: Optional[str] = None,
        timeout: float,
        session: Optional[requests.Session] = None,
    ):
        self._base_url = base_url
        self._api_key = api_key
        self._timeout = timeout
        self._session = session or requests.Session()

    def generate_image(
        self,
        prompt: str,
        size: str,
        *,
        model: str,
        steps: int,
        cfg_scale: float,
        seed: Optional[int] = None,
    ) -> str:
        """Text-to-image. Returns base64-encoded PNG data (the raw b64_json string, no data: prefix)."""
        payload = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "n": 1,
            "response_format": "b64_json",
            "steps": steps,
            "cfg_scale": cfg_scale,
        }
        if seed is not None:
            payload["seed"] = seed
        return self._post_image(config.api_url(self._base_url, "images/generations"), json=payload)

    def edit_image(
        self,
        prompt: str,
        size: str,
        image_bytes: bytes,
        filename: str,
        *,
        model: str,
    ) -> str:
        """Image-to-image / edit. Returns base64-encoded PNG data (the raw b64_json string)."""
        files = {"image": (filename, image_bytes)}
        data = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "response_format": "b64_json",
        }
        return self._post_image(config.api_url(self._base_url, "images/edits"), data=data, files=files)

    def _post_image(self, url, *, json=None, data=None, files=None) -> str:
        try:
            resp = self._session.post(
                url,
                json=json,
                data=data,
                files=files,
                headers=config.auth_headers(self._api_key),
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LemonadeError(
                f"Lemonade image request to {url} failed: {exc}{_error_detail(exc)}"
            ) from exc
        try:
            payload = resp.json()
            b64 = payload["data"][0]["b64_json"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LemonadeError(f"Lemonade image response from {url} was malformed: {exc}") from exc
        return b64

    def speech(
        self,
        text: str,
        *,
        model: str,
        voice: str,
        response_format: str,
        speed: float,
    ) -> bytes:
        """Text-to-speech. Returns raw audio bytes in the requested format."""
        payload = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": response_format,
            "speed": speed,
        }
        try:
            resp = self._session.post(
                config.api_url(self._base_url, "audio/speech"),
                json=payload,
                headers=config.auth_headers(self._api_key),
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LemonadeError(f"Lemonade TTS request failed: {exc}{_error_detail(exc)}") from exc
        return resp.content

    def transcribe(
        self,
        file_bytes: bytes,
        filename: str,
        *,
        model: str,
        language: Optional[str] = None,
    ) -> str:
        """Speech-to-text. Returns the transcribed text."""
        files = {"file": (filename, file_bytes)}
        data = {"model": model, "response_format": "json"}
        if language:
            data["language"] = language
        try:
            resp = self._session.post(
                config.api_url(self._base_url, "audio/transcriptions"),
                data=data,
                files=files,
                headers=config.auth_headers(self._api_key),
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LemonadeError(
                f"Lemonade transcription request failed: {exc}{_error_detail(exc)}"
            ) from exc
        try:
            return resp.json()["text"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LemonadeError(f"Lemonade transcription response was malformed: {exc}") from exc
