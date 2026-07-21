# Development

## Setup

This project uses [`uv`](https://docs.astral.sh/uv/) **exclusively** for Python venv and
dependency management. Never use `python -m venv` or bare `pip` — always `uv venv` /
`uv pip install`.

```bash
./scripts/setup-venv.sh
```

This creates `.venv/` via `uv venv` and installs the package in editable mode with dev extras
(`uv pip install -e ".[dev]"`). Equivalent manual steps:

```bash
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

### The `agent` (hermes-agent) import dependency

`hermes_lemonade`'s providers subclass ABCs defined in hermes-agent (`agent.image_gen_provider`,
`agent.tts_provider`, `agent.transcription_provider`, `agent.file_safety`). hermes-agent itself is
not a declared dependency in `pyproject.toml`. `tests/conftest.py` handles this: if `import agent`
fails, it falls back to adding a hermes-agent checkout to `sys.path`, taken from the
`HERMES_AGENT_PATH` env var if set, or a scratchpad default otherwise. If you see
`ModuleNotFoundError: No module named 'agent'` when running tests, set `HERMES_AGENT_PATH` to
point at a local hermes-agent checkout.

## Running tests

```bash
./scripts/run-tests.sh
```

- **Unit tests** (`tests/unit/`) always run — they mock `LemonadeClient`/HTTP calls and need no
  live Lemonade server.
- **Integration tests** (`tests/integration/`) exercise a real Lemonade server and are skipped
  unless one is reachable. Point at a live instance via `LEMONADE_BASE_URL` (default
  `http://localhost:13305`). Expect the first request in an integration run to be slow (30-60s+)
  while Lemonade cold-loads a model — see `docs/lemonade-api.md`.

To run only unit tests directly with pytest (bypassing the integration-reachability check the
script does):

```bash
source .venv/bin/activate
pytest tests/unit -v
```

## Registering the plugin with a local Hermes instance

1. Install this package into the same venv Hermes runs in:

   ```bash
   uv pip install -e .
   ```

2. Add to `~/.hermes/config.yaml` (or a test-local `config.yaml` under a custom `HERMES_HOME`):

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

3. Verify: `hermes plugins list` should list `lemonade`. If it doesn't, run
   `HERMES_PLUGINS_DEBUG=1 hermes plugins list` for verbose discovery diagnostics and check
   `~/.hermes/logs/agent.log`. Full detail: `docs/hermes-plugin-notes.md`.

## Environment variables

| Var | Default | Purpose |
|---|---|---|
| `LEMONADE_BASE_URL` | `http://localhost:13305` | Lemonade server base URL |
| `LEMONADE_API_KEY` | unset | Optional bearer token, sent only if set |
| `HERMES_AGENT_PATH` | unset | Local hermes-agent checkout path, used by `tests/conftest.py` when `agent.*` isn't otherwise importable |

## Related docs

- `docs/ARCHITECTURE.md` — design decisions, data flow, deferred scope
- `docs/lemonade-api.md` — Lemonade HTTP API reference
- `docs/hermes-plugin-notes.md` — Hermes plugin system mechanics
