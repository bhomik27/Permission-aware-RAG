# Learning guide: permission-aware RAG

One section per stage. Read the concept, run the commands, then answer the questions without looking.

## The big picture
RAG (retrieval-augmented generation) = find relevant text first, then have a language model answer using only that text.

    documents -> load -> chunk -> embed + index          (done once, at ingestion)
    question + role -> filter by access -> search -> prompt model -> cited answer   (every request)

| Stage | Topic | Status |
|---|---|---|
| 1 | Documents and loading | Done |
| 2 | Chunking | Done |
| 3 | Embeddings and vector database | Done |
| 4 | Hybrid search | Done |
| 5 | Access control | Done |
| 6 | Cited answers and refusals | Done |
| 7 | Tracing | Done |
| 8 | Evals and CI | Done |

---

## Stage 1: Documents and loading

### The problem
The model can only use what we extract from the files. Text that is jumbled or has lost its headings here cannot be repaired later.

| Format | What it stores | Difficulty |
|---|---|---|
| Markdown | Plain text with `#` and `\|` markers | Easy |
| DOCX | Paragraphs tagged with styles such as "Heading 2" | Easy, but tables need reading in order |
| PDF | Characters at x/y positions | Hard: headings and tables must be inferred |

### The idea: one common shape
Every loader returns a list of `Block(kind, text, level)`, where kind is heading, paragraph or table. Later stages never care what the file type was. It is like a DRF serializer or a Pydantic model: many inputs, one schema.

### The dataset
`scripts/make_dataset.py` creates 32 invented documents for "Northwind Labs" across Finance, HR, Engineering, Legal and IT, plus `data/access_rules.yaml`.

`misc_reorg_draft` deliberately has no access rule. In stage 5 it must default to the most restricted setting. This is called **fail closed**: forgetting a rule hides a document instead of exposing it.

### Code walkthrough (`rag_pipeline.py`)
- `load_text`: splits on blank lines. `#` count gives the heading level.
- `load_docx`: `iter_inner_content()` returns paragraphs and tables in page order. Reading `document.paragraphs` alone would silently drop every table.
- `load_pdf`: larger font means heading. Tables are extracted separately and removed from the page text, so cells don't appear twice. Lines with a small vertical gap are joined into one paragraph.
- `load_document`: picks the loader by file extension (a simple registry, `LOADERS`).

### Run it
    pip install -r requirements.txt
    python scripts/make_dataset.py
    python rag_pipeline.py data/docs/hr_travel_policy.pdf

Expected: `32 documents, 31 with declared rules`, then blocks starting `[heading L1] Travel and Expense Policy`, with the lodging table as one `[table]` block.

### Limits (good to say in an interview)
- The PDF font sizes (18, 14, 12) match the PDFs we generate. Real PDFs need their sizes analysed first.
- Scanned PDFs contain images, not text, and would need OCR.
- A table split across two PDF pages would become two tables.
- The Markdown loader expects a blank line around tables and does not handle `#` inside code blocks.

### Common errors
- `ModuleNotFoundError: docx`: install `python-docx`, not `docx`.
- `FileNotFoundError` on `data/docs`: run the dataset script first, from the project folder.

### Check yourself
1. Why is PDF harder to load than DOCX?
2. What would happen to the lodging limits if tables were flattened into plain text?
3. Why should a document with no access rule be restricted rather than public?

<details><summary>Answers</summary>

1. PDF stores character positions, not structure, so headings and tables must be guessed.
2. Cells run together ("Tier 1 $220 Tier 2 $160") and can lose their column headers, so the model may pair the wrong values.
3. A mistake then causes a missing answer, which gets reported and fixed. The opposite mistake causes a silent data leak.
</details>

---

