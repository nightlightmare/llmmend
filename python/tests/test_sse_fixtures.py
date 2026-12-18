"""Every recorded and synthetic SSE stream against its snapshot, through both twins (ADR 0005)."""

from __future__ import annotations

import pytest
from fixtures import SNAPSHOTS, SSE, same, sse_fixtures, sse_providers, sse_snapshot
from hypothesis import given, settings
from hypothesis import strategies as st
from sse_support import aiterate, alist, check_invariants, split_at

from llmmend.sse import Provider, astream_llm, stream_llm, to_wire

FIXTURES = sse_fixtures()
IDS = [name for name, _, _ in FIXTURES]


def test_providers_json_names_every_fixture_directory() -> None:
    folders = {p.name for p in SSE.iterdir() if p.is_dir()}
    assert set(sse_providers()) == folders
    snapshots = {f"{p.parent.name}/{p.stem}" for p in SNAPSHOTS.glob("*/*.json")}
    assert set(IDS) == snapshots


@pytest.mark.parametrize(("name", "provider", "data"), FIXTURES, ids=IDS)
def test_stream_llm_matches_the_snapshot(name: str, provider: Provider, data: bytes) -> None:
    events = list(stream_llm([data], provider=provider))
    assert same(to_wire(events), sse_snapshot(name))
    check_invariants(events)


@pytest.mark.parametrize(("name", "provider", "data"), FIXTURES, ids=IDS)
def test_astream_llm_matches_the_snapshot(name: str, provider: Provider, data: bytes) -> None:
    events = alist(astream_llm(aiterate([data]), provider=provider))
    assert same(to_wire(events), sse_snapshot(name))
    check_invariants(events)


@pytest.mark.parametrize(("name", "provider", "data"), FIXTURES, ids=IDS)
def test_auto_gives_the_same_events(name: str, provider: Provider, data: bytes) -> None:
    explicit = list(stream_llm([data], provider=provider))
    assert list(stream_llm([data])) == explicit
    assert alist(astream_llm(aiterate([data]), provider="auto")) == explicit


@pytest.mark.parametrize(("name", "provider", "data"), FIXTURES, ids=IDS)
@settings(max_examples=15)
@given(cuts=st.lists(st.integers(min_value=0), max_size=12))
def test_any_split_gives_the_same_events(
    name: str, provider: Provider, data: bytes, cuts: list[int]
) -> None:
    whole = list(stream_llm([data], provider=provider))
    pieces = split_at(data, cuts)
    assert list(stream_llm(pieces, provider=provider)) == whole
    assert alist(astream_llm(aiterate(pieces), provider=provider)) == whole


@pytest.mark.parametrize(("name", "provider", "data"), FIXTURES[:3], ids=IDS[:3])
def test_byte_at_a_time_and_str_chunks(name: str, provider: Provider, data: bytes) -> None:
    whole = list(stream_llm([data], provider=provider))
    assert list(stream_llm([data[i : i + 1] for i in range(len(data))], provider=provider)) == whole
    text = data.decode()
    assert list(stream_llm(list(text), provider=provider)) == whole
    assert list(stream_llm(text, provider=provider)) == whole
