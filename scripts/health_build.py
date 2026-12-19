#!/usr/bin/env python3
"""Compose health.json for es-mcp (status, versions, counters).

Called by scripts/resync.sh after a successful corpus rebuild; can also be
run standalone to refresh the health snapshot without a resync.
"""
import datetime
import json
import os

MCP = os.environ.get("ES_MCP_HOME", "/opt/eight/mcp")
KNOWLEDGE = os.path.join(MCP, "knowledge")


def _load(name, default):
    try:
        with open(os.path.join(KNOWLEDGE, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


meta = _load("meta.json", {})
selfc = _load("mcp_self.json", {})
extras = _load("brand_facts_extra.json", {})
mcp_facts = extras.get("mcp", {}) if isinstance(extras, dict) else {}

docs_rows = 0
try:
    with open(os.path.join(KNOWLEDGE, "docs.jsonl"), encoding="utf-8") as f:
        docs_rows = sum(1 for line in f if line.strip())
except OSError:
    pass

faq = _load("faq.json", []) + _load("faq_extra.json", []) + _load("faq_v3.json", [])
guides = _load("guides.json", {})
gx = _load("guides_extra.json", {})
if isinstance(guides, dict) and isinstance(gx, dict):
    guides.update(gx)
scenarios = _load("troubleshooting.json", {})
scenarios = scenarios.get("scenarios", []) if isinstance(scenarios, dict) else []
glossary = _load("glossary.json", {})
glossary = glossary if isinstance(glossary, dict) else {}
articles = _load("articles.json", {})
articles = articles if isinstance(articles, dict) else {}
usecases = _load("use_cases.json", {})
usecases = usecases.get("cases", []) if isinstance(usecases, dict) else []

health = {
    "status": "ok",
    "server_version": selfc.get("server_version", mcp_facts.get("server_version", "3.0")),
    "corpus_version": meta.get("corpus_version", "-"),
    "tools": selfc.get("tools_count", len(selfc.get("tools", []))),
    "resources": selfc.get("resources_count", len(selfc.get("resources", []))),
    "prompts": selfc.get("prompts_count", len(selfc.get("prompts", []))),
    "docs_rows": docs_rows,
    "faq_count": len(faq),
    "guides_count": len(guides),
    "troubleshooting_scenarios": len(scenarios),
    "glossary_terms": len(glossary),
    "articles_indexed": (
        len(articles.get("mcp_articles", []))
        + len(articles.get("blog_articles", []))
        + len(articles.get("tutorials", []))
    ),
    "use_cases": len(usecases),
    "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
}

tmp = os.path.join(MCP, "health.json.tmp")
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(health, f, ensure_ascii=False)
os.replace(tmp, os.path.join(MCP, "health.json"))
print("health.json written:", json.dumps(health, ensure_ascii=False))
