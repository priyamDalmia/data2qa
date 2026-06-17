"""Provider-agnostic LLM / VLM access.

One `chat()` entry point used by both the text-QA stage and the figure-QA
(vision) stage, so swapping providers is a config change, not a code change.

Supported providers (set in params.yaml -> provider.name):
  * openai      — OpenAI directly (keys look like sk-proj-...)


openai and openrouter share the OpenAI SDK and differ only by base_url, so the
same key/code reaches OpenAI's own models or, via OpenRouter, models from many
providers (use org-prefixed names there, e.g. "openai/gpt-4o").

Vision: pass `image=(media_type, base64_str)`. Both gpt-4o-class and Claude
models accept images; the per-provider message shape is handled here.
"""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

_log = logging.getLogger(__name__)

from .config import Config


@dataclass
class LLMMessage:
    role: str  # "system" | "user" | "assistant"
    content: str
    images: list[str] = field(default_factory=list)  # paths or data URLs (Phase 2)


@dataclass
class LLMResponse:
    text: str
    usage: dict[str, Any] | None = None
    raw: Any = None


class LLMBackend(ABC):
    @abstractmethod
    def complete(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> LLMResponse: ...


def _client(cfg: Config):
    """Return (kind, client) where kind is 'openai' or 'anthropic'."""
    p = cfg.provider
    if p.name in ("openai", "openrouter"):
        from openai import OpenAI

        base_url = p.base_url or (
            "https://openrouter.ai/api/v1" if p.name == "openrouter" else None
        )
        return "openai", OpenAI(api_key=os.environ[p.api_key_env], base_url=base_url)

    raise ValueError(f"Unknown provider: {p.name}")


def chat(
    cfg: Config,
    *,
    model: str,
    prompt: str,
    image: tuple[str, str] | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.0,
    force_json: bool = False,
) -> str:
    """Single-turn completion that optionally includes one image. Returns text."""
    kind, client = _client(cfg)

    if kind == "openai":
        content: list[dict] = [{"type": "text", "text": prompt}]
        if image is not None:
            media, b64 = image
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{media};base64,{b64}"},
                }
            )
        kwargs = dict(
            model=model,
            messages=[{"role": "user", "content": content}],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        # Note: OpenAI reasoning models (o-series / gpt-5) use
        # `max_completion_tokens` and reject custom temperature — adjust if you
        # switch the default model to one of those.
        if force_json:
            kwargs["response_format"] = {"type": "json_object"}
        resp = client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""

    # anthropic
    if image is not None:
        media, b64 = image
        content = [
            {
                "type": "image",
                "source": {"type": "base64", "media_type": media, "data": b64},
            },
            {"type": "text", "text": prompt},
        ]
    else:
        content = [{"type": "text", "text": prompt}]
    msg = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        messages=[{"role": "user", "content": content}],
    )
    return "".join(b.text for b in msg.content if b.type == "text").strip()
