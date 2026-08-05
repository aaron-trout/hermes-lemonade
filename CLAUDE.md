# CLAUDE.md

Orientation for a Claude Code session picking up this repo cold.

## What this is

`hermes-lemonade` is a Hermes agent plugin. It backs Hermes' built-in `image_generate`,
`text_to_speech`, and `transcribe_audio` tools with a [Lemonade](https://lemonade-server.ai/)
server — a local, OpenAI-compatible inference server for image and audio models. It does **not**
define new custom-named tools; it registers Lemonade as a *provider* behind Hermes' existing tool
surface (see "Core architectural decision" below).

Implementation is functionally complete for image generation + editing, TTS, and STT. Model,
voice, and other per-call settings are configurable via Hermes' `config.yaml` (nested under
`<section>.lemonade`), with hardcoded module defaults as the fallback — see the README's
Configuration section and `hermes_lemonade/settings.py`'s module docstring for the precedence
rules.

## Repo layout

```
hermes_lemonade/
  config.py       env vars, module defaults, URL/auth helpers
  settings.py     resolves effective per-capability settings (env > config.yaml > forwarded arg > default)
  client.py       LemonadeClient — thin requests wrapper over Lemonade's HTTP API
  image_gen.py    LemonadeImageGenProvider (implements ImageGenProvider ABC)
  tts.py          LemonadeTTSProvider (implements TTSProvider ABC)
  stt.py          LemonadeTranscriptionProvider (implements TranscriptionProvider ABC)
  __init__.py     register(ctx) — plugin entry point, wires all three providers
  plugin.yaml     plugin metadata (name/version/description) for Hermes' plugin listing
tests/
  unit/           pytest unit tests, one file per provider + client + register(), HTTP mocked
  integration/    tests against a live Lemonade server (see docs/DEVELOPMENT.md)
  conftest.py     shared fixtures; falls back to HERMES_AGENT_PATH to find the `agent` package
scripts/
  setup-venv.sh   uv-based venv bootstrap
  run-tests.sh    test runner (unit always; integration when a Lemonade server is reachable)
docs/
  ARCHITECTURE.md         design decisions, data flow, deferred scope
  lemonade-api.md         Lemonade HTTP API reference
  hermes-plugin-notes.md  Hermes plugin system mechanics, from this plugin's POV
  DEVELOPMENT.md          setup, testing, troubleshooting
pyproject.toml    package `hermes-lemonade`; entry point group hermes_agent.plugins: lemonade = "hermes_lemonade"
```

## Core architectural decision

This plugin registers three **native Hermes provider ABCs** (`ImageGenProvider`, `TTSProvider`,
`TranscriptionProvider`) rather than defining custom-named tools. Lemonade becomes a selectable
backend for Hermes' *existing* `image_generate` / `text_to_speech` / `transcribe_audio` tools
(activated via `<category>.provider: lemonade` in config), instead of adding new tools the model
has to be taught to call. This gets Hermes' existing media cache/delivery pipeline, config-picker
integration, and image-edit routing (already built into `ImageGenProvider.generate()` via
`image_url` presence) for free. Full rationale: `docs/ARCHITECTURE.md`.

## Where to find things

- Design rationale, data flow, deferred scope: `docs/ARCHITECTURE.md`
- Lemonade HTTP API reference (endpoints, schemas, curl): `docs/lemonade-api.md`
- Hermes plugin system mechanics (`register(ctx)`, ABC contracts, discovery, activation): `docs/hermes-plugin-notes.md`
- Setup and test running: `docs/DEVELOPMENT.md`

## Running tests

This project uses `uv` exclusively for venv/dependency management — never plain `python -m venv`
or bare `pip`.

```bash
./scripts/setup-venv.sh   # uv venv + uv pip install -e ".[dev]"
./scripts/run-tests.sh    # unit tests always; integration tests if a Lemonade server is reachable
```

See `docs/DEVELOPMENT.md` for what each script does and how integration tests are gated.

## If you're adding a 4th Lemonade capability

Mirror the existing provider pattern:

1. Add the default constant(s) (+ any new config helpers) to `hermes_lemonade/config.py`
2. Add a `<capability>_settings()` resolver to `hermes_lemonade/settings.py` that reads
   `<section>.lemonade.*` from `config.yaml`, following the same precedence rules (see that
   module's docstring)
3. Add the HTTP call as a new `LemonadeClient` method in `hermes_lemonade/client.py`
4. Add a new provider class implementing the matching hermes-agent ABC
5. Wire it into `register(ctx)` in `hermes_lemonade/__init__.py`
6. Add a unit test under `tests/unit/`

Check the target ABC's error-handling contract before writing the provider:
`ImageGenProvider.generate()` and `TranscriptionProvider.transcribe()` must **never raise** —
always return a response dict — but `TTSProvider.synthesize()` must **raise** on failure. This
asymmetry is intentional (it matches hermes-agent's dispatcher for each ABC), not a bug to
"fix" with a consistent wrapper. Details: `docs/hermes-plugin-notes.md`.
