"""`model=` infers the value type: checked by mypy and pyright, never run as a test."""

from __future__ import annotations

from typing import Any, Generic, Self, TypeVar, assert_type

from llmmend.json import (
    ExtractResult,
    aextract_json,
    extract_all_json,
    extract_json,
    extract_json_or_raise,
)

T = TypeVar("T")


class User:
    """Shaped like a Pydantic model: `model_validate` is a classmethod returning Self."""

    def __init__(self, name: str) -> None:
        self.name = name

    @classmethod
    def model_validate(
        cls, obj: Any, *, strict: bool | None = None, context: Any | None = None
    ) -> Self:
        return cls(name=str(obj["name"]))


class Adapter(Generic[T]):
    """Shaped like a Pydantic TypeAdapter."""

    def __init__(self, kind: type[T]) -> None:
        self.kind = kind

    def validate_python(self, obj: Any, /, *, strict: bool | None = None) -> T:
        return self.kind(obj)  # type: ignore[call-arg]  # pyright: ignore[reportCallIssue]


def numbers(value: Any) -> list[int]:
    return [int(x) for x in value]


async def checked(value: object) -> dict[str, int]:
    return {"n": len(str(value))}


async def checked_any(value: Any) -> dict[str, int]:
    return dict(value)


def inference() -> None:
    assert_type(extract_json("{}"), ExtractResult[Any])
    assert_type(extract_json("{}", model=User), ExtractResult[User])
    assert_type(extract_json("1", model=Adapter(int)), ExtractResult[int])
    assert_type(extract_json("[]", model=numbers), ExtractResult[list[int]])
    assert_type(extract_json("[]", model=lambda v: str(v)), ExtractResult[str])
    assert_type(extract_json_or_raise("{}", model=User), User)
    assert_type(extract_json_or_raise("{}"), Any)
    assert_type(extract_all_json("[]", model=numbers), list[list[int]])
    assert_type(extract_all_json("[]"), list[Any])


async def async_inference() -> None:
    assert_type(await aextract_json("{}"), ExtractResult[Any])
    assert_type(await aextract_json("{}", model=checked), ExtractResult[dict[str, int]])
    # mypy cannot choose between the async and the sync overload when the validator takes `Any`
    # (both match "because of Any"), so it falls back to Any; pyright infers the type.
    assert_type(await aextract_json("{}", model=checked_any), ExtractResult[dict[str, int]])  # type: ignore[assert-type]
    assert_type(await aextract_json("{}", model=User), ExtractResult[User])
    assert_type(await aextract_json("[]", model=numbers), ExtractResult[list[int]])


def misuse() -> None:
    extract_json("{}", model=42)  # type: ignore[call-overload]  # pyright: ignore[reportCallIssue, reportArgumentType]
    extract_json("{}", pick="middle")  # type: ignore[call-overload]  # pyright: ignore[reportArgumentType]
