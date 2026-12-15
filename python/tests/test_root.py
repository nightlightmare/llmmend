"""The lazy root package (ADR 0004)."""

from __future__ import annotations

import importlib

import pytest

import llmmend
import llmmend.json


def test_every_name_resolves_and_is_unique() -> None:
    assert len(llmmend.__all__) == len(set(llmmend.__all__))
    assert sorted(llmmend.__all__) == llmmend.__all__
    for name in llmmend.__all__:
        assert getattr(llmmend, name) is not None


def test_the_root_re_exports_every_module_name() -> None:
    for name in llmmend.json.__all__:
        assert getattr(llmmend, name) is getattr(llmmend.json, name)
    assert set(llmmend.json.__all__) <= set(llmmend.__all__)


def test_dir_lists_all() -> None:
    assert dir(llmmend) == llmmend.__all__


def test_unknown_names_raise_attribute_error() -> None:
    with pytest.raises(AttributeError, match="no attribute 'nope'"):
        _ = llmmend.nope


def test_no_version_attribute() -> None:
    assert not hasattr(importlib.import_module("llmmend"), "__version__")
