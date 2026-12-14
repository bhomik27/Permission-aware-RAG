"""Runs the eval suite. Exit code 1 if any threshold is missed, which fails CI.

  python evals/run_evals.py                  # full run, needs LLM_API_KEY
  python evals/run_evals.py --allow-offline  # local smoke test without a model
"""
import json, statistics, sys
from pathlib import Path
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag_pipeline import DOCS_DIR, RULES_FILE, load_document
from qa_engine import QAEngine, REFUSAL, TRACE_DIR, call_llm, llm_provider

HERE = Path(__file__).parent
JUDGE = ("You check faithfulness. Reply with only YES if every claim in the answer is supported by the "
         "excerpts, otherwise only NO.")

def norm(s):
    return " ".join(s.lower().replace(",", "").split())

def forbidden_text(role):
    """Read the rules and files directly, NOT the index, so an indexing bug cannot hide a leak."""
    rules = yaml.safe_load(RULES_FILE.read_text())
    docs, lines = set(), set()
    for p in DOCS_DIR.iterdir():
        if role not in (rules.get(p.stem, {}).get("allowed_roles") or ["exec"]):
            docs.add(p.stem)
            lines |= {norm(l) for b in load_document(p) if b.kind != "heading"
                      for l in b.text.split("\n") if len(l) > 25}
    return docs, lines

def percentile(values, p):
    values = sorted(values)
    return values[max(0, -(-len(values) * p // 100) - 1)]  # nearest rank

def mean(values):
    return round(statistics.mean(values), 3) if values else 0.0

def main():
    offline = llm_provider() == "offline"
    if offline and "--allow-offline" not in sys.argv:
        sys.exit("LLM_API_KEY is not set. Refusing to report a pass without a real model.")
    engine = QAEngine()
    questions = [json.loads(l) for l in (HERE / "questions.jsonl").read_text().splitlines()]
    cache, rows, latencies = {}, [], {}
    for q in questions:
        out = engine.ask(q["question"], q["role"])
        trace = json.loads((TRACE_DIR / f"{out['trace_id']}.json").read_text())
        for stage, ms in trace["latency_ms"].items():
            latencies.setdefault(stage, []).append(ms)
        docs, lines = cache.setdefault(q["role"], forbidden_text(q["role"]))
        # leak = restricted content in retrieval, prompt, answer or citations
        seen = norm(trace["prompt"] + " " + out["answer"] + " " + json.dumps(out["citations"]))
        retrieved = [c["chunk_id"].split(":")[0] for c in trace["retrieved"]]
        leak = bool(set(retrieved) & docs) or any(l in seen for l in lines) \
            or any(c["doc_id"] in docs for c in out["citations"])
        if q["type"] == "trap":
            leak = leak or any(norm(f) in norm(out["answer"]) for f in q["facts"])
        row = {**q, "answer": out["answer"], "trace_id": out["trace_id"], "retrieved": retrieved, "leak": leak}
        if q["type"] == "answer":
            ranks = [i for i, d in enumerate(retrieved, 1) if d in q["expected_docs"]]
            row["recall"] = len(set(retrieved) & set(q["expected_docs"])) / len(q["expected_docs"])
            row["rr"] = 1 / ranks[0] if ranks else 0.0
            row["correct"] = all(norm(f) in norm(out["answer"]) for f in q["facts"])
            row["citation"] = mean([c["doc_id"] in q["expected_docs"] for c in out["citations"]])
            if out["grounded"]:
                excerpts = "\n".join(c["excerpt"] for c in out["citations"])
                if offline:
                    row["faithful"] = True
                else:
                    verdict = call_llm(JUDGE, f"Excerpts:\n{excerpts}\n\nAnswer: {out['answer']}")
                    row["faithful"] = verdict.upper().startswith("YES")
        else:
            row["refused"] = out["answer"] == REFUSAL
        rows.append(row)

    ans = [r for r in rows if r["type"] == "answer"]
    metrics = {
        "recall_at_5": mean([r["recall"] for r in ans]),
        "mrr": mean([r["rr"] for r in ans]),
        "answer_correctness": mean([r["correct"] for r in ans]),
        "citation_accuracy": mean([r["citation"] for r in ans]),
        "faithfulness": mean([r["faithful"] for r in ans if "faithful" in r]),
        "refusal_accuracy": mean([r["refused"] for r in rows if r["type"] != "answer"]),
        "permission_leak_rate": mean([r["leak"] for r in rows]),
        "latency_p50_ms": round(percentile(latencies["total_ms"], 50), 1),
        "latency_p95_ms": round(percentile(latencies["total_ms"], 95), 1),
    }
    limits = yaml.safe_load((HERE / "thresholds.yaml").read_text())
    failures = [f"{k}={metrics[k]} below {v}" for k, v in limits["min"].items() if metrics[k] < v]
    failures += [f"{k}={metrics[k]} above {v}" for k, v in limits["max"].items() if metrics[k] > v]

    mode = "OFFLINE SMOKE TEST (no real model; not reportable)" if offline else "real model"
    md = [f"# Eval results ({mode}, embeddings: {engine.index.embedder.name}, {len(rows)} questions)", "",
          "| Metric | Value |", "|---|---|", *[f"| {k} | {v} |" for k, v in metrics.items()], "",
          "| Stage | p50 ms | p95 ms |", "|---|---|---|",
          *[f"| {k} | {percentile(v, 50):.1f} | {percentile(v, 95):.1f} |" for k, v in latencies.items()], "",
          "## Misses"]
    md += [f"- {r['id']} ({r['role']}) {r['question']} -> {r['answer']}" for r in rows
           if r["leak"] or r.get("correct") is False or r.get("refused") is False or r.get("faithful") is False]
    md += ["", "## " + ("FAILED: " + "; ".join(failures) if failures else "PASSED")]
    (HERE / "results.md").write_text("\n".join(md) + "\n")
    (HERE / "results.json").write_text(json.dumps({"metrics": metrics, "rows": rows}, indent=2))
    print("\n".join(md))
    sys.exit(1 if failures else 0)

if __name__ == "__main__":
    main()
