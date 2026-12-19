#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

export PYTHONUTF8=1
export PYTHONDONTWRITEBYTECODE=1

is_python311() {
  local probe
  command -v "$1" >/dev/null 2>&1 || return 1
  probe=$("$1" -c 'import sys; print("python311+" if sys.version_info >= (3, 11) else "")' 2>/dev/null) || return 1
  [[ "$probe" == "python311+" ]]
}

find_python311() {
  local candidate
  for candidate in python3 python3.14 python3.13 python3.12 python3.11 \
    /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
    /usr/local/bin/python3.14 /usr/local/bin/python3.13 /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
    "$HOME/.local/bin/python3.14" "$HOME/.local/bin/python3.13" "$HOME/.local/bin/python3.12" "$HOME/.local/bin/python3.11"; do
    if is_python311 "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

if [[ -n "${PYTHON:-}" ]] && ! is_python311 "$PYTHON"; then
  printf 'ERROR: PYTHON must identify a working Python 3.11+ interpreter: %s\n' "$PYTHON" >&2
  exit 1
fi

if [[ -n "${PYTHON:-}" ]]; then
  run_py() { "$PYTHON" -B "$@"; }
elif python_bin=$(find_python311); then
  run_py() { "$python_bin" -B "$@"; }
elif command -v uv >/dev/null 2>&1; then
  run_py() { uv run --no-project --python '>=3.11' python -B "$@"; }
else
  echo "ERROR: Python 3.11+ or uv is required (tomllib support)." >&2
  exit 1
fi

if pycache_entry=$(find skills/agent-skills-setup \( -name '__pycache__' -o -name '*.pyc' \) -print -quit 2>/dev/null) && [[ -n "$pycache_entry" ]]; then
  printf 'ERROR: bytecode cache is not allowed inside skills/agent-skills-setup/: %s\n' "$pycache_entry" >&2
  printf 'Remove it (e.g. rm -rf "%s") and run Python with -B or PYTHONDONTWRITEBYTECODE=1.\n' "$pycache_entry" >&2
  exit 1
fi

run_py -c '
import sys, unittest
suite = unittest.defaultTestLoader.discover("tests", pattern="test_*.py")
result = unittest.TextTestRunner(verbosity=2).run(suite)
if result.testsRun == 0:
    sys.exit("ERROR: zero unittest cases executed under tests/")
sys.exit(0 if result.wasSuccessful() else 1)
'
run_py skills/agent-skills-setup/scripts/migrate_context.py --help >/dev/null

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
run_py scripts/package_skill.py --output "$tmp_dir/agent-skills-setup.zip" >/dev/null
