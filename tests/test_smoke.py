#!/usr/bin/env python3
"""Smoke tests for es-mcp v3 (run: venv/bin/python tests/test_smoke.py).

Covers v1 regression, all v2 tools/resources, all v3 tools/resources/prompts,
self-catalog consistency, registration counts and the brand-safety audit.
"""
import asyncio
import json
import os
import re
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "server"))

OK = 0
FAIL = 0


def check(name, cond, extra=""):
    global OK, FAIL
    if cond:
        OK += 1
        print(f"PASS {name}")
    else:
        FAIL += 1
        print(f"FAIL {name} {extra}")


from fa_norm import fa_norm  # noqa: E402

check("fa_norm ZWNJ", fa_norm("می\u200cشود") == "می شود")
check("fa_norm arabic", fa_norm("كتاب ي") == "کتاب ی")
check("fa_norm digits", fa_norm("۱۲۳") == "123")

import server  # noqa: E402

# ---------- v1 tools (regression) ----------
r1 = server.search_docs("ساخت توکن API")
check("search_docs has results", "قطعهٔ مرتبط" in r1 and "ایت‌سرور" in r1)
r2 = server.list_products()
check("list_products C-Basic", "C-Basic" in r2 and "میلاد" in r2)
r3 = server.get_pricing()
check("get_pricing toman", "۱٬۰۸۹٬۰۰۰" in r3 and "تومان" in r3)
r4 = server.get_setup_guide("کلید ssh")
check("setup guide ssh-key", "SSH" in r4)
r4b = server.get_setup_guide("داکر")
check("setup guide docker (v2)", "داکر" in r4b or "docker" in r4b.lower())
r4c = server.get_setup_guide("مهاجرت از هاست")
check("setup guide migration (v2)", "مهاجرت" in r4c or "migration" in r4c.lower())
r5 = server.get_setup_guide("xyz-unknown-topic")
check("unknown topic honest", "شناخته نشد" in r5)
r6 = server.get_api_reference("توکن")
check("api ref tokens", "توکن" in r6)
r7 = server.get_api_reference()
check("api ref full", "vmmachine" in r7)
r8 = server.get_faq("قیمت")
check("faq pricing", "C-Basic" in r8)
r8b = server.get_faq("داکر")
check("faq docker (v2 extra)", "داکر" in r8b)
r9 = server.get_support_channels()
check("support channels", "۲۴/۷" in r9)

# ---------- v2 tools ----------
r10 = server.list_doc_topics()
check("list_doc_topics count", "عنوان" in r10 and "\n## " in r10)
r11 = server.get_doc_page("احراز هویت")
check("get_doc_page full", "#" in r11 and "ایت‌سرور" in r11)
r12 = server.compare_plans()
check("compare_plans table", "| C-Basic |" in r12 and "تومان" in r12)
r13 = server.recommend_plan("ربات تلگرام با چند هزار کاربر")
check("recommend_plan telegram", "C-Basic" in r13)
r13b = server.recommend_plan("فروشگاه ووکامرس پرترافیک")
check("recommend_plan shop", "C-Advanced" in r13b)
r13c = server.recommend_plan("دستیار هوش مصنوعی و RAG", budget_toman=6000000)
check("recommend_plan budget", "C-" in r13c)
r14 = server.get_troubleshooting("ssh وصل نمی شود")
check("troubleshooting ssh", "SSH" in r14 and "گام" in r14)
r14b = server.get_troubleshooting("دیسک پر شده")
check("troubleshooting disk", "دیسک" in r14b)
r15 = server.get_security_checklist()
check("security checklist", "SSH" in r15 and "فایروال" in r15)
r16 = server.get_migration_guide("وردپرس")
check("migration wp note", "وردپرس" in r16)
r17 = server.get_server_specs()
check("server specs", "میلاد" in r17 and "۹۹.۹٪" in r17)
r18 = server.get_ordering_info("فاکتور رسمی")
check("ordering invoice", "فاکتور" in r18)
r19 = server.get_mcp_usage("claude desktop")
check("mcp usage claude", "claude_desktop_config" in r19)
r19b = server.get_mcp_usage("cursor")
check("mcp usage cursor", "mcp.json" in r19b)
r20 = server.estimate_cost("c-standard", 3)
check("estimate_cost", "تومان" in r20)
r21 = server.get_articles("mcp اتصال")
check("get_articles links", "https://eightserver.com/mcp/" in r21)
r22 = server.get_tutorials("ربات")
check("get_tutorials", "https://eightserver.com/tutorials/" in r22)
r23 = server.get_glossary("NVMe")
check("glossary nvme", "NVMe" in r23)
r24 = server.get_changelog()
check("changelog", "تغییرات" in r24)
r25 = server.get_links("مقایسه پلن")
check("get_links", "compare-plans" in r25)

