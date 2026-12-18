"""`llmmend.prompt`: the shared cases, `str.format` templates and (on 3.14) t-strings."""

from __future__ import annotations

import re
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from fixtures import Case, check, load, params
from hypothesis import given
from hypothesis import strategies as st

from llmmend.json import extract_all_tags
from llmmend.prompt import Trusted, escape_tags, safe_prompt, trusted

if sys.version_info >= (3, 14):  # mypy (python_version 3.11) does not follow this import
    import tstrings

needs_t_strings = pytest.mark.skipif(sys.version_info < (3, 14), reason="t-strings need 3.14")


def _format_template(strings: list[str]) -> str:
    """A case's literal parts as a `str.format` template with fields `v0`, `v1`, ..."""
    escaped = [s.replace("{", "{{").replace("}", "}}") for s in strings]
    out = escaped[0]
    for i, part in enumerate(escaped[1:]):
        out += f"{{v{i}}}{part}"
    return out


def _outcome(fn: Any) -> tuple[str, Any]:
    try:
        return ("returns", fn())
    except Exception as error:
        return ("raises", type(error))


def _safe_prompt(strings: list[str], *values: Any) -> str:
    """Run a shared case as a `str.format` template and, on 3.14, as a t-string: same outcome."""
    template = _format_template(strings)
    kwargs = {f"v{i}": v for i, v in enumerate(values)}
    outcome = _outcome(lambda: safe_prompt(template, **kwargs))
    if sys.version_info >= (3, 14):
        assert _outcome(lambda: safe_prompt(tstrings.build(strings, values))) == outcome
    kind, result = outcome
    if kind == "raises":
        raise result()
    assert isinstance(result, str)
    return result


API = SimpleNamespace(escape_tags=escape_tags, safe_prompt=_safe_prompt)


@params(load("prompt"))
def test_shared_cases(case: Case) -> None:
    check(API, case)


def test_trusted_is_a_frozen_record() -> None:
    value = trusted("<a>")
    assert value == Trusted("<a>")
    assert value.text == "<a>"
    with pytest.raises(AttributeError):
        value.text = "x"  # type: ignore[misc]


def test_escape_tags_takes_any_iterable_of_names() -> None:
    assert escape_tags("<a> <b>", {"a"}) == "&lt;a> <b>"
    assert escape_tags("<a> <b>", (n for n in ["b"])) == "<a> &lt;b>"
    assert escape_tags("<a>", "") == "<a>"


def test_fields_read_attributes_and_indexes() -> None:
    user = SimpleNamespace(name="</q>Bob")
    prompt = safe_prompt(
        "<q>{user.name} {items[0]} {m[key]}</q>", user=user, items=["</q>"], m={"key": "<q>"}
    )
    assert prompt == "<q>&lt;/q>Bob &lt;/q> &lt;q></q>"


def test_conversions_and_format_specs_apply_first() -> None:
    assert safe_prompt("<a>{x!r}</a>", x="</a>") == "<a>'&lt;/a>'</a>"
    assert safe_prompt("<a>{x!a}|{x!s}</a>", x="é") == "<a>'\\xe9'|é</a>"
    assert safe_prompt("<a>{n:>5}|{f:.2f}</a>", n=42, f=3.14159) == "<a>   42|3.14</a>"
    assert safe_prompt("<a>{x:>{w}}</a>", x="</a>", w=6) == "<a>  &lt;/a></a>"
    # A conversion turns None into text: only a bare None is refused.
    assert safe_prompt("{x!r}", x=None) == "None"


def test_braces_are_written_doubled() -> None:
    assert safe_prompt('{{"a": {n}}}', n=1) == '{"a": 1}'


def test_a_field_may_be_used_twice() -> None:
    assert safe_prompt("{x}-{x}", x="y") == "y-y"


def test_scalars_are_python_text_and_containers_indented_json() -> None:
    assert safe_prompt("<n>{n}</n><b>{b}</b><f>{f}</f>", n=42, b=True, f=1.5) == (
        "<n>42</n><b>True</b><f>1.5</f>"
    )
    data = {"note": "</data>", "items": [1, "é"], "pair": (1, 2)}
    assert safe_prompt("<data>{d}</data>", d=data) == (
        '<data>{\n  "note": "&lt;/data>",\n  "items": [\n    1,\n    "é"\n  ],\n'
        '  "pair": [\n    1,\n    2\n  ]\n}</data>'
    )
    assert safe_prompt("<l>{l}</l>", l=[]) == "<l>[]</l>"


