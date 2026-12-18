"""The lazy root package (ADR 0004)."""

from __future__ import annotations

import importlib
from types import ModuleType

import pytest

import llmmend
import llmmend.chunk
import llmmend.cost
import llmmend.json
import llmmend.prompt
import llmmend.retry
import llmmend.sse


def test_every_name_resolves_and_is_unique() -> None:
    assert len(llmmend.__all__) == len(set(llmmend.__all__))
    # Sorted as ruff's RUF022 sorts: constants, then classes, then functions.
    kind = {True: 0, False: 1}
    order = sorted(llmmend.__all__, key=lambda n: (kind[n.isupper()] + (not n[0].isupper()), n))
    assert order == llmmend.__all__
    for name in llmmend.__all__:
        assert getattr(llmmend, name) is not None


@pytest.mark.parametrize(
    "module",
    [llmmend.json, llmmend.chunk, llmmend.sse, llmmend.prompt, llmmend.cost, llmmend.retry],
    ids=lambda m: m.__name__,
)
def test_the_root_re_exports_every_module_name(module: ModuleType) -> None:
    for name in module.__all__:
        assert getattr(llmmend, name) is getattr(module, name)
    assert set(module.__all__) <= set(llmmend.__all__)


def test_dir_lists_all() -> None:
    assert dir(llmmend) == sorted(llmmend.__all__)  # dir() sorts


def test_unknown_names_raise_attribute_error() -> None:
    with pytest.raises(AttributeError, match="no attribute 'nope'"):
        _ = llmmend.nope


def test_no_version_attribute() -> None:
    assert not hasattr(importlib.import_module("llmmend"), "__version__")
