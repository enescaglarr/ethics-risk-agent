import numpy as np
from ethics_agent import kb


def fake_embed(texts):
    """Deterministic bag-of-words embedder so retrieval can be tested offline."""
    vocab = ["hediye", "ihale", "eş", "hisse", "kuzen", "tl", "tedarikçi", "promosyon", "karşılığında", "akraba"]
    out = []
    for t in texts:
        t = t.lower()
        v = np.array([t.count(w) for w in vocab], dtype=np.float32) + 1e-3
        out.append(v / np.linalg.norm(v))
    return out


def test_chunks_have_ids():
    chunks = kb.load_chunks()
    assert len(chunks) >= 15
    assert all(c["id"] and c["text"] for c in chunks)


def test_build_and_search(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "INDEX_JSON", tmp_path / "i.json")
    monkeypatch.setattr(kb, "INDEX_NPY", tmp_path / "i.npy")
    monkeypatch.setattr(kb, "_index", None)
    n = kb.build_index(embed_fn=fake_embed)
    assert n == len(kb.load_chunks())
    hits = kb.search("ihale sürecinde tedarikçiden hediye", k=3, embed_fn=fake_embed)
    assert len(hits) == 3 and hits[0]["id"].startswith(("GP", "CE"))
