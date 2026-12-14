"""RAG pipeline: load -> chunk -> embed + index -> permission-filtered hybrid search.

  python rag_pipeline.py ingest
  python rag_pipeline.py search "meal limit" employee


Every loader returns the same shape: a list of Block(kind, text, level)."""
import json, os, re, sys, time
from dataclasses import dataclass
from pathlib import Path
import chromadb, docx, pdfplumber, yaml
from rank_bm25 import BM25Okapi
from docx.table import Table as DocxTable

@dataclass
class Block:
    kind: str       # "heading" | "paragraph" | "table"
    text: str
    level: int = 0  # heading depth: 1 = document title, 2 = section ...

def table_to_text(rows):
    rows = [[(c or "").strip() for c in r] for r in rows]
    lines = ["| " + " | ".join(r) + " |" for r in rows]
    lines.insert(1, "|" + "---|" * len(rows[0]))
    return "\n".join(lines)

def load_text(path):
    """Markdown / TXT: blank lines separate blocks, '#' marks headings, '|' marks tables."""
    blocks = []
    for part in re.split(r"\n\s*\n", path.read_text(encoding="utf-8")):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"(#{1,6})\s+(.*)", part.split("\n")[0])
        if m:
            blocks.append(Block("heading", m.group(2), len(m.group(1))))
            part = "\n".join(part.split("\n")[1:]).strip()
            if not part:
                continue
        blocks.append(Block("table" if part.startswith("|") else "paragraph", part))
    return blocks

def load_docx(path):
    """DOCX records styles, so headings are explicit. Keeps tables in reading order."""
    blocks = []
    for item in docx.Document(path).iter_inner_content():
        if isinstance(item, DocxTable):
            blocks.append(Block("table", table_to_text([[c.text for c in r.cells] for r in item.rows])))
        elif item.text.strip():
            style = item.style.name
            if style.startswith("Heading"):
                blocks.append(Block("heading", item.text.strip(), int(style.split()[-1])))
            else:
                blocks.append(Block("paragraph", item.text.strip()))
    return blocks

def load_pdf(path, body_size=10.0):
    """PDF has no headings, only positioned characters. We infer them from font size,
    and pull tables out separately so their cells are not flattened into prose."""
    heading_levels = {18: 1, 14: 2, 12: 3}  # sizes used by our PDFs
    blocks = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            tables = page.find_tables()
            def outside(obj, boxes=[t.bbox for t in tables]):
                return not any(b[1] <= obj["top"] <= b[3] and b[0] <= obj["x0"] <= b[2] for b in boxes)
            items = [(t.bbox[1], Block("table", table_to_text(t.extract()))) for t in tables]
            prev_bottom = None
            for line in page.filter(outside).extract_text_lines():
                size = round(line["chars"][0]["size"])
                if size > body_size:
                    items.append((line["top"], Block("heading", line["text"], heading_levels.get(size, 3))))
                    prev_bottom = None
                elif prev_bottom is not None and line["top"] - prev_bottom < 5:
                    items[-1][1].text += " " + line["text"]   # wrapped line, same paragraph
                    prev_bottom = line["bottom"]
                else:
                    items.append((line["top"], Block("paragraph", line["text"])))
                    prev_bottom = line["bottom"]
            blocks += [b for _, b in sorted(items, key=lambda x: x[0])]
    return blocks

LOADERS = {".md": load_text, ".txt": load_text, ".docx": load_docx, ".pdf": load_pdf}

def load_document(path):
    path = Path(path)
    if path.suffix.lower() not in LOADERS:
        raise ValueError(f"Unsupported file type: {path.name}")
    return LOADERS[path.suffix.lower()](path)

# ---------------------------------------------------------------- chunking
ROOT = Path(__file__).resolve().parent
DOCS_DIR, RULES_FILE, INDEX_DIR = ROOT / "data" / "docs", ROOT / "data" / "access_rules.yaml", ROOT / "index"
ROLES = ["intern", "employee", "finance", "hr", "engineering", "legal", "it", "exec"]
TOP_K = 5
MAX_CHARS = 800

def chunk_by_structure(blocks, max_chars=MAX_CHARS):
    """One chunk per section. Tables are never split. Each chunk carries its heading path."""
    chunks, path, buf = [], [], []
    def flush():
        if buf:
            chunks.append({"heading_path": " > ".join(h for _, h in path), "text": "\n".join(buf)})
            buf.clear()
    for b in blocks:
        if b.kind == "heading":
            flush()
            path[:] = [(l, h) for l, h in path if l < b.level] + [(b.level, b.text)]
        else:
            if buf and len("\n".join(buf)) + len(b.text) > max_chars:
                flush()
            buf.append(b.text)
    flush()
    return chunks

def chunk_fixed(blocks, size=200):
    """Baseline for the notebook: cut every `size` characters, ignoring structure."""
    text = "\n".join(b.text for b in blocks)
    title = blocks[0].text
    return [{"heading_path": title, "text": text[i:i + size]} for i in range(0, len(text), size)]

# ---------------------------------------------------------------- metadata and access
def access_metadata(doc_id, rules, title):
    """Fail closed: a document with no (or empty) rule is readable by exec only."""
    rule = rules.get(doc_id) or {}
    roles = rule.get("allowed_roles") or ["exec"]
    meta = {"doc_id": doc_id, "title": rule.get("title", title),
            "department": rule.get("department", "Unknown"),
            "sensitivity": rule.get("sensitivity", "restricted"),
            "allowed_roles": ",".join(roles), "last_updated": str(rule.get("last_updated", "unknown"))}
    meta.update({f"role_{r}": r in roles for r in ROLES})  # booleans the vector DB can filter on
    return meta

