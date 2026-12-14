"""Retrieval experiments used by the notebook (no LLM needed)."""
import json
from pathlib import Path
from rag_pipeline import Index, build_chunks, chunk_fixed, chunk_by_structure

QUESTIONS = [q for q in map(json.loads, (Path(__file__).parent / "questions.jsonl").read_text().splitlines())
             if q["type"] == "answer"]

def evaluate(index, mode="hybrid", k=5):
    """doc recall@k, MRR, and fact@k: every expected fact appears in the top k chunks."""
    recall = rr = fact = 0
    for q in QUESTIONS:
        res = index.search(q["question"], q["role"], k=k, mode=mode)
        ranks = [i for i, r in enumerate(res, 1) if r["doc_id"] in q["expected_docs"]]
        recall += bool(ranks)
        rr += 1 / ranks[0] if ranks else 0
        text = " ".join(r["text"] for r in res if r["doc_id"] in q["expected_docs"]).lower()
        fact += all(f.lower() in text for f in q["facts"])
    n = len(QUESTIONS)
    return {f"recall@{k}": round(recall / n, 3), "mrr": round(rr / n, 3), f"fact@{k}": round(fact / n, 3)}
