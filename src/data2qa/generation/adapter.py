"""LLM adapter boundary: the only place provider SDKs are imported (lazily).

Everything outside this module works with the plain ``LLMRequest`` / ``LLMResponse`` data
types and the ``StructuredGenerator`` protocol, so the pipeline is provider-agnostic and can
be driven by a ``FakeGenerator`` in tests (DESIGN.md: "keep method-specific libraries behind
adapters"). Each provider uses its native structured-output mechanism (Anthropic tool-use,
OpenAI JSON-schema response format) and returns a best-effort-parsed payload; the pipeline
validates that payload against the stage schema. API keys come from the environment and are
never placed in a request, response, or log.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from data2qa.generation.config import GenerationConfig


@dataclass
class LLMRequest:
    """One structured-output request. ``metadata`` carries grounding context for logging and
    fakes; real adapters ignore it."""

    system: str
    prompt: str
    schema_name: str
    json_schema: dict
    max_tokens: int
    temperature: float
    seed: int | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class LLMResponse:
    raw_text: str
    payload: dict | None
    usage: dict
    stop_reason: str | None
    model_revision: str


@runtime_checkable
class StructuredGenerator(Protocol):
    provider: str
    model: str

    def generate(self, request: LLMRequest) -> LLMResponse: ...


def _loads(text: str) -> dict | None:
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    return value if isinstance(value, dict) else None


class AnthropicGenerator:
    """Concrete generator backed by the Anthropic Messages API (tool-use)."""

    provider = "anthropic"

    def __init__(self, model: str) -> None:
        self.model = model

    def generate(self, request: LLMRequest) -> LLMResponse:
        import anthropic  # lazy: only needed for a real run

        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
        response = client.messages.create(
            model=self.model,
            max_tokens=request.max_tokens,
            temperature=request.temperature,
            system=request.system,
            tools=[
                {
                    "name": request.schema_name,
                    "description": "Return the structured result for this request.",
                    "input_schema": request.json_schema,
                }
            ],
            tool_choice={"type": "tool", "name": request.schema_name},
            messages=[{"role": "user", "content": request.prompt}],
        )

        payload: dict | None = None
        raw = ""
        for block in response.content:
            if block.type == "tool_use":
                payload = dict(block.input) if isinstance(block.input, dict) else None
                raw = json.dumps(block.input, ensure_ascii=False)
            elif block.type == "text":
                raw += block.text
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        return LLMResponse(raw, payload, usage, response.stop_reason, response.model)


class OpenAIGenerator:
    """Concrete generator backed by the OpenAI Chat Completions API (JSON-schema output)."""

    provider = "openai"

    def __init__(self, model: str) -> None:
        self.model = model

    def generate(self, request: LLMRequest) -> LLMResponse:
        import openai  # lazy: only needed for a real run

        client = openai.OpenAI()  # reads OPENAI_API_KEY from the environment
        response = client.chat.completions.create(
            model=self.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            seed=request.seed,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": request.schema_name, "schema": request.json_schema},
            },
            messages=[
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
        )
        choice = response.choices[0]
        text = choice.message.content or ""
        usage = {
            "input_tokens": getattr(response.usage, "prompt_tokens", 0),
            "output_tokens": getattr(response.usage, "completion_tokens", 0),
        }
        return LLMResponse(text, _loads(text), usage, choice.finish_reason, response.model)


class FakeGenerator:
    """A deterministic, offline generator for tests. ``responder`` maps a request to the
    structured payload dict (or ``None`` to simulate a malformed response)."""

    provider = "fake"

    def __init__(
        self, responder: Callable[[LLMRequest], dict | None], model: str = "fake-model-1"
    ) -> None:
        self.model = model
        self._responder = responder

    def generate(self, request: LLMRequest) -> LLMResponse:
        payload = self._responder(request)
        raw = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
        return LLMResponse(
            raw_text=raw,
            payload=payload,
            usage={"input_tokens": 10, "output_tokens": 5},
            stop_reason="stop",
            model_revision=self.model,
        )


def build_generator(config: GenerationConfig) -> StructuredGenerator:
    """Construct the concrete generator selected by ``config.provider``."""
    model = config.resolved_model()
    if config.provider == "anthropic":
        return AnthropicGenerator(model)
    if config.provider == "openai":
        return OpenAIGenerator(model)
    raise ValueError(f"unknown provider {config.provider!r}")
