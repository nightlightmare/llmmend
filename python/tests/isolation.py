"""Import isolation, the Python size budget (ADR 0004, design §2.10).

Each typical import runs in a fresh interpreter and its `sys.modules` is checked against an
allow-list. Run as a script against an installed package (scripts/smoke.sh); the test suite runs
it through tests/test_isolation.py.
"""

from __future__ import annotations

import json
import subprocess
import sys

FORBIDDEN = ("asyncio", "email", "http", "urllib", "importlib.metadata")

# import → the llmmend modules it may load (besides itself and the root).
ALLOWED = {
    "llmmend": set(),
    "llmmend.json": {"llmmend._errors", "llmmend._text"},
    "llmmend.chunk": {"llmmend._text"},
    "llmmend.sse": {
        "llmmend.json",
        "llmmend._errors",
        "llmmend._text",
        "llmmend._usage",
        "llmmend._wire",
    },
    "llmmend.prompt": {"llmmend._text"},
    "llmmend.cost": {"llmmend._usage"},
    "llmmend.retry": {"llmmend._errors"},
}

PROBE = """
import importlib, json, sys
before = set(sys.modules)
target = sys.argv[1]
module = importlib.import_module(target)
if sys.argv[2] == "all":
    for name in module.__all__:
        getattr(module, name)
print(json.dumps(sorted(set(sys.modules) - before)))
"""


def loaded(target: str, touch_all: bool = False) -> list[str]:
    """The modules `import target` loads in a fresh interpreter."""
    out = subprocess.run(
        [sys.executable, "-I", "-c", PROBE, target, "all" if touch_all else "import"],
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    modules: list[str] = json.loads(out)
    return modules


# classify_error reads a retry-after date with email.utils, imported on first use only.
EMAIL_PROBE = """
import sys
from llmmend.retry import classify_error
from llmmend.sse import LlmmendHttpError
classify_error(LlmmendHttpError(429, {"retry-after": "2"}, '{"error": {"message": "x"}}'))
classify_error(TimeoutError())
before = "email" in sys.modules
classify_error(LlmmendHttpError(503, {"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"}, ""))
print(before, "email.utils" in sys.modules)
"""


def email_is_lazy() -> bool:
    """Whether `llmmend.retry` loads `email` only when a retry-after date needs it."""
    out = subprocess.run(
        [sys.executable, "-I", "-c", EMAIL_PROBE], capture_output=True, check=True, text=True
    ).stdout
    return out.split() == ["False", "True"]


def problems() -> list[str]:
    """Every import that loads more than it may."""
    found = []
    for target, allowed in ALLOWED.items():
        modules = loaded(target)
        own = {m for m in modules if m.startswith("llmmend.")}
        if target != "llmmend":  # a package's own private files are its own
            own = {m for m in own if m != target and not m.startswith(target + ".")}
        # An allowed package may load its own private files.
        extra = {m for m in own if not any(m == a or m.startswith(a + ".") for a in allowed)}
        if extra:
            found.append(f"import {target} loads {sorted(extra)}")
        bad = [m for m in modules if m.split(".")[0] in FORBIDDEN or m in FORBIDDEN]
        if bad:
            found.append(f"import {target} loads {sorted(bad)}")
    modules = loaded("llmmend", touch_all=True)
    bad = [m for m in modules if m in ("asyncio", "importlib.metadata") or m.startswith("asyncio.")]
    if bad:
        found.append(f"touching llmmend.__all__ loads {sorted(bad)}")
    if not email_is_lazy():
        found.append("llmmend.retry loads email before a retry-after date needs it")
    return found


if __name__ == "__main__":
    issues = problems()
    for issue in issues:
        print(issue, file=sys.stderr)
    if issues:
        sys.exit(1)
    print(f"isolation ok: {len(ALLOWED)} imports and llmmend.__all__")
