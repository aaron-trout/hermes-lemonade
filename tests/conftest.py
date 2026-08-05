"""Shared pytest bootstrap for hermes-lemonade tests.

Only import-path setup lives here, so it applies to both suites. Fixtures
that manipulate HERMES_HOME / LEMONADE_* env vars belong in
``tests/unit/conftest.py`` -- applying them suite-wide would break the
integration tests, which need the developer's real LEMONADE_BASE_URL and
the ``.hermes-test/`` config.
"""

import os
import sys
from pathlib import Path

# hermes_lemonade's providers subclass ABCs defined in hermes-agent
# (agent.tts_provider, agent.image_gen_provider, agent.transcription_provider, ...).
# hermes-agent isn't installed as a package in this repo's venv/CI, so fall
# back to the local hermes-agent clone at .hermes-src/ (see
# scripts/setup-venv.sh, which clones hermes-agent there) if the "agent"
# package isn't otherwise importable (e.g. via an editable install or a
# PYTHONPATH the test runner already set). HERMES_AGENT_PATH lets a
# developer point at a different checkout without editing this file.
try:
    import agent  # noqa: F401
except ImportError:
    _hermes_agent_path = os.environ.get("HERMES_AGENT_PATH")
    _HERMES_AGENT_FALLBACK = Path(_hermes_agent_path) if _hermes_agent_path else (
        Path(__file__).resolve().parent.parent / ".hermes-src"
    )
    if _HERMES_AGENT_FALLBACK.is_dir():
        sys.path.insert(0, str(_HERMES_AGENT_FALLBACK))
