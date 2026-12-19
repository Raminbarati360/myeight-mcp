#!/usr/bin/env python3
"""es-mcp v3.1 QA test — run with the es-mcp venv: venv/bin/python tests/test_v31.py

Verifies all v3.1 tools/resources/prompts, annotations, usage counter,
self-catalog consistency and brand safety of new code paths.
"""
import asyncio
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "server"))

OK = 0
FAIL = 0


def check(name, cond, extra=""):
    global OK, FAIL
    if cond:
        OK += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, extra)


import server  # noqa: E402

# ---------- v3.1 tools ----------
r = server.compare_services("C-Standard", "C-Advanced")
check("compare_services cloud-cloud", "C-Standard" in r and "قیمت ماهانه" in r and "تومان" in r)
r = server.compare_services("سرور ابری", "فضای S3")
check("compare_services cross", "S3" in r and "مکمل" in r)
r = server.compare_services("چیز نامعلوم", "چیز دیگر")
check("compare_services unknown", "شناخته نشد" in r)

r = server.estimate_stack_cost("C-Standard", s3_gb=50, months=6)
check("estimate_stack_cost", "جمع کل برآورد" in r and "تومان" in r and "دورهٔ ۳ماهه" in r)

r = server.get_s3_details()
check("get_s3_details", "S3" in r and "قیمت رسمی" in r and "rclone" in r)
r = server.get_s3_details("10 گیگابایت")
check("get_s3_details 10GB", "۱۰ گیگابایت" in r or "10GB" in r or "گیگابایت" in r)

r = server.list_faq_topics()
check("list_faq_topics", "پرسش در" in r and "نمونه:" in r)

r = server.get_corpus_outline()
check("get_corpus_outline", "مستندات" in r and "راهنماهای گام‌به‌گام" in r and "واژه‌نامه" in r)

r = server.get_tool_help("search_knowledge")
check("get_tool_help single", "query" in r and "مثال:" in r)
r = server.get_tool_help("all")
check("get_tool_help all", "search_docs" in r and "get_usage_stats" in r)
r = server.get_tool_help("abracadabra")
check("get_tool_help unknown", "شناخته نشد" in r)

r = server.self_health()
check("self_health", "سلامت سرور ام‌سی‌پی" in r and "index.db (FTS)" in r and "OK" in r)
check("self_health ok", "وضعیت کلی: سالم" in r)

r = server.what_changed("3.0")
check("what_changed since 3.0", "3.1" in r)
r = server.what_changed("99.0")
check("what_changed none", "ثبت نشده" in r)

# usage counter file should exist after import-time load (no crash) and tool returns text
r = server.get_usage_stats()
check("get_usage_stats text", "آمار مصرف" in r or "هنوز فراخوانی" in r)

# ---------- tool help consistency with catalog ----------
src = open(os.path.join(BASE, "server", "server.py"), encoding="utf-8").read()
reg = set()
for line in src.splitlines():
    if line.startswith("@mcp.tool("):
        reg.add(line)
check("annotations on all tools", reg == {"@mcp.tool(annotations=_RO)"}, f"got {len(reg)} distinct decorators")

names = set(server.TOOL_ARG_HELP.keys())
selfc = server.MCP_SELF
cat_tools = {t["name"] for t in selfc.get("tools", [])}
check("TOOL_ARG_HELP == catalog tools", names == cat_tools, f"diff {names ^ cat_tools}")

# ---------- v3.1 resources ----------
async def _probe():
    res = await server.mcp.list_resources()
    tmpls = await server.mcp.list_resource_templates()
    tools = await server.mcp.list_tools()
    prompts = await server.mcp.list_prompts()
    return res, tmpls, tools, prompts

res, tmpls, tools, prompts = asyncio.run(_probe())
uris = {str(getattr(r, "uri", "")) for r in res}
for u in (
    "tools://manifest", "prompts://catalog", "glossary://all", "troubleshooting://all",
    "geo://brand-profile", "sitemap://knowledge", "stats://usage",
):
    check("resource registered " + u, u in uris)
check("registered tools == 41", len(tools) == 41, f"got {len(tools)}")
check("registered prompts == 13", len(prompts) == 13, f"got {len(prompts)}")
check("static resources == 17", len(res) == 17, f"got {len(res)}")
check("templates == 2", len(tmpls) == 2, f"got {len(tmpls)}")

ann_ok = all(
    getattr(t, "annotations", None) is not None and getattr(t.annotations, "readOnlyHint", False)
    for t in tools
)
check("annotations readOnlyHint on all", ann_ok)

# ---------- prompts callable ----------
for p in ("compare_services_fa", "onboarding_fa", "geo_profile_brief_fa"):
    check("prompt callable " + p, callable(getattr(server, p, None)))
pr = server.compare_services_fa("سرور ابری", "S3")
check("compare_services_fa template", "compare_services" in pr and "تومان" in pr)
pr = server.onboarding_fa("کلود دسکتاپ")
check("onboarding_fa template", "get_mcp_usage" in pr)
pr = server.geo_profile_brief_fa()
check("geo_profile_brief_fa template", "geo://brand-profile" in pr)

# ---------- catalog JSON consistency ----------
cat = {p["name"] for p in selfc.get("prompts", [])}
check("catalog prompts == 13", len(cat) == 13, f"got {len(cat)}")
check("catalog version 3.1", selfc.get("server_version") == "3.1")

# ---------- usage file privacy ----------
upath = os.path.join(BASE, "usage_stats.json")
if os.path.exists(upath):
    with open(upath, encoding="utf-8") as f:
        u = json.load(f)
    check("usage file keys", {"since", "updated", "privacy", "counts"} <= set(u.keys()))
else:
    print("INFO usage_stats.json not created yet (written on first tracked call)")

print(f"\ntotal: {OK} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
