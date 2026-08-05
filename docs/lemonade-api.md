# Lemonade API reference

Facts below were verified live against a Lemonade v11.0.0 instance. Re-verify against your own
instance's version if behavior seems off; Lemonade is under active development.

## Base URL and port

Default: `http://localhost:13305` (`hermes_lemonade/config.py`, `DEFAULT_BASE_URL`). Overridable
per capability via `<section>.lemonade.base_url` in Hermes `config.yaml`, or globally via the
`LEMONADE_BASE_URL` env var (env wins over config.yaml — see the README's Configuration
section). No trailing slash is required — `config.resolve_base_url()` strips one if present.

## `/api/v1` vs `/v1` prefix

Both `{base}/api/v1/...` and `{base}/v1/...` work identically on the tested instance (Lemonade's
OpenAI compatibility layer mounts the same routes under both prefixes). This plugin hardcodes
`/api/v1` throughout (`config.api_url()`).

## Auth

No auth is required by default (Lemonade is typically a local/LAN server). If the operator has
configured a server-side API key, send it as a bearer token:

```
Authorization: Bearer <LEMONADE_API_KEY>
```

This plugin sends that header whenever an API key resolves to a non-empty value — the
`LEMONADE_API_KEY` env var, or (if that's unset) `<section>.lemonade.api_key` in `config.yaml`
(`config.resolve_api_key()`, `config.auth_headers()` returns `{}` otherwise) — omitting both is
the normal case.

## Cold-load latency

Models auto-load on first inference call if not already resident in Lemonade. The first call to a
given model can take 30-60s+ (image generation is the slowest). This plugin defaults to generous
timeouts to accommodate: `DEFAULT_IMAGE_TIMEOUT_SECONDS = 300`, `DEFAULT_AUDIO_TIMEOUT_SECONDS =
120` (`hermes_lemonade/config.py`) — overridable per capability via `timeout` in `config.yaml`
(see the README's Configuration section).

## Endpoints used by this plugin

### `POST /api/v1/images/generations` — text-to-image

Request (JSON):

```json
{
  "model": "Flux-2-Klein-4B",
  "prompt": "a lemon wearing sunglasses",
  "size": "1024x1024",
  "n": 1,
  "response_format": "b64_json",
  "steps": 4,
  "cfg_scale": 1.0,
  "seed": 42
}
```

`seed` is optional and omitted entirely when not provided. `size` is a `"WIDTHxHEIGHT"` string;
this plugin maps Hermes' aspect-ratio vocabulary to sizes via `config.SIZES`:

| Hermes aspect ratio | Lemonade `size` |
|---|---|
| `landscape` | `1216x832` |
| `square` | `1024x1024` |
| `portrait` | `832x1216` |

Response:

```json
{"data": [{"b64_json": "<base64-encoded PNG>"}]}
```

curl:

```bash
curl -X POST "http://localhost:13305/api/v1/images/generations" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Flux-2-Klein-4B",
    "prompt": "a lemon wearing sunglasses",
    "size": "1024x1024",
    "n": 1,
    "response_format": "b64_json",
    "steps": 4,
    "cfg_scale": 1.0
  }'
```

### `POST /api/v1/images/edits` — image-to-image / edit

Request (multipart/form-data):

| Field | Value |
|---|---|
| `model` | `Flux-2-Klein-4B` |
| `prompt` | edit instruction text |
| `size` | `"WIDTHxHEIGHT"` |
| `response_format` | `b64_json` |
| `image` | the source image file |

Only a single source image is accepted (no batch/list of images). Response shape is identical to
`/images/generations`.

curl:

```bash
curl -X POST "http://localhost:13305/api/v1/images/edits" \
  -F "model=Flux-2-Klein-4B" \
  -F "prompt=add sunglasses" \
  -F "size=1024x1024" \
  -F "response_format=b64_json" \
  -F "image=@source.png"
```

### `POST /api/v1/audio/speech` — text-to-speech

Request (JSON):

```json
{
  "model": "kokoro-v1",
  "input": "Hello from Lemonade",
  "voice": "af_heart",
  "response_format": "wav",
  "speed": 1.0
}
```

Response: **raw audio bytes** (not JSON) in the requested `response_format`.

Formats this plugin has confirmed Lemonade actually accepts: `mp3`, `wav`, `opus`, `pcm`
(`hermes_lemonade/tts.py`, `_LEMONADE_SUPPORTED_FORMATS`). Hermes' TTS ABC also allows `ogg` and
`flac` as valid output formats generally, but Lemonade rejects those — this plugin remaps them to
`wav` before calling Lemonade.

curl:

```bash
curl -X POST "http://localhost:13305/api/v1/audio/speech" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "kokoro-v1",
    "input": "Hello from Lemonade",
    "voice": "af_heart",
    "response_format": "wav",
    "speed": 1.0
  }' \
  --output speech.wav
```

### `POST /api/v1/audio/transcriptions` — speech-to-text

Request (multipart/form-data):

| Field | Value |
|---|---|
| `file` | the audio file |
| `model` | `Whisper-Large-v3-Turbo` |
| `response_format` | `json` |
| `language` | optional, e.g. `en` |

Response:

```json
{"text": "transcribed text here"}
```

curl:

```bash
curl -X POST "http://localhost:13305/api/v1/audio/transcriptions" \
  -F "model=Whisper-Large-v3-Turbo" \
  -F "response_format=json" \
  -F "file=@audio.wav"
```

#### Input format limitation (verified live) — requires ffmpeg

Lemonade's Whisper backend only decodes a narrow set of audio containers. Verified
against a live instance: **WAV and MP3 transcribe fine, but Opus/OGG and AAC/M4A are
rejected** with `whisper-server returned status 400: Invalid request` (surfaced as
HTTP 500). Chat platforms deliver voice messages as Opus/OGG (Telegram, WhatsApp,
Signal) or AAC/M4A, so a raw voice note reaches this plugin in a format the server
cannot read.

To handle this, `hermes_lemonade/audio.py` (`normalize_for_whisper`) transcodes
inbound audio to Whisper-standard **WAV (16 kHz mono PCM)** via `ffmpeg` before
upload; WAV/MP3 are passed through untouched. **`ffmpeg` must be on PATH in the
Hermes environment** for voice-note transcription to work. If it is missing, the
plugin logs a warning and sends the original bytes (WAV/MP3 still work; other
formats surface the server's rejection as a failed-transcription envelope).

## Model name strings (defaults, configurable via config.yaml)

| Capability | Default model string |
|---|---|
| Image | `Flux-2-Klein-4B` |
| TTS | `kokoro-v1` |
| STT | `Whisper-Large-v3-Turbo` |

Each is overridable via `<section>.lemonade.model` in Hermes `config.yaml` — see the README's
Configuration section and `hermes_lemonade/settings.py`.

## kokoro-v1 voices

Lemonade's own docs do not enumerate `kokoro-v1` voices, and this plugin does not ship or
validate a voice list client-side: `voice` is a free-form string forwarded as-is to Lemonade's
`/audio/speech` endpoint, and `list_voices()` (`hermes_lemonade/tts.py`) reports only whichever
single voice is currently configured. Default: `af_heart` (`config.DEFAULT_TTS_VOICE`),
overridable via `tts.lemonade.voice` in `config.yaml`.

For reference, Kokoro-82M's naming convention is `<lang><gender>_<name>`, e.g. `af_heart` (US
female "Heart"), `am_adam` (US male "Adam"), `bf_emma` (UK female "Emma"), `bm_george` (UK male
"George") — any voice string the underlying model recognizes should work, whether or not it
appears here.
