"""
Lightweight knowledge base: policy documents → Gemini embeddings → cosine search.

Replaces the Bedrock Knowledge Base used on bootcamp day. Policy markdown files
in kb/policies/ are split per '## ' clause, embedded once with
`gemini-embedding-001` and cached to kb/index.json (+ kb/index.npy). At query
time only the declaration is embedded.

Requires GEMINI_API_KEY (or GOOGLE_API_KEY). Without it `search()` returns []
and the app keeps working without policy citations.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

load_dotenv()

KB_DIR = Path(__file__).resolve().parent.parent / "kb"
POLICY_DIR = KB_DIR / "policies"
INDEX_JSON = KB_DIR / "index.json"
INDEX_NPY = KB_DIR / "index.npy"

EMBED_MODEL = os.getenv("ETHICS_EMBED_MODEL", "gemini-embedding-001")
EMBED_DIM = int(os.getenv("ETHICS_EMBED_DIM", "768"))

_client = None
_error: str | None = None
_index: tuple[list[dict], np.ndarray] | None = None


# ------------------------------------------------------------------ chunking
def load_chunks() -> list[dict]:
    """One chunk per '## CODE Title' clause, carrying doc name and clause id."""
    chunks = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        doc_title = re.search(r"^# (.+)$", text, re.M)
        doc_title = doc_title.group(1).strip() if doc_title else path.stem
        for m in re.finditer(r"^## (\S+)\s+(.+?)\n(.*?)(?=^## |\Z)", text, re.M | re.S):
            code, title, body = m.group(1), m.group(2).strip(), m.group(3).strip()
            chunks.append({
                "id": code, "title": title, "doc": doc_title, "file": path.name,
                "text": body,
            })
    return chunks


def _fingerprint(chunks: list[dict]) -> str:
    h = hashlib.sha256()
    for c in chunks:
        h.update(f"{c['id']}|{c['title']}|{c['text']}".encode())
    h.update(f"{EMBED_MODEL}|{EMBED_DIM}".encode())
    return h.hexdigest()[:16]


# ------------------------------------------------------------------ embedding
def _get_client():
    global _client, _error
    if _client is not None or _error is not None:
        return _client
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        _error = "GEMINI_API_KEY not set"
        return None
    try:
        from google import genai
        _client = genai.Client()
    except Exception as e:
        _error = str(e)
    return _client


def embed(texts: list[str], task: str, embed_fn=None) -> np.ndarray:
    """Embed texts. `task` is RETRIEVAL_DOCUMENT or RETRIEVAL_QUERY.
    `embed_fn` lets tests inject a fake embedder."""
    if embed_fn is not None:
        return np.asarray(embed_fn(texts), dtype=np.float32)
    client = _get_client()
    if client is None:
        raise RuntimeError(_error)
    from google.genai import types
    out = []
    for i in range(0, len(texts), 100):  # API batch limit
        r = client.models.embed_content(
            model=EMBED_MODEL, contents=texts[i:i + 100],
            config=types.EmbedContentConfig(task_type=task, output_dimensionality=EMBED_DIM),
        )
        out.extend(e.values for e in r.embeddings)
    vecs = np.asarray(out, dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


# ------------------------------------------------------------------ index
def build_index(embed_fn=None) -> int:
    chunks = load_chunks()
    vecs = embed([f"{c['doc']} — {c['title']}\n{c['text']}" for c in chunks],
                 "RETRIEVAL_DOCUMENT", embed_fn)
    INDEX_JSON.write_text(json.dumps({"fingerprint": _fingerprint(chunks), "chunks": chunks},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    np.save(INDEX_NPY, vecs)
    global _index
    _index = (chunks, vecs)
    return len(chunks)


def _load_index() -> tuple[list[dict], np.ndarray] | None:
    global _index
    if _index is not None:
        return _index
    if not (INDEX_JSON.exists() and INDEX_NPY.exists()):
        return None
    meta = json.loads(INDEX_JSON.read_text(encoding="utf-8"))
    chunks = meta["chunks"]
    if meta.get("fingerprint") != _fingerprint(load_chunks()):
        return None  # policies changed → needs re-ingest
    _index = (chunks, np.load(INDEX_NPY))
    return _index


def status() -> str:
    idx = _load_index()
    if idx is None:
        return "no index (run: python ingest.py)"
    if _get_client() is None:
        return f"index ready ({len(idx[0])} clauses) but {_error}"
    return f"{len(idx[0])} policy clauses / {EMBED_MODEL}"


def available() -> bool:
    return _load_index() is not None and _get_client() is not None


def search(query: str, k: int = 4, embed_fn=None) -> list[dict]:
    """Top-k policy clauses for a declaration; [] if KB unavailable."""
    idx = _load_index()
    if idx is None or (embed_fn is None and _get_client() is None):
        return []
    chunks, vecs = idx
    try:
        q = embed([query], "RETRIEVAL_QUERY", embed_fn)[0]
    except Exception:
        return []
    scores = vecs @ q
    top = np.argsort(-scores)[:k]
    return [{**chunks[i], "score": float(scores[i])} for i in top]
