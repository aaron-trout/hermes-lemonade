"""Integration test: the lemonade plugin is discoverable/loadable inside a
REAL Hermes instance (not just importable as a Python module -- that's
covered by the unit tests).

Runs `hermes plugins list` as a subprocess against the venv built by
scripts/setup-venv.sh, with HERMES_HOME pointed at this repo's
.hermes-test/ (which has config.yaml enabling the lemonade plugin), and
asserts "lemonade" shows up in the output.

This does NOT need LEMONADE_BASE_URL -- it only checks plugin
discovery/loading, not actual Lemonade connectivity. It DOES need the full
dev environment (.venv with hermes-agent installed) to exist, so it has its
own skip condition: skipped (not failed) if .venv/bin/hermes is missing,
meaning scripts/setup-venv.sh hasn't been run yet.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]
HERMES_BIN = REPO_ROOT / ".venv" / "bin" / "hermes"
HERMES_TEST_HOME = REPO_ROOT / ".hermes-test"


@pytest.mark.skipif(
    not HERMES_BIN.exists(),
    reason=f"{HERMES_BIN} not found -- run scripts/setup-venv.sh first",
)
def test_lemonade_plugin_is_listed():
    result = subprocess.run(
        [str(HERMES_BIN), "plugins", "list"],
        env={**os.environ, "HERMES_HOME": str(HERMES_TEST_HOME)},
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert "lemonade" in result.stdout.lower(), (
        f"'lemonade' not found in `hermes plugins list` output.\n"
        f"exit code: {result.returncode}\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )
