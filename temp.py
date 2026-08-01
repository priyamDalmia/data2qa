#    cd /Users/dalmia/Developer/data2qa
#    uv run python -c "
#    import json
#    from pathlib import Path
#    from data2qa.chunking.models import corpus_chunk_json_schema
#    Path('schemas').mkdir(exist_ok=True)
#    Path('schemas/corpus_chunk.schema.json').write_text(
#        json.dumps(corpus_chunk_json_schema(), indent=2, ensure_ascii=False, sort_keys=True) + '\n',
#        encoding='utf-8',
#    )
#    print('wrote schemas/corpus_chunk.schema.json')
#    "
#    Generate committed CorpusChunk schema

#  This command requires approval
