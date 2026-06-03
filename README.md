# data2qa

A **minimal, reproducible** pipeline that turns domain PDFs into a chunked corpus and runs retrieval-augmented QA over it.

1. Pipeline 1  - 

```
PDFs  →  extract  →  corpus  →  chunk  →  QA over chunks
                                            ↑
                        every answer records the chunk_ids it used  ──►  future benchmark items
```

2. Pipeline 2 - 

```
images →  summarize  →  QA over summary 
```


## 1. Quickstart

```bash
# 1. Environment (uv is fast and gives a lockfile; venv+pip works too)
uv sync

# check the dvc.yaml 
# 2. Run the whole pipeline reproducibly
dvc repro


```