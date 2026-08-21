"""Build the policy knowledge base index (run once, and after editing kb/policies/)."""
from ethics_agent import kb

n = kb.build_index()
print(f"indexed {n} policy clauses → {kb.INDEX_JSON.name}, {kb.INDEX_NPY.name}")
