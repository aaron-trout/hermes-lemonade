# Hermes plugin system notes

Practical notes for maintaining *this* plugin — not a copy of hermes-agent's own plugin docs.
Covers only what you need to know to keep `hermes_lemonade` working correctly against Hermes'
plugin system.

## The `register(ctx)` contract

Every Hermes plugin is a Python module exposing a top-level `register(ctx)` function. Hermes'
`PluginManager` calls it exactly once at startup, after importing the plugin's package. `ctx` is a
`PluginContext` (defined in hermes-agent's `hermes_cli/plugins.py`) that exposes registration
hooks; this plugin uses three of them:

```python
# hermes_lemonade/__init__.py
def register(ctx) -> None:
    ctx.register_image_gen_provider(LemonadeImageGenProvider())
    ctx.register_tts_provider(LemonadeTTSProvider())
    ctx.register_transcription_provider(LemonadeTranscriptionProvider())
```

`PluginContext` offers other hooks (for custom tools, etc.) that this plugin does not use, since
it deliberately backs Hermes' *existing* tools rather than adding new ones (see
`docs/ARCHITECTURE.md`).

## The three provider ABCs

Provider ABCs live in hermes-agent: `agent/image_gen_provider.py`, `agent/tts_provider.py`,
`agent/transcription_provider.py`.

### `ImageGenProvider` (`agent.image_gen_provider`)

- `name` (property) → unique provider id, e.g. `"lemonade"`
- `display_name` (property)
- `is_available() -> bool`
- `list_models() -> List[Dict]`
- `default_model() -> Optional[str]`
- `get_setup_schema() -> Dict` — UI hint metadata (`name`, `badge`, `tag`, `env_vars`)
- `capabilities() -> Dict` — e.g. `{"modalities": [...], "max_reference_images": N}`
- `generate(prompt, aspect_ratio=DEFAULT_ASPECT_RATIO, *, image_url=None, reference_image_urls=None, **kwargs) -> Dict[str, Any]`
  — **must never raise**; always return `success_response(...)` or `error_response(...)`
  (helpers imported from `agent.image_gen_provider`). Presence of `image_url` (or the first entry
  of `reference_image_urls`) signals an edit/image-to-image call rather than pure text-to-image —
  this is the convention `LemonadeImageGenProvider.generate()` follows, mirrored from the `openai`
  reference provider.

### `TTSProvider` (`agent.tts_provider`)

- `name` (property)
- `is_available() -> bool`
- `voice_compatible` (property) — whether synthesized audio suits voice-bubble delivery
- `list_voices() -> List[Dict]`
- `list_models() -> List[Dict]`
- `default_model() -> Optional[str]`
- `default_voice() -> Optional[str]`
- `get_setup_schema() -> Dict`
- `synthesize(text, output_path, *, voice=None, model=None, speed=None, format="mp3", **extra) -> str`
  — writes audio to (at or near) `output_path` and returns the path actually written. **Must
  raise on failure** (e.g. `LemonadeError`) — Hermes' TTS dispatcher catches and converts the
  exception itself; it does not inspect a return-value envelope for this ABC.

### `TranscriptionProvider` (`agent.transcription_provider`)

- `name` (property)
- `is_available() -> bool`
- `list_models() -> List[Dict]`
- `default_model() -> Optional[str]`
- `get_setup_schema() -> Dict`
- `transcribe(file_path, *, model=None, language=None, **extra) -> Dict[str, Any]` — **must never
  raise**; always return `{"success": bool, "transcript": str, "provider": str, "error"?: str}`.

## The raise-vs-return-dict asymmetry

| ABC method | On failure |
|---|---|
| `ImageGenProvider.generate()` | Return `error_response(...)`, never raise |
| `TTSProvider.synthesize()` | Raise |
| `TranscriptionProvider.transcribe()` | Return `{"success": False, ...}`, never raise |

This is a hermes-agent design choice baked into each ABC's calling dispatcher, not an
inconsistency in this plugin. It trips people up when adding a fourth provider type — check the
target ABC's own contract before assuming "the other two do X, so this one should too."

## Discovery (pip entry-point plugins)

Hermes scans `importlib.metadata.entry_points()` for the `hermes_agent.plugins` group at startup.
This plugin's `pyproject.toml` declares:

```toml
[project.entry-points."hermes_agent.plugins"]
lemonade = "hermes_lemonade"
```

A plain `uv pip install -e .` into the same venv Hermes runs in is sufficient for auto-discovery —
no manual file copying, no directory drop-in. `hermes_lemonade/plugin.yaml` (`name`, `version`,
`description`, `author`, `kind: standalone`) is separate metadata used for Hermes' plugin listing
UI; it does not drive discovery itself — the entry point does.

## Activation

Two things are required in Hermes config (`~/.hermes/config.yaml`, or a test-local `config.yaml`
under a custom `HERMES_HOME`):

1. Opt the plugin in — third-party pip plugins are **not** loaded by default:

   ```yaml
   plugins:
     enabled: [lemonade]
   ```

2. Select `lemonade` as the provider per category you want it to back:

   ```yaml
   image_gen:
     provider: lemonade
   tts:
     provider: lemonade
   stt:
     provider: lemonade
   ```

You can activate any subset — e.g. only `tts.provider: lemonade` while leaving image gen on a
different provider.

## Built-in name collision rule

If a plugin registers a provider whose `name` matches a Hermes **built-in** provider name for
that category, registration is rejected. This plugin's providers are all named `"lemonade"`,
chosen to avoid the built-in names:

- Built-in TTS provider names: `edge`, `openai`, `elevenlabs`, `minimax`, `gemini`, `mistral`,
  `xai`, `piper`, `kittentts`, `neutts`
- Built-in STT provider names: `local`, `local_command`, `groq`, `openai`, `mistral`, `xai`

(Image gen has no such collision either, since `"lemonade"` isn't a built-in image provider name.)

## Debugging plugin loading

```bash
hermes plugins list                      # should list "lemonade"
HERMES_PLUGINS_DEBUG=1 hermes plugins list  # verbose discovery diagnostics
```

If `lemonade` doesn't show up, check:

- The plugin package is actually installed in the venv Hermes is running from
  (`uv pip list | grep hermes-lemonade`).
- `plugins.enabled` in `config.yaml` includes `lemonade`.
- `~/.hermes/logs/agent.log` for import errors or entry-point resolution failures at startup.
