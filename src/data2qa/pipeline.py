"""The RAG pipeline: retrieve -> assemble context -> generate.

This is the modality-agnostic orchestration layer. Phase 1 wires a `TextRetriever`
and an `LLMBackend`. Later phases pass a different `Retriever` (image/fusion/joint)
and a multimodal-capable `LLMBackend`; this class does not change.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .data import QAItem


@dataclass
class RAGResult:
    qid: str
    question: str
    response: str


class TextRAGPipeline:
    def __init__(
        self,
        retriever: TextRetriever,
        llm: LLMBackend,
        top_k: int = 5,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ):
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k
        self.temperature = temperature
        self.max_tokens = max_tokens

    def run(self, item: QAItem) -> RAGResult:
        retrieved = self.retriever.retrieve(item.question, self.top_k)
        contexts = [r.text for r in retrieved]
        messages = build_answer_messages(item.question, contexts)
        resp = self.llm.complete(messages, temperature=self.temperature, max_tokens=self.max_tokens)
        return RAGResult(
            qid=item.qid,
            question=item.question,
            response=resp.text,
            retrieved=retrieved,
            usage=resp.usage,
        )
