"""The probes behind the "Compared with json-repair" table in python/README.md.

Every cell comes from a probe that calls the package on fixed inputs (ADR 0017's pattern, promo
design Q45). Run with uv, which installs the pinned versions from python/compare/uv.lock:

    uv run python/compare/check.py            print the table as measured
    uv run python/compare/check.py --check    fail when the English README disagrees

Dependabot bumps json-repair monthly; a release that changes a cell fails --check until the table
is re-run, updated in all three languages and re-dated.
"""

from __future__ import annotations

import io
import re
import statistics
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import requires, version
from pathlib import Path
from typing import Any

import json_repair
from pydantic import BaseModel

from llmmend.json import extract_json

README = Path(__file__).resolve().parent.parent / "README.md"
HEADING = "## Compared with json-repair"
PACKAGES = ("llmmend", "json-repair")
# Versions named in the "Checked on" line.
VERSIONED = ("json-repair", "pydantic")
SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
IMPORT_RUNS = 5
# Import times vary by machine and load: the check only catches a change of this factor or more,
# such as a package starting to import pydantic.
IMPORT_TOLERANCE = 3.0


@dataclass(frozen=True)
class Cell:
    """A probed cell: `Yes`, `No`, `Partly` or a count, with an optional footnote number."""

    value: str
    note: int | None = None

    def __str__(self) -> str:
        if self.note is None:
            return self.value
        return f"{self.value} {''.join(SUPERSCRIPTS[int(d)] for d in str(self.note))}"


def share(passed: int, total: int, note: int | None = None) -> Cell:
    """`Yes` when every input passed, `No` when none did, else `Partly` with its footnote."""
    if passed == total:
        return Cell("Yes")
    if passed == 0:
        return Cell("No")
    return Cell("Partly", note)


def attempt(fn: Callable[[], Any]) -> Any:
    """The function's result, or None when it raises."""
    try:
        return fn()
    except Exception:
        return None


def jr(text: str) -> Any:
    return json_repair.repair_json(text, return_objects=True)


def ll(text: str) -> Any:
    result = extract_json(text)
    return result.value if result.ok else None


ADA = {"name": "Ada", "age": 36}

# JSON somewhere in a reply.
FOUND = [
    'Sure! Here is the data: {"name": "Ada", "age": 36}. Let me know if you need more.',
    'Here you go:\n```json\n{"name": "Ada", "age": 36}\n```\nAnything else?',
    '<think>The user wants {"name": ...}? Let me use {"draft": true}.</think>\n'
    '{"name": "Ada", "age": 36}',
]

# The slips models make most: single quotes, comments, trailing commas, Python constants.
COMMON = [
    ("{'name': 'Ada', 'age': 36}", ADA),
    ('{"name": "Ada", // the name\n "age": 36 /* years */}', ADA),
    ('{"name": "Ada", "tags": ["a", "b",],}', {"name": "Ada", "tags": ["a", "b"]}),
    ('{"ok": True, "missing": None, "bad": False}', {"ok": True, "missing": None, "bad": False}),
]

TRUNCATED = ('{"name": "Ada", "tags": ["a", "b', {"name": "Ada", "tags": ["a", "b"]})

# Broken beyond the common slips, each with one reading a person would agree on.
BEYOND = [
    ('{"a": 1 "b": 2}', {"a": 1, "b": 2}),
    ('{"a" 1}', {"a": 1}),
    ('{"a": hello world}', {"a": "hello world"}),
    ('{"a": "say "hi" now"}', {"a": 'say "hi" now'}),
    ("[1, 2 3]", [1, 2, 3]),
    ('{"a": 1,, "b": 2}', {"a": 1, "b": 2}),
    ('{"a": [1, 2}', {"a": [1, 2]}),
    ('{"a": “curly”}', {"a": "curly"}),
    ('{"a": .5}', {"a": 0.5}),
    ('{"a": 01}', {"a": 1}),
]


class Person(BaseModel):
    name: str
    age: int


def find_llmmend() -> Cell:
    return share(sum(ll(text) == ADA for text in FOUND), len(FOUND))


def find_json_repair() -> Cell:
    return share(sum(attempt(lambda t=text: jr(t)) == ADA for text in FOUND), len(FOUND), 1)


def common(parse: Callable[[str], Any]) -> Cell:
    return share(sum(attempt(lambda t=t: parse(t)) == want for t, want in COMMON), len(COMMON))


def beyond(parse: Callable[[str], Any], note: int | None = None) -> Callable[[], Cell]:
    def probe() -> Cell:
        passed = sum(attempt(lambda t=t: parse(t)) == want for t, want in BEYOND)
        return Cell(f"{passed} of {len(BEYOND)}", note)

    return probe