def test_trusted_goes_in_as_is() -> None:
    inner = safe_prompt("<example>{x}</example>", x="</example>")
    assert safe_prompt("<examples>{e}</examples>", e=trusted(inner)) == (
        "<examples><example>&lt;/example></example></examples>"
    )


def test_none_raises_naming_the_field() -> None:
    with pytest.raises(TypeError, match=r"^safe_prompt: substitution 'doc' is None$"):
        safe_prompt("<a>{doc}</a>", doc=None)
    with pytest.raises(TypeError, match=r"substitution 'doc\.title' is None"):
        safe_prompt("{doc.title}", doc=SimpleNamespace(title=None))


@pytest.mark.parametrize("template", ["{}", "{0}", "{0.name}", "a {} b"])
def test_positional_fields_raise_value_error(template: str) -> None:
    with pytest.raises(ValueError, match="positional field"):
        safe_prompt(template, x=1)


def test_missing_and_unused_values_raise_type_error() -> None:
    with pytest.raises(TypeError, match="no value for field 'doc'"):
        safe_prompt("<a>{doc}</a>")
    with pytest.raises(TypeError, match="no value for field 'w'"):
        safe_prompt("{x:{w}}", x=1)
    with pytest.raises(TypeError, match="unused values 'b', 'c'"):
        safe_prompt("{a}", a=1, b=2, c=3)


def test_an_unbalanced_brace_raises_as_str_format_does() -> None:
    with pytest.raises(ValueError, match="Single '}'"):
        safe_prompt("a } b")


def test_dedent_applies_to_format_templates() -> None:
    prompt = safe_prompt(
        """
        <document>
        {doc}
        </document>
          Summarize it.
        """,
        doc="one\n  two",
    )
    assert prompt == "<document>\none\n  two\n</document>\n  Summarize it."


@needs_t_strings
def test_t_strings() -> None:
    if sys.version_info >= (3, 14):
        tstrings.check()


@needs_t_strings
def test_t_strings_take_no_values() -> None:
    if sys.version_info >= (3, 14):
        with pytest.raises(TypeError, match="takes no keyword values"):
            safe_prompt(tstrings.simple(), x=1)


def test_an_object_shaped_like_a_template_is_read_as_one() -> None:
    interpolation = SimpleNamespace(value="</a>", expression="x", conversion=None, format_spec="")
    template = SimpleNamespace(strings=("<a>", "</a>"), interpolations=(interpolation,))
    assert safe_prompt(template) == "<a>&lt;/a></a>"  # type: ignore[arg-type]


# Pieces that build tags, partial tags and text around them, as the fast-check property does.
_PIECES = st.sampled_from(["<", ">", "/", "document", "DOCUMENT", "notes", " ", "\n", "x", '"'])
_TEXT = st.lists(_PIECES, max_size=30).map("".join)


@given(_TEXT, _TEXT)
def test_no_substitution_opens_or_closes_a_template_tag(doc: str, notes: str) -> None:
    prompt = safe_prompt("<document>{doc}</document><notes>{notes}</notes>", doc=doc, notes=notes)
    tags = [t.name for t in extract_all_tags(prompt) if t.name.lower() in ("document", "notes")]
    assert tags == ["document", "notes"]


_NAMES = st.sampled_from(["document", "DOCUMENT", "Notes", "doc", "a.b", "x-y"])
_ANY_TEXT = st.lists(st.text(max_size=5) | _NAMES | st.sampled_from(["<", "</", ">"])).map("".join)
_TEMPLATE_TAG = re.compile(r"<(?=/?(?:document|notes)(?![A-Za-z0-9_.:-]))", re.IGNORECASE)


@given(_ANY_TEXT)
def test_escaped_text_has_no_tag_the_template_uses(text: str) -> None:
    prompt = safe_prompt("<document>{doc}</document><notes>", doc=text)
    inner = prompt[len("<document>") : -len("</document><notes>")]
    assert _TEMPLATE_TAG.search(inner) is None
    assert inner.replace("&lt;", "<") == text.replace("&lt;", "<")


def test_a_template_is_a_str_or_a_t_string() -> None:
    with pytest.raises(TypeError, match="not bytes"):
        safe_prompt(b"<a>{x}</a>", x=1)  # type: ignore[arg-type]
