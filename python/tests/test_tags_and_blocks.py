"""extract_tag, extract_all_tags and extract_code_blocks: properties (examples: test_cases)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from llmmend.json import TagOk, extract_all_tags, extract_code_blocks, extract_tag

tagged = st.tuples(
    st.text(), st.sampled_from(["answer", "Answer", "step"]), st.text(), st.text()
).map(lambda t: f"{t[0]}<{t[1]}>{t[2]}</{t[1]}>{t[3]}")

fenced = st.tuples(st.text(), st.sampled_from(["```", "~~~", "````"]), st.text(), st.text()).map(
    lambda t: f"{t[0]}\n{t[1]}js\n{t[2]}\n{t[1]}\n{t[3]}"
)


@settings(max_examples=1000)
@given(st.text() | tagged)
def test_tags_never_raise_and_values_come_from_the_reply(text: str) -> None:
    result = extract_tag(text, "answer")
    assert not isinstance(result, TagOk) or result.value in text
    for tag in extract_all_tags(text):
        assert tag.value in text
        assert tag.start < tag.end
        assert text[tag.start] == "<"
        assert text[tag.end - 1] == ">"


@settings(max_examples=1000)
@given(st.text() | fenced)
def test_code_blocks_never_raise_and_code_comes_from_the_text(text: str) -> None:
    for block in extract_code_blocks(text):
        assert block.code in text[block.start : block.end]
        assert block.start <= block.end


def test_attributes_are_read_only() -> None:
    result = extract_tag('<a k="v">x</a>', "a")
    assert isinstance(result, TagOk)
    assert dict(result.attributes) == {"k": "v"}
    assert not hasattr(result.attributes, "__setitem__")
