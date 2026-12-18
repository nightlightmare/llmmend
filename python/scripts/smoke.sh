#!/usr/bin/env bash
# Installs the built wheel into a clean virtual environment, outside the source tree, and checks
# it there: py.typed is shipped, the README examples pass (python -m doctest), and each module
# loads only what it may (tests/isolation.py, ADR 0004). Run from python/ after `uv build`:
#   scripts/smoke.sh [python-version]
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
wheel="$(ls "$here"/dist/llmmend-*.whl | head -n 1)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

uv venv --quiet --no-project --python "${1:-3.11}" "$tmp/venv"
uv pip install --quiet --no-cache --python "$tmp/venv/bin/python" "$wheel"
cp "$here/README.md" "$tmp/README.md"
cp "$here/tests/isolation.py" "$tmp/isolation.py"
cd "$tmp"

venv_python="$tmp/venv/bin/python"
"$venv_python" - <<'PY'
import importlib.resources, pathlib, llmmend
location = pathlib.Path(llmmend.__file__).resolve()
assert "site-packages" in location.parts, location
assert importlib.resources.files("llmmend").joinpath("py.typed").is_file(), "py.typed is missing"
print(f"smoke: llmmend from {location.parent}")
PY
"$venv_python" -m doctest README.md
"$venv_python" isolation.py
echo "smoke ok: $(basename "$wheel") on $("$venv_python" -V)"
