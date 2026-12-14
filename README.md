# Permission-aware RAG Q&A over company documents

Question answering over 32 invented documents of "Northwind Labs": structure-aware chunking, hybrid search (ChromaDB + BM25, reciprocal rank fusion), cited answers, role-based access inside retrieval, per-answer traces and an eval gate in CI.

## Setup
    pip install -r requirements.txt
    export LLM_API_KEY=your_cohere_key
    export LLM_BASE_URL=https://api.cohere.ai/compatibility/v1
    export LLM_MODEL=command-a-03-2025
    python rag_pipeline.py ingest

## Ask a question
    python qa_engine.py "What was total Q3 revenue?" finance
    python qa_engine.py "What was total Q3 revenue?" intern

Roles: intern, employee, finance, hr, engineering, legal, it, exec. The trace is saved to `traces/<trace_id>.json`.
Without `LLM_API_KEY`, a simple offline answerer is used for testing only.

## Add documents
Put PDF, DOCX, MD or TXT files in `data/docs/`, add a rule in `data/access_rules.yaml`, then run ingest again.
A document with no rule is visible to `exec` only. Every query rebuilds the index in memory from these files.

## Evals
    python evals/run_evals.py

34 questions: answerable, permission traps and unanswerable. Results go to `evals/results.md`. Thresholds are in `evals/thresholds.yaml`.
CI runs this on every pull request and needs the repository secret `LLM_API_KEY`.

## Results
CI run on 14 December 2026: Cohere `command-a-03-2025`, `BAAI/bge-small-en-v1.5` embeddings, 34 questions.

| Metric | Result | Threshold |
|---|---|---|
| Recall@5 | 1.0 | at least 0.85 |
| MRR | 1.0 | at least 0.70 |
| Answer correctness | 1.0 | at least 0.80 |
| Citation accuracy | 1.0 | at least 0.90 |
| Faithfulness | 1.0 | at least 0.90 |
| Refusal accuracy | 1.0 | at least 0.90 |
| Permission leak rate | 0 | 0 |
| Latency p50 / p95 | 449 ms / 1090 ms | p95 at most 8000 ms |

| Stage | p50 ms | p95 ms |
|---|---|---|
| Semantic search | 27.1 | 33.5 |
| Keyword search | 0.8 | 1.2 |
| Fusion | 0.0 | 0.0 |
| Generation | 415.6 | 1057.5 |

With the access filter removed from semantic search, CI failed: leak rate 0.471, refusal accuracy 0.364.

## How access control works
The role filter is applied inside the Chroma query (`where`) and before BM25 builds its index, so restricted chunks never reach the prompt. The eval leak check reads the rules and source files directly, independent of the index.

## Configuration
On Windows PowerShell use `$env:NAME="value"`. CI uses Cohere. Any OpenAI-compatible provider works through `LLM_BASE_URL` and `LLM_MODEL` (code default: Groq, `openai/gpt-oss-20b`), `EMBED_MODEL` (default `BAAI/bge-small-en-v1.5`).
`EMBEDDER=lsa` is an offline stand-in for machines that cannot download models.

## Assumptions and limits
- "Milestone 1 file tools" were not available, so the loaders in `rag_pipeline.py` are new.
- Pass thresholds other than zero leaks are our own choice.
- The role is trusted as given. A real system would take it from authentication.
- PDF heading detection relies on the font sizes of the generated PDFs; scanned PDFs are not supported.
- Faithfulness is judged by the same model that answers, which can be lenient.
- Latency excludes time spent waiting on API rate limits.
- Documents are short and invented, so scores are optimistic. Reranking was not implemented.