#!/usr/bin/env bash
# [ZCODE-GUARD isolated-pytest]
#
# Unified isolated test entrypoint for TradingAgents-AShare.
# Development rules and subagent definitions must reference this script;
# the isolation recipe lives here and nowhere else (it had drifted across
# docs and prompts — setting only KNOWLEDGE_ROOT is NOT enough because
# default_knowledge_root() prefers AUTO_DEV_KNOWLEDGE_ROOT).
#
# Usage:
#   scripts/isolated_pytest.sh <pytest args...>
#
# What it guarantees for the pytest child process:
#   - fresh temp root under /tmp (pinned to /tmp — NOT the default TMPDIR —
#     because a previous acceptance run hit a fixture-database guard failure
#     under the macOS default temp path; see
#     docs/task_runs/SCORE-006-20261104-104552/task.md. The repo currently
#     contains no code for that guard), with an
#     empty KNOWLEDGE_ROOT *and* AUTO_DEV_KNOWLEDGE_ROOT;
#   - DATABASE_URL pointing at a throwaway sqlite fixture DB;
#   - TRADEFLOW_DB_PATH pointing at a throwaway sqlite fixture DB (without
#     it, api/services/tradeflow_service.py falls back to the repo-root
#     tradeflow.db and tests DO write the production DB — that happened on
#     2026-12-07);
#   - plugin autoload disabled (stable pytest baseline) and PYTEST_ADDOPTS
#     cleared, so caller-injected addopts cannot change the baseline;
#   - placeholder LLM keys.
#
# On top of the env vars above, tests/conftest.py (loaded for every in-repo
# test run) applies its own default isolation for DATABASE_URL /
# TRADEFLOW_DB_PATH and installs a hard guard: any sqlite3.connect that
# resolves to the repo-root tradingagents.db or tradeflow.db raises
# RuntimeError("TA_PYTEST_PROD_DB_GUARD: ...") and fails the test.
#
# The script's own pytest options are placed AFTER the caller's arguments so
# a second --basetemp from the caller can never override the managed temp
# directory.
#
# Security notes (keep in sync with .zcode/rules/tradingagents-development.md):
#   - Only the LLM keys are placeholders. api/main.py calls load_dotenv(),
#     which still pulls every OTHER credential from .env into the test
#     process — so tests must never call those live/paid endpoints.
#   - PYTHON can be overridden by the caller (used by tests); anything else
#     isolation-critical is pinned by this script.
#   - The temp directory is created with mktemp and removed on exit.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$REPO_ROOT"

PYTHON="${PYTHON:-$REPO_ROOT/.venv/bin/python}"

run_tmp="$(mktemp -d /tmp/ta-isolated.XXXXXX)"
mkdir -p "$run_tmp/kb"
cleanup() { rm -rf "$run_tmp"; }
trap cleanup EXIT

TMPDIR="$run_tmp" \
DATABASE_URL="sqlite:///$run_tmp/fixture.db" \
TRADEFLOW_DB_PATH="$run_tmp/tradeflow-fixture.db" \
KNOWLEDGE_ROOT="$run_tmp/kb" \
AUTO_DEV_KNOWLEDGE_ROOT="$run_tmp/kb" \
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
PYTEST_ADDOPTS="" \
TA_API_KEY=fixture-fail-closed \
TA_VLM_API_KEY=fixture-fail-closed \
OPENAI_API_KEY=fixture-fail-closed \
"$PYTHON" -m pytest "$@" -p no:cacheprovider --basetemp "$run_tmp/pytest"
