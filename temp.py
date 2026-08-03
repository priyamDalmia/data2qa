# """LLM adapter boundary: the only place provider SDKs are imported (lazily).

# Everyting outside this module works with the plain ```LLMRequest``` and ```LLMRespose``` data types and the ```StructuredGenerator``` protocol, so the pipeline is provider-agnostic and can be driven by a ```FakeGenerator``` is tests. Each providers uses its native strucutred output mechanism, and returns a best-..."""

# from __future__ import annotations

# import json
# from collections.abc import Callable
# from dataclasses import dataclass, field
# from typing import Protocol, runtime_checkable

# from data2qa.generation.config import GenerationConfig


# @dataclass
# class LLMRequest:
#     """One structured-output request. ```metadata``` carries grounidng context for logging and fakes; real adpaters ignore it."""

#     system: str
#     prompt: str
#     schema_name: str
#     json_schema: dict
#     max_tokens: int
#     temperature: float
#     seed: int | None = None
#     metadata: dict = field(default_factory=dict)


# @dataclass
# class LLMResponse:
#     raw_text: str
#     payload: dict | None
#     usage: dict | None
#     stop_reason: str
#     # model_revision: str


# @runtime_checkable
# class StructuredGenerator(Protocol):
#     provider: str
#     model: str

#     def generate(self, request: LLMRequest) -> LLMResponse: ...
