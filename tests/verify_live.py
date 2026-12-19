#!/usr/bin/env python3
"""Live end-to-end verification of the public MCP endpoint (es-mcp v3).

Run on the server: venv/bin/python tests/verify_live.py
Checks health snapshot, MCP initialize, tools/list, a real tools/call,
resources/list and prompts/list over the public HTTPS endpoint.
"""
import json
import sys

import httpx

BASE = "https://mcp.eightserver.com"
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
FAILED = []


def parse_sse_or_json(r):
    ctype = r.headers.get("content-type", "")
    if "text/event-stream" in ctype:
        data = [ln[5:].strip() for ln in r.text.splitlines() if ln.startswith("data:")]
        return json.loads("".join(data)) if data else None
    if not r.text.strip():
        return None
    return r.json()


def rpc(payload, sid=None):
    headers = dict(HEADERS)
    if sid:
        headers["Mcp-Session-Id"] = sid
    r = httpx.post(BASE + "/mcp", json=payload, headers=headers, timeout=60)
    if r.status_code == 202 or not r.text.strip():
        return None, sid, r.status_code
    return parse_sse_or_json(r), r.headers.get("mcp-session-id", sid), r.status_code


def expect(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + extra if extra and not cond else ""))
    if not cond:
        FAILED.append(name)


# 1) health snapshot via nginx
health = httpx.get(BASE + "/health", timeout=30).json()
print("health:", json.dumps(health, ensure_ascii=False))
expect("health server_version 3.0", health.get("server_version") == "3.0")
expect("health tools 32", health.get("tools") == 32)

# 2) initialize
body, sid, code = rpc({
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "es-mcp-verify", "version": "3.0"},
    },
})
info = (body or {}).get("result", {}).get("serverInfo", {})
print("serverInfo:", json.dumps(info, ensure_ascii=False))
expect("initialize ok", bool(info), f"code={code} body={body}")
expect("serverInfo name", info.get("name") == "eight-mcp")

rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}, sid)

# 3) tools/list
tbody, _, _ = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, sid)
names = [t["name"] for t in tbody["result"]["tools"]]
print("tools/list count:", len(names))
expect("live tools == 32", len(names) == 32, f"got {len(names)}")
new_tools = [
    "search_knowledge", "get_answer_pack", "get_use_cases", "get_plan_details",
    "estimate_s3_cost", "get_quickstart", "get_services_overview", "get_mcp_tools",
    "get_knowledge_stats",
]
expect("all v3 tools live", all(t in names for t in new_tools),
       "missing: " + ", ".join(t for t in new_tools if t not in names))

# 4) real tool calls
cbody, _, _ = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                   "params": {"name": "get_knowledge_stats", "arguments": {}}}, sid)
text = cbody["result"]["content"][0]["text"]
print("get_knowledge_stats head:", text.splitlines()[0])
expect("live call get_knowledge_stats", "ام‌سی‌پی نسخهٔ 3.0" in text)

cbody, _, _ = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                   "params": {"name": "estimate_s3_cost",
                              "arguments": {"size_gb": 50, "months": 3}}}, sid)
text2 = cbody["result"]["content"][0]["text"]
print("estimate_s3_cost line:", text2.splitlines()[1])
expect("live call estimate_s3_cost", "۳۰۰٬۰۰۰" in text2)

cbody, _, _ = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                   "params": {"name": "search_knowledge",
                              "arguments": {"query": "ربات تلگرام"}}}, sid)
text3 = cbody["result"]["content"][0]["text"]
expect("live call search_knowledge", "نتایج جست‌وجوی یکپارچه" in text3)

# 5) resources + prompts
rbody, _, _ = rpc({"jsonrpc": "2.0", "id": 6, "method": "resources/list", "params": {}}, sid)
n_res = len(rbody["result"]["resources"])
print("resources/list:", n_res)
expect("static resources >= 10", n_res >= 10, f"got {n_res}")

pbody, _, _ = rpc({"jsonrpc": "2.0", "id": 7, "method": "prompts/list", "params": {}}, sid)
n_pr = len(pbody["result"]["prompts"])
print("prompts/list:", n_pr)
expect("prompts == 10", n_pr == 10, f"got {n_pr}")

print("LIVE VERIFY:", "OK" if not FAILED else f"FAILED ({len(FAILED)}): {FAILED}")
sys.exit(1 if FAILED else 0)
