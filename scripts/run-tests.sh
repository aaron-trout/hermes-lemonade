#!/usr/bin/env bash
# Runs hermes-lemonade's test suite.
#
# Unit tests (tests/unit) always run -- they're fully mocked, no network.
# Integration tests (tests/integration) only run if LEMONADE_BASE_URL is set,
# since they hit a real Lemonade server.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

VENV_DIR="${REPO_ROOT}/.venv"
PYTHON="${VENV_DIR}/bin/python3"

# ---------------------------------------------------------------------------
# 1. Require .venv to exist.
# ---------------------------------------------------------------------------
if [ ! -d "${VENV_DIR}" ]; then
    echo "ERROR: .venv/ not found." >&2
    echo "Run ./scripts/setup-venv.sh first." >&2
    exit 1
fi

FAILED=0

# ---------------------------------------------------------------------------
# 2. Always run unit tests.
# ---------------------------------------------------------------------------
echo "==> running unit tests"
if ! "${PYTHON}" -m pytest tests/unit -v; then
    FAILED=1
fi

# ---------------------------------------------------------------------------
# 3. Conditionally run integration tests.
# ---------------------------------------------------------------------------
if [ -n "${LEMONADE_BASE_URL:-}" ]; then
    echo "==> LEMONADE_BASE_URL is set (${LEMONADE_BASE_URL}); running integration tests"
    if ! "${PYTHON}" -m pytest tests/integration -v; then
        FAILED=1
    fi
else
    cat <<'EOF'
==> LEMONADE_BASE_URL is not set; skipping integration tests.
    To enable them, either:
        export LEMONADE_BASE_URL=https://your-lemonade-host && ./scripts/run-tests.sh
    or source the repo-local template first:
        set -a && source .hermes-test/.env && set +a && ./scripts/run-tests.sh
EOF
fi

# ---------------------------------------------------------------------------
# 4. Exit non-zero if any run step failed.
# ---------------------------------------------------------------------------
if [ "${FAILED}" -ne 0 ]; then
    echo "==> one or more test runs FAILED" >&2
    exit 1
fi

echo "==> all test runs passed"
