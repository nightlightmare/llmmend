#!/usr/bin/env bash
# Fails when the built wheel is over its size budget (ADR 0004). The ceiling is 120 kB; the limit
# is the size measured when the last module landed plus 10 %, so growth shows up in review.
# Raise it, up to the ceiling, together with ADR 0004. Run from python/ after `uv build`:
#   scripts/wheel_size.sh
set -euo pipefail

limit=111600 # bytes: llmmend.json measured 40 727 bytes; with llmmend.chunk, 61 475; with llmmend.sse too, 101 407

here="$(cd "$(dirname "$0")/.." && pwd)"
wheel="$(ls "$here"/dist/llmmend-*.whl | head -n 1)"
size="$(wc -c < "$wheel" | tr -d ' ')"
if [ "$size" -gt "$limit" ]; then
  echo "wheel size: $(basename "$wheel") is $size bytes, over the $limit-byte budget" >&2
  exit 1
fi
echo "wheel size ok: $(basename "$wheel") is $size bytes (budget $limit)"
