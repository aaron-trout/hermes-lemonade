#!/usr/bin/env bash
# Sets up a repo-local dev environment for hermes-lemonade:
#   - a .venv/ managed exclusively by `uv` (never stdlib venv/pip)
#   - a sibling checkout of hermes-agent at .hermes-src/ (the plugin's host)
#   - a repo-local Hermes home at .hermes-test/ pre-wired to load this plugin
#
# Safe to re-run: every step below is idempotent.

set -euo pipefail

# Resolve repo root so this script works regardless of the caller's cwd.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

VENV_DIR="${REPO_ROOT}/.venv"
HERMES_SRC_DIR="${REPO_ROOT}/.hermes-src"
HERMES_TEST_HOME="${REPO_ROOT}/.hermes-test"
HERMES_AGENT_REPO_URL="https://github.com/NousResearch/hermes-agent.git"

echo "==> hermes-lemonade dev environment setup"

# ---------------------------------------------------------------------------
# 1. Require uv. This project manages venvs/deps exclusively via uv --
#    never stdlib venv/pip -- so fail loudly rather than silently falling
#    back to something else.
# ---------------------------------------------------------------------------
if ! command -v uv >/dev/null 2>&1; then
    echo "ERROR: 'uv' is not on PATH." >&2
    echo "This project requires uv for all venv/dependency management." >&2
    echo "Install it from: https://docs.astral.sh/uv/" >&2
    exit 1
fi
echo "==> found uv: $(command -v uv) ($(uv --version))"

# ---------------------------------------------------------------------------
# 2. Create .venv/ if it doesn't already exist.
# ---------------------------------------------------------------------------
if [ -d "${VENV_DIR}" ]; then
    echo "==> .venv/ already exists, skipping creation"
else
    echo "==> creating .venv/"
    uv venv "${VENV_DIR}"
fi

# ---------------------------------------------------------------------------
# 3. Clone hermes-agent into .hermes-src/ if not already present.
# ---------------------------------------------------------------------------
if [ -d "${HERMES_SRC_DIR}" ]; then
    echo "==> .hermes-src/ already exists, skipping clone"
    if ! git -C "${HERMES_SRC_DIR}" pull; then
        echo "WARNING: 'git pull' in .hermes-src/ failed (local changes?)." >&2
        echo "         Continuing with the existing checkout as-is." >&2
    fi
else
    echo "==> cloning hermes-agent into .hermes-src/"
    git clone "${HERMES_AGENT_REPO_URL}" "${HERMES_SRC_DIR}"
fi

# ---------------------------------------------------------------------------
# 4. Install hermes-agent (editable, base install).
#
#    hermes-agent's own `agent`, `tools`, and `hermes_cli` packages (the
#    ones this plugin imports from, and the `hermes` CLI entry point) are
#    core packages, not gated behind an extra -- their imports resolve with
#    only hermes-agent's base [project.dependencies]. hermes-agent's `dev`
#    extra (debugpy/pytest/pytest-asyncio/mcp/starlette/ty/ruff/setuptools)
#    is for developing hermes-agent ITSELF (linting, type-checking, running
#    ITS OWN test suite) -- irrelevant to using it as a host for this
#    plugin. So: base install only, no extras.
# ---------------------------------------------------------------------------
echo "==> installing hermes-agent (editable, base install) into .venv"
uv pip install --python "${VENV_DIR}" -e "${HERMES_SRC_DIR}"

# ---------------------------------------------------------------------------
# 5. Install this plugin (editable, with dev/test extras).
# ---------------------------------------------------------------------------
echo "==> installing hermes-lemonade (editable, with [dev] extra) into .venv"
uv pip install --python "${VENV_DIR}" -e "${REPO_ROOT}[dev]"

# ---------------------------------------------------------------------------
# 6. Seed a repo-local Hermes home directory at .hermes-test/.
# ---------------------------------------------------------------------------
echo "==> seeding .hermes-test/"
mkdir -p "${HERMES_TEST_HOME}"

CONFIG_YAML="${HERMES_TEST_HOME}/config.yaml"
if [ -f "${CONFIG_YAML}" ]; then
    echo "    ${CONFIG_YAML} already exists, leaving it alone"
else
    cat > "${CONFIG_YAML}" <<'EOF'
plugins:
  enabled:
    - lemonade
image_gen:
  provider: lemonade
tts:
  provider: lemonade
stt:
  provider: lemonade
EOF
    echo "    wrote ${CONFIG_YAML}"
fi

ENV_FILE="${HERMES_TEST_HOME}/.env"
if [ -f "${ENV_FILE}" ]; then
    echo "    ${ENV_FILE} already exists, leaving it alone"
else
    cat > "${ENV_FILE}" <<'EOF'
# Point at your Lemonade instance, e.g.:
# LEMONADE_BASE_URL=https://your-lemonade-host.example.com
LEMONADE_BASE_URL=http://localhost:13305
EOF
    echo "    wrote ${ENV_FILE}"
fi

# ---------------------------------------------------------------------------
# 7. Done. Print a summary.
# ---------------------------------------------------------------------------
cat <<EOF

==> Setup complete.

Activate the venv:
    source .venv/bin/activate

Point Hermes at the repo-local test home (so it picks up config.yaml above
and auto-loads the lemonade plugin):
    export HERMES_HOME="${HERMES_TEST_HOME}"

Before running integration tests, edit ${ENV_FILE} with your real Lemonade
server URL (it currently defaults to http://localhost:13305), then either:
    export LEMONADE_BASE_URL=https://your-lemonade-host
or source the file directly:
    set -a && source "${ENV_FILE}" && set +a

Run the test suite:
    ./scripts/run-tests.sh
EOF
