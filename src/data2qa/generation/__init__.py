"""Method A: direct LLM QA generation behind provider adapters (DESIGN.md §6).

Importing this package pulls in no provider SDK; ``anthropic`` and ``openai`` are imported
lazily inside their adapters (see :mod:`data2qa.generation.adapter`).
"""