# ---------- v3 tools: search_knowledge ----------
r26 = server.search_knowledge("توکن API")
check("search_knowledge multi-source", "مستندات" in r26 and "نسخهٔ کورپوس" in r26)
r26b = server.search_knowledge("بکاپ")
check("search_knowledge backup guide", "راهنمای گام‌به‌گام" in r26b)
r26c = server.search_knowledge("")
check("search_knowledge empty honest", "خالی" in r26c)
r26d = server.search_knowledge("x" * 500)
check("search_knowledge long input capped", isinstance(r26d, str) and len(r26d) < 4000)
r26e = server.search_knowledge("zzqqww9931 xyzzz")
check("search_knowledge no-hit honest", "یافت نشد" in r26e and "تیکت" in r26e)

# ---------- v3 tools: get_answer_pack ----------
r27 = server.get_answer_pack("قیمت پلن C-Standard چقدر است؟")
check("answer_pack evidence", "شواهد" in r27 and "منابع رسمی برای استناد" in r27)
check("answer_pack citations", "https://eightserver.com" in r27 and "پرسش‌های متداول" in r27)
r27b = server.get_answer_pack("محدودیت سرور ام‌سی‌پی")
check("answer_pack mcp landing", "eightserver.com/mcp/" in r27b)
r27c = server.get_answer_pack("")
check("answer_pack empty honest", "بنویسید" in r27c)
r27d = server.get_answer_pack("zzqqww9931 xyzzz")
check("answer_pack no-evidence honest", "شواهد کافی" in r27d or "ثبت نشده" in r27d)

# ---------- v3 tools: get_use_cases ----------
r28 = server.get_use_cases()
check("use_cases list 10", "۱۰ سناریو" in r28 and "ربات تلگرام" in r28)
r28b = server.get_use_cases("سایت وردپرسی")
check("use_cases wp", "C-Standard" in r28b and "گام‌های اولیه" in r28b)
r28c = server.get_use_cases("ربات تلگرام")
check("use_cases bot", "C-Basic" in r28c and "پنل کاربری" in r28c)
r28d = server.get_use_cases("موضوع مجهول ۹۹۳۱")
check("use_cases unknown honest", "شناخته نشد" in r28d)

# ---------- v3 tools: get_plan_details ----------
r29 = server.get_plan_details("C-Pre-Pro")
check("plan_details premium", "پریمیوم" in r29 and "۵٬۶۶۵٬۰۰۰" in r29)
r29b = server.get_plan_details("پریمیوم")
check("plan_details alias", "C-Pre-Pro" in r29b)
r29c = server.get_plan_details("c-standard")
check("plan_details lower", "۲٬۰۳۵٬۰۰۰" in r29c)
r29d = server.get_plan_details("مجهول")
check("plan_details unknown honest", "شناخته نشد" in r29d)

# ---------- v3 tools: estimate_s3_cost ----------
r30 = server.estimate_s3_cost(10, 3)
check("s3 cost small 3mo", "۱۹٬۰۰۰" in r30 and "s3-10g" in r30)
r30b = server.estimate_s3_cost(50, 3)
check("s3 cost general", "۳۰۰٬۰۰۰" in r30b)
r30c = server.estimate_s3_cost(10, 6)
check("s3 cost 6mo double", "۳۸٬۰۰۰" in r30c)
r30d = server.estimate_s3_cost("bad", "bad")
check("s3 cost bad input fallback", "۱۹٬۰۰۰" in r30d)

# ---------- v3 tools: get_quickstart ----------
r31 = server.get_quickstart()
check("quickstart 5 steps", "پنل کاربری" in r31 and "SSH" in r31 and "فایروال" in r31)
r31b = server.get_quickstart("C-Basic")
check("quickstart plan", "C-Basic" in r31b)

# ---------- v3 tools: get_services_overview ----------
r32 = server.get_services_overview()
check("services overview", "ام‌سی‌پی" in r32 and "میلاد" in r32 and "https://" in r32)

