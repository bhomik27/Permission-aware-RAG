# Permission-aware RAG Q&A over company documents

Question answering over 32 invented documents of "Northwind Labs": structure-aware chunking, hybrid search (ChromaDB + BM25, reciprocal rank fusion), cited answers, role-based access inside retrieval, per-answer traces and an eval gate in CI.

## Setup
    pip install -r requirements.txt
    export LLM_API_KEY=your_groq_key        # Windows PowerShell: $env:LLM_API_KEY="your_groq_key"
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

## How access control works
The role filter is applied inside the Chroma query (`where`) and before BM25 builds its index, so restricted chunks never reach the prompt. The eval leak check reads the rules and source files directly, independent of the index.

## Configuration
`LLM_BASE_URL`, `LLM_MODEL` (default `openai/gpt-oss-20b`), `EMBED_MODEL` (default `BAAI/bge-small-en-v1.5`).
`EMBEDDER=lsa` is an offline stand-in for machines that cannot download models.

## Assumptions and limits
- "Milestone 1 file tools" were not available, so the loaders in `rag_pipeline.py` are new.
- Pass thresholds other than zero leaks are our own choice.
- The role is trusted as given. A real system would take it from authentication.
- PDF heading detection relies on the font sizes of the generated PDFs; scanned PDFs are not supported.
- Faithfulness is judged by the same model that answers, which can be lenient.
- Latency excludes time spent waiting on API rate limits.
- Documents are short and invented, so scores are optimistic. Reranking was not implemented.
