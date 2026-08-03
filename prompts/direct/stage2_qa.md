Stage 2 — QA construction.

Turn the candidate fact into one schema-valid question-answer pair grounded in the evidence.

Chunk id: {{chunk_id}}
Candidate fact: {{claim}}

Evidence elements (id: text):
{{evidence_text}}

Requirements:
- question: a natural technician question answerable from the evidence.
- answer: concise and fully supported by the evidence.
- qa_type: one of {{qa_types}}.
- direction: one of {{directions}}.
- answer_format: one of {{answer_formats}}.
- hop_count: number of reasoning hops (1 for a direct lookup).
- chunk_id: {{chunk_id}}.
- element_ids: the evidence ids used (a subset of: {{element_ids}}).
- graph_path: leave null unless a multi-hop path applies.

Return only the structured QA.