# ---------- v3 tools: get_mcp_tools ----------
r33 = server.get_mcp_tools()
check("mcp tools catalog count", str(server.MCP_SELF.get("tools_count", 0)).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")) in r33 and "search_knowledge" in r33)
check("mcp tools resources", "usecases://all" in r33 and "stats://corpus" in r33)
check("mcp tools prompts", "geo_answer_fa" in r33 and "ticket_draft_fa" in r33)
check("mcp tools endpoint", "mcp.eightserver.com/mcp" in r33)

# ---------- v3 tools: get_knowledge_stats ----------
r34 = server.get_knowledge_stats()
check("knowledge stats corpus", "نسخهٔ کورپوس" in r34 and ("ام‌سی‌پی نسخهٔ " + server.SERVER_VERSION) in r34)
check("knowledge stats honesty", "ارجاع می‌دهد" in r34)

# ---------- v3 client configs ----------
r35 = server.get_mcp_usage("windsurf")
check("mcp usage windsurf", "serverUrl" in r35 and "windsurf" in r35)
r35b = server.get_mcp_usage("gemini cli")
check("mcp usage gemini", "httpUrl" in r35b and "settings.json" in r35b)

# ---------- counts and consistency ----------
fn_tools = [
    "search_docs", "list_products", "get_pricing", "get_setup_guide", "get_api_reference",
    "get_faq", "get_support_channels", "list_doc_topics", "get_doc_page", "compare_plans",
    "recommend_plan", "estimate_cost", "get_troubleshooting", "get_security_checklist",
    "get_migration_guide", "get_server_specs", "get_ordering_info", "get_mcp_usage",
    "get_articles", "get_tutorials", "get_glossary", "get_changelog", "get_links",
    "search_knowledge", "get_answer_pack", "get_use_cases", "get_plan_details",
    "estimate_s3_cost", "get_quickstart", "get_services_overview", "get_mcp_tools",
    "get_knowledge_stats",
    "compare_services", "estimate_stack_cost", "get_s3_details", "list_faq_topics",
    "get_corpus_outline", "get_tool_help", "self_health", "what_changed", "get_usage_stats",
]
check("tool fn count == 41", len(fn_tools) == 41, f"got {len(fn_tools)}")
for fn in fn_tools:
    check("tool exists " + fn, callable(getattr(server, fn, None)))

check("SERVER_VERSION 3.1", server.SERVER_VERSION == "3.1")
check("USE_CASES == 10", len(server.USE_CASES) == 10, f"got {len(server.USE_CASES)}")
check("FAQ_ALL == 30", len(server.FAQ_ALL) == 30, f"got {len(server.FAQ_ALL)}")
check("GUIDES == 16", len(server.GUIDES) == 16, f"got {len(server.GUIDES)}")
check("TROUBLESHOOTING == 16", len(server.TROUBLESHOOTING) == 16)
check("MCP_SELF tools == 41", len(server.MCP_SELF.get("tools", [])) == 41)
check("MCP_SELF resources == 19", len(server.MCP_SELF.get("resources", [])) == 19)
check("MCP_SELF prompts == 13", len(server.MCP_SELF.get("prompts", [])) == 13)
check("FACTS mcp v3.1", server.FACTS.get("mcp", {}).get("server_version") == "3.1")
check("FACTS mcp tools_count", server.FACTS.get("mcp", {}).get("tools_count") == 41)

# self-catalog consistency: every listed name must exist in the server
src = open(os.path.join(BASE, "server", "server.py"), encoding="utf-8").read()
for t in server.MCP_SELF.get("tools", []):
    check("catalog tool callable " + t["name"], callable(getattr(server, t["name"], None)))
for rr in server.MCP_SELF.get("resources", []):
    check("catalog resource registered " + rr["uri"], f'@mcp.resource("{rr["uri"]}")' in src)
for pp in server.MCP_SELF.get("prompts", []):
    check("catalog prompt callable " + pp["name"], callable(getattr(server, pp["name"], None)))

# FastMCP registration counts
async def _probe():
    tools = await server.mcp.list_tools()
    prompts = await server.mcp.list_prompts()
    resources = await server.mcp.list_resources()
    return tools, prompts, resources

try:
    _tools, _prompts, _resources = asyncio.run(_probe())
    check("registered tools == 41", len(_tools) == 41, f"got {len(_tools)}")
    check("registered prompts == 13", len(_prompts) == 13, f"got {len(_prompts)}")
    check("registered static resources == 17", len(_resources) == 17, f"got {len(_resources)}")
except Exception as e:  # pragma: no cover
    check("FastMCP registration probe", False, repr(e))
if hasattr(server.mcp, "list_resource_templates"):
    _tmpls = asyncio.run(server.mcp.list_resource_templates())
    check("registered templates == 2", len(_tmpls) == 2, f"got {len(_tmpls)}")

# ---------- v3 resources (direct calls) ----------
try:
    rr1 = json.loads(server.get_usecases_resource())
    check("resource usecases://all", rr1.get("count") == 10 and len(rr1.get("cases", [])) == 10)
    rr2 = json.loads(server.get_self_catalog_resource())
    check("resource self://catalog", rr2.get("tools_count") == 41 and rr2.get("server_version") == "3.1")
    rr4 = json.loads(server.get_corpus_stats_resource())
    check("resource stats://corpus", rr4.get("server_version") == "3.1" and "docs_rows" in rr4)
except Exception as e:
    check("v3 JSON resources parse", False, repr(e))
rr3 = server.get_es_changelog_resource()
check("resource changelog://es-mcp", "نسخهٔ 3.0" in rr3 and "۱۰۰ درجه" in rr3)

# ---------- v3 prompts ----------
p1 = server.geo_answer_fa("قیمت سرور ابری؟")
check("prompt geo_answer_fa", "get_answer_pack" in p1 and "منابع رسمی" in p1)
p2 = server.plan_advisor_fa("ربات تلگرام، بودجه ۲ میلیون")
check("prompt plan_advisor_fa", "recommend_plan" in p2 and "estimate_cost" in p2)
p3 = server.ticket_draft_fa("ssh وصل نمی شود")
check("prompt ticket_draft_fa", "get_troubleshooting" in p3 and "کلید خصوصی" in p3)
p4 = server.setup_plan_fa("راه‌اندازی فروشگاه")
check("prompt setup_plan_fa", "get_quickstart" in p4 and "get_security_checklist" in p4)

# ---------- helpers ----------
check("_cap trims to 400", len(server._cap("x" * 500)) == 400)
check("_resolve_plan premium", server._resolve_plan("پریمیوم")["name"] == "C-Pre-Pro")
check("_resolve_plan none", server._resolve_plan("مجهول ۹۹۳۱") is None)
_s3 = server._parse_s3_prices()
check("s3 prices parsed", len(_s3) == 2 and _s3[0].get("price_3mo_toman") == 19000)

# ---------- fts ----------
db = sqlite3.connect(os.path.join(BASE, "knowledge", "index.db"))
n = db.execute("SELECT count(*) FROM docs").fetchone()[0]
check("fts rows", n >= 40, f"rows={n}")
db.close()

meta = json.load(open(os.path.join(BASE, "knowledge", "meta.json"), encoding="utf-8"))
check("meta version", bool(meta.get("corpus_version")))

# ---------- optional v2/v3 files present ----------
for name in (
    "guides_extra.json", "troubleshooting.json", "glossary.json", "articles.json",
    "faq_extra.json", "brand_facts_extra.json", "use_cases.json", "mcp_self.json",
    "es_changelog.json", "faq_v3.json",
):
    check("knowledge file " + name, os.path.exists(os.path.join(BASE, "knowledge", name)))
check("scripts/health_build.py", os.path.exists(os.path.join(BASE, "scripts", "health_build.py")))
check("scripts/resync.sh", os.path.exists(os.path.join(BASE, "scripts", "resync.sh")))

# ---------- brand-safety checks in artifacts ----------
pat = "ab" + "rbit"
pat2 = "gateway" + ".ab"
pat3 = "ابر" + "بیت"
pat4 = "ریسل" + "ر"
bad = 0
for root, _dirs, files in os.walk(BASE):
    for fn in files:
        p = os.path.join(root, fn)
        if not fn.endswith((".json", ".jsonl", ".py", ".md")):
            continue
        try:
            data = open(p, encoding="utf-8", errors="ignore").read().lower()
        except OSError:
            continue
        for s in (pat, pat2, pat3, pat4):
            if s in data:
                print("AUDIT FAIL:", p, s)
                bad += 1
check("brand audit zero", bad == 0)

print(f"\ntotal: {OK} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
