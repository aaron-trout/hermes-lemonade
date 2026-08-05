"""Fixtures scoped to the *unit* suite only.

These deliberately live here rather than in ``tests/conftest.py``: they
neutralize the environment that the integration suite depends on. An autouse
fixture at the ``tests/`` level would repoint HERMES_HOME away from
``.hermes-test/`` and strip LEMONADE_BASE_URL, sending the live-server tests
at localhost instead of the configured Lemonade instance.
"""

from pathlib import Path
from typing import Any, Dict

import pytest
import yaml


@pytest.fixture(autouse=True)
def hermes_home(tmp_path, monkeypatch):
    """Isolate every unit test from the developer's real Hermes install.

    hermes_lemonade.settings reads config via
    ``hermes_cli.config.load_config_readonly()``, which resolves
    ``get_config_path()`` to ``$HERMES_HOME/config.yaml``. Without pointing
    HERMES_HOME at a scratch dir, unit tests would read (and be sensitive
    to) whatever happens to be in the developer's real ``~/.hermes/config.yaml``
    -- making the suite machine-dependent and flaky. This also covers the
    provider-level ABCs (image_gen/save_b64_image etc.) that resolve cache
    dirs off HERMES_HOME the same way.

    Also clears LEMONADE_BASE_URL / LEMONADE_API_KEY so a developer's own
    shell environment can't leak into tests that assert on the module
    defaults or on config-block values -- those env vars are supposed to
    be the highest-precedence override, so a stray one left set in the
    shell would silently make config-precedence tests pass or fail for the
    wrong reason.
    """
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.delenv("LEMONADE_BASE_URL", raising=False)
    monkeypatch.delenv("LEMONADE_API_KEY", raising=False)
    return tmp_path


@pytest.fixture
def lemonade_config(hermes_home):
    """Factory fixture: write a dict as ``$HERMES_HOME/config.yaml``.

    Usage: ``lemonade_config({"tts": {"lemonade": {"voice": "am_adam"}}})``.
    Returns the path written, in case a test wants to inspect/mutate it
    further.
    """

    def _write(data: Dict[str, Any]) -> Path:
        config_path = hermes_home / "config.yaml"
        config_path.write_text(yaml.safe_dump(data))
        return config_path

    return _write
