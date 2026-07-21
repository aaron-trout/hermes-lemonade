"""HTTP client for a Lemonade server's OpenAI-compatible image/audio endpoints.

Lemonade API reference (verified against a live v11.0.0 instance):
  POST {base}/api/v1/images/generations  JSON   -> {"data": [{"b64_json": "..."}]}
  POST {base}/api/v1/images/edits        multipart -> same response shape
  POST {base}/api/v1/audio/speech        JSON   -> raw audio bytes
  POST {base}/api/v1/audio/transcriptions multipart -> {"text": "..."}
No auth required by default; optional bearer token via LEMONADE_API_KEY (see config.py).
"""

from __future__ import annotations

from typing import Optional

import requests

from . import config


class LemonadeError(Exception):
    """Raised when a Lemonade API call fails (HTTP error, timeout, or malformed response)."""


class LemonadeClient:
    """Thin wrapper over a Lemonade server's image/audio HTTP endpoints."""

    def __init__(self, session: Optional[requests.Session] = None):
        self._session = session or requests.Session()

    def generate_image(
        self,
        prompt: str,
        size: str,
        *,
        model: str = config.IMAGE_MODEL,
        steps: int = config.IMAGE_STEPS,
        cfg_scale: float = config.IMAGE_CFG_SCALE,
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
        return self._post_image(config.api_url("images/generations"), json=payload)

    def edit_image(
        self,
        prompt: str,
        size: str,
        image_bytes: bytes,
        filename: str,
        *,
        model: str = config.IMAGE_MODEL,
    ) -> str:
        """Image-to-image / edit. Returns base64-encoded PNG data (the raw b64_json string)."""
        files = {"image": (filename, image_bytes)}
        data = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "response_format": "b64_json",
        }
        return self._post_image(config.api_url("images/edits"), data=data, files=files)

    def _post_image(self, url, *, json=None, data=None, files=None) -> str:
        try:
            resp = self._session.post(
                url,
                json=json,
                data=data,
                files=files,
                headers=config.auth_headers(),
                timeout=config.IMAGE_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LemonadeError(f"Lemonade image request to {url} failed: {exc}") from exc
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
        voice: str = config.TTS_DEFAULT_VOICE,
        model: str = config.TTS_MODEL,
        response_format: str = "wav",
        speed: float = 1.0,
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
                config.api_url("audio/speech"),
                json=payload,
                headers=config.auth_headers(),
                timeout=config.AUDIO_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LemonadeError(f"Lemonade TTS request failed: {exc}") from exc
        return resp.content

    def transcribe(
        self,
        file_bytes: bytes,
        filename: str,
        *,
        model: str = config.STT_MODEL,
        language: Optional[str] = None,
    ) -> str:
        """Speech-to-text. Returns the transcribed text."""
        files = {"file": (filename, file_bytes)}
        data = {"model": model, "response_format": "json"}
        if language:
            data["language"] = language
        try:
            resp = self._session.post(
                config.api_url("audio/transcriptions"),
                data=data,
                files=files,
                headers=config.auth_headers(),
                timeout=config.AUDIO_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LemonadeError(f"Lemonade transcription request failed: {exc}") from exc
        try:
            return resp.json()["text"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LemonadeError(f"Lemonade transcription response was malformed: {exc}") from exc
