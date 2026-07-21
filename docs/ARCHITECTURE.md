# Architecture

## Capability mapping

| Capability | Hermes ABC | Provider class | Lemonade endpoint | Hardcoded model |
|---|---|---|---|---|
| Text-to-image | `ImageGenProvider` | `LemonadeImageGenProvider` | `POST /api/v1/images/generations` | `Flux-2-Klein-4B` (`config.IMAGE_MODEL`) |
| Image-to-image (edit) | `ImageGenProvider` | `LemonadeImageGenProvider` | `POST /api/v1/images/edits` | `Flux-2-Klein-4B` |
| Text-to-speech | `TTSProvider` | `LemonadeTTSProvider` | `POST /api/v1/audio/speech` | `kokoro-v1` (`config.TTS_MODEL`) |
| Speech-to-text | `TranscriptionProvider` | `LemonadeTranscriptionProvider` | `POST /api/v1/audio/transcriptions` | `Whisper-Large-v3-Turbo` (`config.STT_MODEL`) |

All three providers register under the name `"lemonade"` (`ImageGenProvider.name`,
`TTSProvider.name`, `TranscriptionProvider.name` each return `"lemonade"`) — one name per
category, activated independently via `image_gen.provider` / `tts.provider` / `stt.provider` in
Hermes config.

## Why native provider registration (Route B) over custom tools

Two ways to expose Lemonade to Hermes were possible: (A) define new custom-named tools (e.g.
`lemonade_generate_image`), or (B) implement hermes-agent's provider ABCs and register them as
backends for Hermes' *existing* tools. This project took Route B:

- **Least code.** No new tool schema, no new system-prompt tool documentation, no argument
  parsing beyond what the ABC methods already require.
- **Automatic media handling.** Hermes' existing image/audio cache and delivery pipeline is
  reused as-is — `image_gen.py` calls `save_b64_image()` from `agent.image_gen_provider` to
  write into Hermes' cache; `tts.py` writes to the `output_path` Hermes hands it. Nothing
  plugin-specific needed to be built for caching or delivery.
- **Config-picker integration comes free.** Users select `lemonade` as a provider exactly the
  way they'd select `openai`/`elevenlabs`/`edge`/etc — no bespoke config surface for this plugin.
- **Image edits come free.** `ImageGenProvider.generate()`'s calling convention already threads
  an `image_url` (and `reference_image_urls`) through to providers; `LemonadeImageGenProvider.generate()`
  (see `hermes_lemonade/image_gen.py`) just branches on whether a source image is present —
  `client.edit_image()` vs `client.generate_image()`. No second tool, no separate routing logic
  needed in Hermes itself. (Lemonade's edit endpoint accepts one source image, not a list, so
  `capabilities()` advertises `max_reference_images: 1`.)

## Why pip entry-point packaging over a directory drop-in

`pyproject.toml` declares `[project.entry-points."hermes_agent.plugins"] lemonade = "hermes_lemonade"`.
Hermes discovers plugins by scanning `importlib.metadata.entry_points()` for that group at
startup — this is the sanctioned mechanism for third-party pip-installed Hermes plugins (as
opposed to a directory manually dropped into a Hermes-owned plugins folder). Reasons this was
chosen:

- **Standard.** `uv pip install -e .` into the same venv Hermes runs in is the entire
  installation step; no file-copying or Hermes-side manual registration.
- **Testable.** The same package is a normal importable Python package — `tests/unit/` imports
  `hermes_lemonade.*` directly, with no dual code path between "installed as a Hermes plugin" and
  "under test."
- **Matches expected third-party plugin shape.** This is how real third-party Hermes plugins are
  expected to ship and be discovered; building against that contract now avoids a rewrite later.

## Error-handling asymmetry (by design, not a bug)

| Provider | Method | On failure |
|---|---|---|
| `LemonadeImageGenProvider` | `generate()` | Never raises — always returns `error_response(...)` |
| `LemonadeTTSProvider` | `synthesize()` | **Raises** (propagates `LemonadeError` or other exception) |
| `LemonadeTranscriptionProvider` | `transcribe()` | Never raises — always returns `{"success": False, "transcript": "", "error": ..., "provider": "lemonade"}` |

This mirrors hermes-agent's ABC contracts exactly, not a stylistic inconsistency this project
introduced. `ImageGenProvider.generate()` and `TranscriptionProvider.transcribe()` are called by
dispatch code that inspects a returned envelope; `TTSProvider.synthesize()` is called by dispatch
code that expects to catch an exception and convert it itself. Wrapping `synthesize()` in a
try/except to "normalize" it to the same never-raises shape as the other two would silently break
Hermes' TTS dispatcher, which relies on the raise. See `docs/hermes-plugin-notes.md` for the full
ABC method signatures.

## Data flow

```
Hermes tool call (image_generate / text_to_speech / transcribe_audio)
        │
        ▼
Hermes provider dispatch (looks up configured "<category>.provider: lemonade")
        │
        ▼
LemonadeImageGenProvider.generate()  /  LemonadeTTSProvider.synthesize()  /  LemonadeTranscriptionProvider.transcribe()
        │
        ▼
LemonadeClient.generate_image() / .edit_image() / .speech() / .transcribe()
        │   (requests.Session; config.api_url() builds the URL; config.auth_headers() adds
        │    Authorization only if LEMONADE_API_KEY is set)
        ▼
Lemonade server:  POST {LEMONADE_BASE_URL}/api/v1/...
        │
        ▼
Response: b64_json (images) / raw audio bytes (speech) / {"text": ...} (transcription)
        │
        ├─ image gen/edit: b64 decoded and written via save_b64_image() (prefix "lemonade_flux")
        │                  into Hermes' cache (under $HERMES_HOME/cache/) → path returned in
        │                  success_response()
        ├─ TTS:            raw bytes written directly to the output_path Hermes passed into
        │                  synthesize() → that path returned (or an exception propagates on failure)
        └─ STT:            audio read from the file_path Hermes passed into transcribe() →
                           transcript text returned inside a {success, transcript, provider} dict
```

## Deferred / out of scope this iteration

- **Config-driven model selection.** `IMAGE_MODEL`, `TTS_MODEL`, `STT_MODEL` are hardcoded
  constants in `config.py`; there's no config.yaml surface to override them yet.
- **Richer voice listing for TTS.** `tts.py`'s `_KNOWN_VOICES` is a small curated subset (6
  voices) inferred from Kokoro-82M's naming convention, not an exhaustive or Lemonade-confirmed
  enumeration. Callers can pass any valid Kokoro voice string even if unlisted.
  See `docs/lemonade-api.md`.
- **Streaming TTS.** `synthesize()` returns a complete file path; no chunked/streaming audio path.
- **Lemonade's `/images/variations` and `/images/upscale` endpoints.** Not wired to any Hermes
  capability — only `/images/generations` and `/images/edits` are used.