## Stage 2: Chunking (`chunk_by_structure`)
**Problem.** We search small pieces, not whole files. Cut badly and a table loses its header.
**How.** Keep a stack of headings. Each section becomes one chunk (split between paragraphs past 800 characters), tables are never cut, and the heading path (`Travel and Expense Policy > Meals`) is embedded with the text.
**Trade-off.** `chunk_fixed` is the baseline. On our short documents the scores are close; the gain is mainly clean citations.
**Ask yourself.** Why put the heading path into the embedded text? *("Nightly limit" alone does not say it is about travel.)*

## Stage 3: Embeddings and vector database (`Embedder`, `Index`)
**Concept.** An embedding is a list of numbers for a text; similar meanings give nearby lists. `bge-small-en-v1.5` produces them. ChromaDB stores them with metadata and returns the nearest by cosine distance. Think of it as a database ordered by similarity, with a `WHERE` clause.
**Note.** `EMBEDDER=lsa` is a word-statistics stand-in for offline testing, not a real embedding model.
**Ask yourself.** Why must documents and questions use the same model? *(Different models give unrelated number spaces.)*

## Stage 4: Hybrid search (`search`)
**Concept.** BM25 scores exact word matches, weighting rare words more: good for codes like SEV1 or GPL. Embeddings match meaning: "work from home" finds "remote work".
**Fusion.** Their scores are on different scales, so we use ranks: score = sum of 1 / (60 + rank). A chunk ranked well by both wins.
**Failure we fixed.** Without stopword removal and plural trimming, keyword recall@5 was 0.957; with it, 1.0 (offline run). See `tokenize`.
**Ask yourself.** Why not just add the two scores? *(Cosine is at most 1, BM25 is unbounded, so BM25 would dominate.)*

## Stage 5: Access control (`access_metadata`, `semantic`, `keyword`)
**Rule.** Filter before retrieval results exist, not after the answer. A model cannot leak what it never received.
**How.** Each chunk has boolean fields `role_intern`, `role_finance`, ... Chroma filters on them; BM25 is built only from allowed chunks. No rule means `exec` only.
**Ask yourself.** What is wrong with asking the model to hide secrets? *(Prompts can be bypassed; the data is already in the context.)*
**Limit.** The caller supplies the role. Production would read it from the login, like `request.user` in Django.

## Stage 6: Cited answers and refusals (`qa_engine.py`)
**How.** Sources are numbered in the prompt. The model must cite each sentence or reply `NOT_ENOUGH`. `parse_answer` checks this in code: any uncited sentence or invented number becomes a refusal.
**Why check in code.** A prompt is a request; code is a guarantee about format. It does not prove the claim is true, which is what faithfulness evals are for.
**Same refusal for "forbidden" and "unknown"**, so nobody learns a restricted document exists.

## Stage 7: Tracing
Each call writes `traces/<id>.json`: role, filter, chunks and scores, prompt, raw output, latency per stage.
**Debugging order:** was the right chunk retrieved? If not, fix search. If yes, was it in the prompt and the answer still wrong? Fix the prompt or model.

## Stage 8: Evals and CI
| Metric | Meaning |
|---|---|
| recall@5 / MRR | right document found / how high |
| answer correctness | expected fact is in the answer |
| citation accuracy | cited documents are the expected ones |
| faithfulness | cited text supports the answer (judged by a model) |
| refusal accuracy | traps and unknowns are refused |
| leak rate | restricted text reached retrieval, prompt, answer or citations; must be 0 |
| p50 / p95 | typical / slow-case latency |

`run_evals.py` exits with code 1 on any miss, and GitHub Actions marks the pull request red.
**Ask yourself.** Why measure retrieval and answers separately? *(It tells you which half broke.)*

## Commands
    pip install -r requirements.txt
    python rag_pipeline.py ingest
    python rag_pipeline.py search "meal limit" employee
    python qa_engine.py "What was total Q3 revenue?" finance
    python evals/run_evals.py
**Errors.** `401`: wrong or missing key. `429`: rate limit; the code waits and retries. `model not found`: set `LLM_MODEL` to a current model.