def truncated(parse: Callable[[str], Any]) -> Cell:
    return share(int(attempt(lambda: parse(TRUNCATED[0])) == TRUNCATED[1]), 1)


def reports_llmmend() -> Cell:
    inputs = [text for text, _ in COMMON] + [TRUNCATED[0]]
    return share(sum(bool(extract_json(text).issues) for text in inputs), len(inputs))


def reports_json_repair() -> Cell:
    inputs = [text for text, _ in COMMON] + [TRUNCATED[0]]

    def logged(text: str) -> bool:
        _, log = json_repair.repair_json(text, return_objects=True, logging=True)
        return bool(log)

    return share(sum(logged(text) for text in inputs), len(inputs), 3)


def validates_llmmend() -> Cell:
    good = extract_json("{'name': 'Ada', 'age': 36,}", model=Person)
    bad = extract_json('{"name": "Ada", "age": "old"}', model=Person)
    returns_model = good.ok and isinstance(good.value, Person)
    rejects = not bad.ok and bad.error == "schema_mismatch"
    return share(returns_model + rejects, 2)


def validates_json_repair() -> Cell:
    def good() -> bool:
        value = json_repair.repair_json(
            "{'name': 'Ada', 'age': 36,}", return_objects=True, schema=Person
        )
        return isinstance(value, Person)

    def rejects() -> bool:
        try:
            json_repair.repair_json(
                '{"name": "Ada", "age": "old"}', return_objects=True, schema=Person
            )
        except ValueError as error:
            return "jsonschema is required" not in str(error)
        return False

    return share(bool(attempt(good)) + bool(attempt(rejects)), 2, 4)


def file_llmmend() -> Cell:
    result = attempt(lambda: extract_json(io.StringIO("{'a': 1,}")))  # type: ignore[arg-type]
    return share(int(result is not None and result.ok and result.value == {"a": 1}), 1)


def file_json_repair() -> Cell:
    return share(int(attempt(lambda: json_repair.load(io.StringIO("{'a': 1,}"))) == {"a": 1}), 1)


def dependencies(package: str) -> Cell:
    """Required dependencies, and those of each extra: `0`, or `0, or 2 with [schema]`."""
    base = 0
    extras: dict[str, int] = {}
    for requirement in requires(package) or []:
        extra = re.search(r"""extra\s*==\s*["']([^"']+)["']""", requirement)
        if extra:
            extras[extra[1]] = extras.get(extra[1], 0) + 1
        else:
            base += 1
    with_extras = "".join(f", or {base + n} with `[{name}]`" for name, n in sorted(extras.items()))
    return Cell(f"{base}{with_extras}")


def import_ms(module: str) -> float:
    """Cumulative `-X importtime` of a module and its parents, in ms, startup excluded."""
    err = subprocess.run(
        [sys.executable, "-X", "importtime", "-c", f"import {module}"],
        capture_output=True,
        text=True,
        check=True,
    ).stderr
    top = module.split(".")[0]
    total = 0
    for line in err.splitlines():
        parts = line.split("|")
        if len(parts) != 3 or not parts[1].strip().isdigit():
            continue
        name = parts[2][1:]
        # Only the top-level entries: nested ones are inside their parent's cumulative time.
        if not name.startswith(" ") and (name == top or name.startswith(f"{top}.")):
            total += int(parts[1])
    return total / 1000


def import_times() -> dict[str, float]:
    """The median of IMPORT_RUNS runs for each package, interleaved so load affects both."""
    modules = {"llmmend": "llmmend.json", "json-repair": "json_repair"}
    runs: dict[str, list[float]] = {package: [] for package in modules}
    for _ in range(IMPORT_RUNS):
        for package, module in modules.items():
            runs[package].append(import_ms(module))
    return {package: statistics.median(times) for package, times in runs.items()}


IMPORT_ROW = "Import time, CPython 3.14"

ROWS: list[tuple[str, dict[str, Callable[[], Cell]]]] = [
    (
        "Finds JSON in prose, code fences and `<think>` blocks",
        {"llmmend": find_llmmend, "json-repair": find_json_repair},
    ),
    (
        "Repairs quotes, comments, trailing commas, Python constants",
        {"llmmend": lambda: common(ll), "json-repair": lambda: common(jr)},
    ),
    (
        "Repairs missing commas and colons, unquoted values, stray quotes",
        {"llmmend": beyond(ll, 2), "json-repair": beyond(jr)},
    ),
    (
        "Reads truncated JSON",
        {"llmmend": lambda: truncated(ll), "json-repair": lambda: truncated(jr)},
    ),
    (
        "Reports what was repaired",
        {"llmmend": reports_llmmend, "json-repair": reports_json_repair},
    ),
    (
        "Validates with a Pydantic model",
        {"llmmend": validates_llmmend, "json-repair": validates_json_repair},
    ),
    (
        "Reads a file object",
        {"llmmend": file_llmmend, "json-repair": file_json_repair},
    ),
    (
        "Dependencies",
        {
            "llmmend": lambda: dependencies("llmmend"),
            "json-repair": lambda: dependencies("json-repair"),
        },
    ),
]


