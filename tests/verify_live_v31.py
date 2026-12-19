#!/usr/bin/env python3
"""Live verification of es-mcp v3.1 over the public HTTPS endpoint (run ON server)."""
import json
import sys

import httpx

BASE = "https://mcp.eightserver.com"
HDRS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
SID = None
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name + ((" " + extra) if (extra and not cond) else ""))
    ok, fail = ok + (1 if cond else 0), fail + (0 if cond else 1)


def _parse(body):
    if body.startswith("event:") or body.startswith("data:") or "\ndata:" in body:
        data = "".join(ln[5:].strip() for ln in body.splitlines() if ln.startswith("data:"))
        return json.loads(data) if data else None
    return json.loads(body) if body.strip() else None


def rpc(method, params=None, want_id=True):
    global SID
    import time
    time.sleep(2.2)  # stay under the public nginx rate limit (30 req/min, burst 10)
    payload = {"jsonrpc": "2.0", "method": method}
    if want_id:
        payload["id"] = 1
    if params is not None:
        payload["params"] = params
    headers = dict(HDRS)
    if SID:
        headers["Mcp-Session-Id"] = SID
    with httpx.Client(timeout=60) as cli:
        r = cli.post(BASE + "/mcp", json=payload, headers=headers)
    sid = r.headers.get("Mcp-Session-Id")
    if sid:
        SID = sid
    if r.status_code in (202, 204) or not r.text.strip():
        return None
    try:
        return _parse(r.text)
    except Exception:
        return None


def result_text(res):
    try:
        block = res["result"]["contents"][0]  # resources/read uses "contents"
    except (KeyError, IndexError, TypeError):
        try:
            block = res["result"]["content"][0]  # tools/call uses "content"
        except (KeyError, IndexError, TypeError):
            return ""
    return block.get("text", "") if isinstance(block, dict) else ""


# 1. health
with httpx.Client(timeout=30) as cli:
    hr = cli.get(BASE + "/health")
h = json.loads(hr.text)
check("health v3.1", h.get("status") == "ok" and h.get("server_version") == "3.1", json.dumps(h)[:120])
check("health counts 41/19/13", h.get("tools") == 41 and h.get("resources") == 19 and h.get("prompts") == 13)

# 2. initialize
r = rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "probe31", "version": "1.0"}})
check("initialize", r and "result" in r, json.dumps(r or {})[:120])
rpc("notifications/initialized", want_id=False)

# 3. tools/list
r = rpc("tools/list")
names = [t["name"] for t in (r["result"]["tools"] if r and "result" in r else [])]
check("tools/list == 41", len(names) == 41, f"got {len(names)}")
new_names = {"compare_services", "estimate_stack_cost", "get_s3_details", "list_faq_topics", "get_corpus_outline", "get_tool_help", "self_health", "what_changed", "get_usage_stats"}
check("new tools registered", new_names <= set(names), str(new_names - set(names)))
ann = {t["name"]: t.get("annotations") for t in (r["result"]["tools"] if r else [])}
check("annotations live", ann.get("search_docs", {}).get("readOnlyHint") is True)

# 4. real tool calls
r = rpc("tools/call", {"name": "compare_services", "arguments": {"a": "C-Standard", "b": "C-Advanced"}})
txt = result_text(r)
check("call compare_services", "C-Standard" in txt and "قیمت ماهانه" in txt, txt[:150])

r = rpc("tools/call", {"name": "estimate_stack_cost", "arguments": {"plan": "C-Standard", "s3_gb": 50, "months": 6}})
txt = result_text(r)
check("call estimate_stack_cost", "جمع کل برآورد" in txt, txt[:150])

r = rpc("tools/call", {"name": "self_health", "arguments": {}})
txt = result_text(r)
check("call self_health", "وضعیت کلی: سالم" in txt and "index.db (FTS)" in txt, txt[:150])

r = rpc("tools/call", {"name": "get_tool_help", "arguments": {"tool_name": "search_knowledge"}})
check("call get_tool_help", "query" in result_text(r))

# 5. resources/list + read
r = rpc("resources/list")
uris = [str(x.get("uri")) for x in (r["result"]["resources"] if r and "result" in r else [])]
for u in ("tools://manifest", "geo://brand-profile", "sitemap://knowledge", "stats://usage", "prompts://catalog", "glossary://all", "troubleshooting://all"):
    check("resource " + u, u in uris, str(uris))

r = rpc("resources/read", {"uri": "geo://brand-profile"})
txt = result_text(r)
try:
    g = json.loads(txt)
    check("read geo://brand-profile", g.get("brand_en") == "EightServer" and len(g.get("canonical_links", {})) >= 5)
except Exception as e:
    check("read geo://brand-profile", False, repr(e) + txt[:120])

r = rpc("resources/read", {"uri": "tools://manifest"})
try:
    m = json.loads(result_text(r))
    check("read tools://manifest", m.get("tools_count") == 41 and len(m.get("tools", [])) == 41)
except Exception as e:
    check("read tools://manifest", False, repr(e))

# 6. prompts/list
r = rpc("prompts/list")
pnames = [p["name"] for p in (r["result"]["prompts"] if r and "result" in r else [])]
check("prompts/list == 13", len(pnames) == 13, f"got {len(pnames)}")
check("new prompts", {"compare_services_fa", "onboarding_fa", "geo_profile_brief_fa"} <= set(pnames))

print(f"\nlive total: {ok} passed, {fail} failed")
import sys
sys.exit(1 if fail else 0)
