Stage 1 — candidate facts.

From the chunk below, list up to {{max_facts}} distinct, self-contained facts that a
maintenance technician might ask about. Each fact must be supported by one or more of the
listed element ids.

Chunk id: {{chunk_id}}
Available element ids: {{element_ids}}

Chunk text:
{{chunk_text}}

Return the facts as structured output. For each fact give:
- chunk_id: {{chunk_id}}
- claim: the fact in one sentence
- element_ids: the supporting ids (a subset of the available ids)