def build_chunks(chunker=chunk_by_structure, docs_dir=DOCS_DIR):
    rules = yaml.safe_load(RULES_FILE.read_text()) or {}
    out = []
    for path in sorted(Path(docs_dir).iterdir()):
        if path.suffix.lower() not in LOADERS:
            continue
        blocks = load_document(path)
        meta = access_metadata(path.stem, rules, blocks[0].text)
        for n, c in enumerate(chunker(blocks)):
            out.append({**meta, "chunk_id": f"{path.stem}:{n}", **c})
    return out

# ---------------------------------------------------------------- embeddings
class Embedder:
    """EMBEDDER=hf (default, real model) or lsa (tiny offline stand-in for testing only)."""
    def __init__(self, corpus):
        self.kind = os.getenv("EMBEDDER", "hf")
        if self.kind == "hf":
            from sentence_transformers import SentenceTransformer
            self.name = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
            self.model = SentenceTransformer(self.name)
        elif self.kind == "lsa":
            from sklearn.decomposition import TruncatedSVD
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.name = "lsa-offline-stand-in"
            self.vec = TfidfVectorizer(stop_words="english", sublinear_tf=True)
            self.svd = TruncatedSVD(min(64, len(corpus) - 1), random_state=0)
            self.svd.fit(self.vec.fit_transform(corpus))
        else:
            raise ValueError(f"Unknown EMBEDDER {self.kind}")

    def embed(self, texts, query=False):
        if self.kind == "hf":
            prefix = "Represent this sentence for searching relevant passages: " if query and "bge" in self.name else ""
            return self.model.encode([prefix + t for t in texts], normalize_embeddings=True).tolist()
        from sklearn.preprocessing import normalize
        return normalize(self.svd.transform(self.vec.transform(texts))).tolist()

# ---------------------------------------------------------------- keyword tokenizer
STOPWORDS = set("a an the is are was were be of to in on for and or do does i we my our how what when who which "
                "can must much many long with by at it this that there".split())

def tokenize(text, clean=True):
    words = re.findall(r"[a-z0-9]+", text.lower())
    if not clean:
        return words
    # drop filler words and crude plural "s" so "meals" matches "meal"
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if w not in STOPWORDS]

# ---------------------------------------------------------------- index and hybrid search
def searchable(c):
    return c["heading_path"] + "\n" + c["text"]

class Index:
    def __init__(self, chunks=None, persist=False, name="chunks", clean_tokens=True):
        self.chunks = {c["chunk_id"]: c for c in (chunks or build_chunks())}
        corpus = [searchable(c) for c in self.chunks.values()]
        self.embedder = Embedder(corpus)
        self.clean_tokens = clean_tokens
        client = chromadb.PersistentClient(str(INDEX_DIR)) if persist else chromadb.EphemeralClient()
        if name in [c.name for c in client.list_collections()]:
            client.delete_collection(name)  # rebuild so removed documents and old rules never linger
        self.col = client.create_collection(name, metadata={"hnsw:space": "cosine"})
        self.col.add(ids=list(self.chunks), documents=corpus, embeddings=self.embedder.embed(corpus),
                     metadatas=[{k: v for k, v in c.items() if k not in ("text", "chunk_id")}
                                for c in self.chunks.values()])

    def semantic(self, query, role, n):
        res = self.col.query(query_embeddings=self.embedder.embed([query], query=True), n_results=n,
                             where={f"role_{role}": True})  # ACCESS FILTER, inside the query
        return {i: 1 - d for i, d in zip(res["ids"][0], res["distances"][0])}

    def keyword(self, query, role, n):
        # ACCESS FILTER first: BM25 only ever sees chunks this role may read
        allowed = [c for c in self.chunks.values() if c[f"role_{role}"]]
        bm25 = BM25Okapi([tokenize(searchable(c), self.clean_tokens) for c in allowed])
        scores = bm25.get_scores(tokenize(query, self.clean_tokens))
        ranked = sorted(zip(allowed, scores), key=lambda x: -x[1])[:n]
        return {c["chunk_id"]: float(s) for c, s in ranked if s > 0}

    def search(self, query, role, k=TOP_K, mode="hybrid", timings=None):
        if role not in ROLES:
            raise ValueError(f"Unknown role: {role}")
        pool = max(20, k)
        t0 = time.perf_counter()
        sem = self.semantic(query, role, pool) if mode != "keyword" else {}
        t1 = time.perf_counter()
        kw = self.keyword(query, role, pool) if mode != "semantic" else {}
        t2 = time.perf_counter()
        fused = {}
        for ranking in (sem, kw):   # reciprocal rank fusion
            for rank, cid in enumerate(sorted(ranking, key=ranking.get, reverse=True), 1):
                fused[cid] = fused.get(cid, 0) + 1 / (60 + rank)
        top = sorted(fused, key=lambda i: (-fused[i], i))[:k]
        if timings is not None:
            timings.update(semantic_ms=(t1 - t0) * 1000, keyword_ms=(t2 - t1) * 1000,
                           fusion_ms=(time.perf_counter() - t2) * 1000)
        return [{**self.chunks[i], "semantic_score": sem.get(i), "keyword_score": kw.get(i),
                 "rrf_score": fused[i]} for i in top]

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "ingest"
    if cmd == "ingest":
        index = Index(persist=True)
        print(f"Indexed {len(index.chunks)} chunks with {index.embedder.name} into {INDEX_DIR}")
    elif cmd == "search":
        for r in Index().search(sys.argv[2], sys.argv[3]):
            print(f"{r['chunk_id']:28} rrf={r['rrf_score']:.4f} | {r['heading_path']}")
    else:
        sys.exit("usage: rag_pipeline.py ingest | search <query> <role>")
