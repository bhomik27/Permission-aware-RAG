# Demo video (3-4 minutes)

Prepare: ingest done, API key set, a finished green CI run, and the failed pull request from step 3 already run.

**0:00 Intro (20s).** "A Q&A system over company documents that cites sources and enforces permissions."

**0:20 Same question, two roles (60s).**

    python qa_engine.py "What was total Q3 revenue?" intern
    python qa_engine.py "What was total Q3 revenue?" finance
(The role name for a finance manager is `finance`.) Say: "The intern's search never sees the finance report, and the refusal does not hint that it exists."

**1:20 Citation and trace (60s).** Open `traces/<trace_id>.json` from the finance answer. Point at the access filter, retrieved chunks and scores, prompt, citation and latency per stage.

**2:20 CI catches a regression (60s).** Before recording, on a new branch, edit `rag_pipeline.py`: in `semantic()`, delete `,` and `where={f"role_{role}": True}`. Open a pull request. Show the red check and the non-zero permission_leak_rate.

**3:20 Metrics (30s).** Show the table on the Actions run page.
