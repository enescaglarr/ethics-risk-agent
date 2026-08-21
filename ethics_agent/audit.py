"""Persistent audit log shared by the Streamlit app and demo.py (CSV on disk)."""
from __future__ import annotations

import csv
import os

AUDIT_LOG = os.getenv("ETHICS_AUDIT_LOG", "audit_log.csv")
LOG_COLUMNS = ["Zaman", "Çalışan", "Departman", "Beyan", "Kategori", "Risk",
               "Bayraklar", "Kriterler", "Politika", "Özet"]


def load_log() -> list[dict]:
    if not os.path.exists(AUDIT_LOG):
        return []
    with open(AUDIT_LOG, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append_log(row: dict) -> None:
    new = not os.path.exists(AUDIT_LOG)
    with open(AUDIT_LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LOG_COLUMNS)
        if new:
            w.writeheader()
        w.writerow(row)


def clear_log() -> None:
    if os.path.exists(AUDIT_LOG):
        os.remove(AUDIT_LOG)
