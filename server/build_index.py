#!/usr/bin/env python3
"""Build the SQLite FTS5 index from knowledge/docs.jsonl."""
import hashlib
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fa_norm import fa_norm  # noqa: E402

KNOWLEDGE = os.environ.get(
    "ES_MCP_KNOWLEDGE_DIR",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge"),
)
DB_PATH = os.path.join(KNOWLEDGE, "index.db")


def build() -> str:
    docs_path = os.path.join(KNOWLEDGE, "docs.jsonl")
    rows = []
    with open(docs_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if not rows:
        raise SystemExit("docs.jsonl is empty")

    corpus_version = hashlib.sha256(open(docs_path, "rb").read()).hexdigest()[:16]

    tmp_path = DB_PATH + ".tmp"
    if os.path.exists(tmp_path):
        os.remove(tmp_path)
    con = sqlite3.connect(tmp_path)
    con.execute(
        """
        CREATE VIRTUAL TABLE docs USING fts5(
            id, title, category, tags, heading_path, body, updated_at, source_doc,
            tokenize='unicode61'
        )
        """
    )
    for r in rows:
        con.execute(
            "INSERT INTO docs (id, title, category, tags, heading_path, body, updated_at, source_doc) VALUES (?,?,?,?,?,?,?,?)",
            (
                r["id"],
                fa_norm(r["title"]),
                r["category"],
                fa_norm(" ".join(r.get("tags", []))),
                fa_norm(" > ".join(r.get("heading_path", []))),
                fa_norm(r["title"]) + " " + fa_norm(r["body_md"]) + " " + fa_norm(" ".join(r.get("tags", []))),
                r["updated_at"],
                r["source_doc"],
            ),
        )
    con.commit()
    con.execute("INSERT INTO docs(docs) VALUES('optimize')")
    con.commit()
    con.close()
    os.replace(tmp_path, DB_PATH)
    meta = {"corpus_version": corpus_version, "chunks": len(rows)}
    with open(os.path.join(KNOWLEDGE, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    print(f"index built: {DB_PATH} chunks={len(rows)} version={corpus_version}")
    return corpus_version


if __name__ == "__main__":
    build()