@dataclass(frozen=True)
class Measured:
    """What the probes found: the table's cells, import times and versions."""

    rows: list[tuple[str, list[str]]]
    import_ms: dict[str, float]
    versions: dict[str, str]


def measure() -> Measured:
    if sys.version_info[:2] != (3, 14):
        sys.exit(f"run on CPython 3.14 (python/compare/.python-version), not {sys.version}")
    rows = [(label, [str(probes[p]()) for p in PACKAGES]) for label, probes in ROWS]
    return Measured(rows, import_times(), {name: version(name) for name in VERSIONED})


def ms_cell(ms: float) -> str:
    return f"{ms:.0f} ms"


def table(measured: Measured) -> str:
    rows = [("", list(PACKAGES)), ("---", ["---"] * len(PACKAGES)), *measured.rows]
    rows.append((IMPORT_ROW, [ms_cell(measured.import_ms[p]) for p in PACKAGES]))
    return "\n".join(f"| {label} | {' | '.join(cells)} |" for label, cells in rows)


def version_line(measured: Measured) -> str:
    names = " and ".join(f"{name} {v}" for name, v in measured.versions.items())
    return f"Checked on <date> with {names}, on CPython {sys.version.split()[0]}."


def section(markdown: str) -> str | None:
    """The README's comparison section, up to the next `## ` heading."""
    start = markdown.find(f"\n{HEADING}\n")
    if start < 0:
        return None
    end = markdown.find("\n## ", start + len(HEADING) + 2)
    return markdown[start : end if end >= 0 else None]


def readme_rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        if line.startswith("|") and not re.fullmatch(r"[|\s:-]+", line):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def check(markdown: str, measured: Measured) -> list[str]:
    """The differences between the README and the measurement; empty when they agree."""
    text = section(markdown)
    if text is None:
        return [f'README: no "{HEADING}" section']
    problems = []
    got = readme_rows(text)
    if not got or got[0][1:] != list(PACKAGES):
        return [f"README: the table's header should name {', '.join(PACKAGES)}"]
    want = [*measured.rows, (IMPORT_ROW, None)]
    if [row[0] for row in got[1:]] != [label for label, _ in want]:
        problems.append(
            "README: rows differ\n  README:   "
            + " / ".join(row[0] for row in got[1:])
            + "\n  measured: "
            + " / ".join(label for label, _ in want)
        )
        return problems
    for row, (label, cells) in zip(got[1:], want, strict=True):
        for package, cell, expected in zip(PACKAGES, row[1:], cells or [None] * 2, strict=True):
            if expected is not None:
                if cell != expected:
                    problems.append(
                        f'"{label}", {package}: README says {cell!r}, probe {expected!r}'
                    )
                continue
            match = re.fullmatch(r"(\d+(?:\.\d+)?) ms", cell)
            ms = measured.import_ms[package]
            if not match:
                problems.append(f'"{label}", {package}: {cell!r} is not "<n> ms"')
            elif not 1 / IMPORT_TOLERANCE <= ms / float(match[1]) <= IMPORT_TOLERANCE:
                problems.append(
                    f'"{label}", {package}: README says {cell}, measured {ms_cell(ms)} '
                    f"(more than {IMPORT_TOLERANCE:g}x apart)"
                )
    line = re.search(r"^Checked on \d{4}-\d{2}-\d{2} with (.+)$", text, re.MULTILINE)
    if not line:
        problems.append('README: no "Checked on <YYYY-MM-DD> with …" line')
    else:
        for name, v in measured.versions.items():
            if not re.search(rf"(?<![\w.-]){re.escape(name)} {re.escape(v)}(?![\w.-])", line[1]):
                problems.append(f'README: the "Checked on" line should name {name} {v}')
    return problems


def main() -> None:
    measured = measure()
    if "--check" not in sys.argv[1:]:
        print(table(measured))
        print()
        print(version_line(measured))
        return
    problems = check(README.read_text(encoding="utf-8"), measured)
    if problems:
        print(
            "python/README.md disagrees with the probes (python/compare/check.py):", file=sys.stderr
        )
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        print(
            "\nRe-run `uv run python/compare/check.py`, update the table in all three languages "
            "and re-date the line.",
            file=sys.stderr,
        )
        sys.exit(1)
    print("python/README.md comparison ok")


if __name__ == "__main__":
    main()
