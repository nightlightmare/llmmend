"""The built-in Provider adapters, by name (ADR 0001)."""

from __future__ import annotations

from types import MappingProxyType

from llmmend._errors import LlmmendError
from llmmend.sse._events import Provider, ProviderAdapter
from llmmend.sse.providers._anthropic import anthropic
from llmmend.sse.providers._auto import auto
from llmmend.sse.providers._gemini import gemini
from llmmend.sse.providers._openai import openai
from llmmend.sse.providers._openai_responses import openai_responses

PROVIDERS: MappingProxyType[str, ProviderAdapter] = MappingProxyType(
    {
        "anthropic": anthropic,
        "openai": openai,
        "gemini": gemini,
        "openai-responses": openai_responses,
        "auto": auto,
    }
)


def resolve(provider: Provider) -> ProviderAdapter:
    """The adapter for a Provider name or a custom adapter.

    Raises `LlmmendError("unknown_provider")` for an unknown name and `TypeError` for anything
    that is neither a name nor an adapter.
    """
    if isinstance(provider, str):
        adapter = PROVIDERS.get(provider)
        if adapter is None:
            raise LlmmendError("unknown_provider", f"Unknown provider: {provider}")
        return adapter
    if not callable(getattr(provider, "create", None)):
        raise TypeError(
            "provider must be a Provider name or an adapter with create(), "
            f"not {type(provider).__name__}"
        )
    return provider
