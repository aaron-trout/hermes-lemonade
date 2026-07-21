# hermes-lemonade

A [Hermes agent](https://github.com/nousresearch/hermes-agent) plugin that backs Hermes' built-in
image generation, text-to-speech, and speech-to-text tools with a [Lemonade](https://lemonade-server.ai/)
server — a local, OpenAI-compatible inference server. Install it, point it at a running Lemonade
instance, and flip three lines of Hermes config; Hermes' existing `image_generate`, `text_to_speech`,
and `transcribe_audio` tools then run against local models instead of a cloud provider. No new
tool names, no prompt changes — see `docs/ARCHITECTURE.md` for why.

## Quickstart

This project uses [`uv`](https://docs.astral.sh/uv/) exclusively for Python venv and dependency
management — never plain `python -m venv` or bare `pip`.

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

Register the plugin with Hermes in `~/.hermes/config.yaml` (or a test-local `config.yaml` under a
custom `HERMES_HOME`):

```yaml
plugins:
  enabled: [lemonade]
image_gen:
  provider: lemonade
tts:
  provider: lemonade
stt:
  provider: lemonade
```

Verify discovery with `hermes plugins list` (should list `lemonade`).

Full setup, test-running, and troubleshooting steps: [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## What's supported

| Capability | Hermes tool | Lemonade endpoint | Hardcoded model |
|---|---|---|---|
| Image generation (text-to-image) | `image_generate` | `POST /api/v1/images/generations` | `Flux-2-Klein-4B` |
| Image editing (image-to-image) | `image_generate` (with `image_url`) | `POST /api/v1/images/edits` | `Flux-2-Klein-4B` |
| Text-to-speech | `text_to_speech` | `POST /api/v1/audio/speech` | `kokoro-v1` (default voice `af_heart`) |
| Speech-to-text | `transcribe_audio` | `POST /api/v1/audio/transcriptions` | `Whisper-Large-v3-Turbo` |

Model selection is not configurable this iteration — these are hardcoded. See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for what's deferred.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `LEMONADE_BASE_URL` | `http://localhost:13305` | Base URL of the Lemonade server |
| `LEMONADE_API_KEY` | unset (no auth sent) | Optional bearer token, only sent if set |

## Docs

- [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) — full setup, running unit + integration tests, troubleshooting
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — design decisions, data flow, deferred scope
- [`docs/lemonade-api.md`](docs/lemonade-api.md) — Lemonade API reference (endpoints, schemas, curl examples)
- [`docs/hermes-plugin-notes.md`](docs/hermes-plugin-notes.md) — how Hermes' plugin system works, from this plugin's perspective
- [`CLAUDE.md`](CLAUDE.md) — orientation for an AI coding session picking up this repo
