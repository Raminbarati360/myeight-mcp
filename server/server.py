#!/usr/bin/env python3
"""EightServer MCP knowledge server (read-only, v3.1).

v3 highlights (superset of v1+v2):
- 32 tools: all v2 tools plus federated multi-source search (search_knowledge),
  anti-hallucination answer pack with official citations (get_answer_pack),
  practical use-case cards (get_use_cases), single-plan deep dive
  (get_plan_details), S3 storage cost estimator (estimate_s3_cost), full
  quickstart path (get_quickstart), services map (get_services_overview),
  self-describing capability catalog (get_mcp_tools) and live corpus
  freshness stats (get_knowledge_stats).
- 12 resources: all v2 resources plus usecases://all, self://catalog,
  changelog://es-mcp and stats://corpus.
- 10 prompts: all v2 prompts plus geo_answer_fa, plan_advisor_fa,
  ticket_draft_fa and setup_plan_fa.
- Client configs now include Windsurf and Gemini CLI alongside
  Claude Desktop, Cursor, VS Code and Claude Code.
- Transports: Streamable HTTP on /mcp bound to 127.0.0.1:8377 behind nginx.
- Optional Bearer gate via ES_MCP_AUTH_TOKEN (unchanged).

v3.1 highlights (completeness pass — superset of v3):
- 41 tools: all v3 tools plus cross-service comparison (compare_services),
  combined stack cost (estimate_stack_cost), S3 plan details (get_s3_details),
  FAQ topics map (list_faq_topics), one-glance corpus outline
  (get_corpus_outline), per-tool calling help (get_tool_help), live
  self-diagnostics (self_health), version history filter (what_changed)
  and protocol-level usage stats (get_usage_stats).
- 19 resources: all v3 resources plus tools://manifest, prompts://catalog,
  glossary://all, troubleshooting://all, geo://brand-profile,
  sitemap://knowledge and stats://usage.
- 13 prompts: all v3 prompts plus compare_services_fa, onboarding_fa and
  geo_profile_brief_fa.
- Every tool carries standard MCP annotations (readOnlyHint, openWorldHint).
- JSON-RPC level usage counters (no user data, no query text) persisted to
  usage_stats.json and exposed via get_usage_stats and stats://usage.
All answers come from the local knowledge corpus; nothing is invented.
If something is not in the corpus, tools say so honestly and point to the
EightServer ticket support.
"""
import datetime
import json
import logging
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fa_norm import fa_norm  # noqa: E402

import uvicorn  # noqa: E402
from fastmcp import FastMCP  # noqa: E402

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWLEDGE = os.path.join(BASE, "knowledge")
DB_PATH = os.path.join(KNOWLEDGE, "index.db")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("es-mcp")

SERVER_VERSION = "4.0"

BRAND = "ایت‌سرور"
BRAND_EN = "EightServer"
SITE = "https://eightserver.com"
MCP_ENDPOINT = "https://mcp.eightserver.com/mcp"
MCP_HEALTH = "https://mcp.eightserver.com/health"
MCP_LANDING = "https://eightserver.com/mcp/"
DOCS_URL = "https://eightserver.com/docs/"
SUPPORT_FALLBACK = (
    "این مورد در پایگاه دانش فعلی یافت نشد؛ برای پاسخ دقیق‌تر لطفاً از پنل کاربری ایت‌سرور "
    "تیکت پشتیبانی فارسی ۲۴/۷ ثبت کنید یا به https://eightserver.com/docs/ مراجعه کنید."
)

# v3.1: standard MCP annotations on every tool (all read-only over local corpus)
_RO = {"readOnlyHint": True, "openWorldHint": False}


def _load_json(name, default):
    path = os.path.join(KNOWLEDGE, name)
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:  # missing/corrupt optional file
        log.warning("optional knowledge file %s not loaded: %s", name, e)
        return default


# ---------- load knowledge artifacts (v1 corpus) ----------

_rows = []
with open(os.path.join(KNOWLEDGE, "docs.jsonl"), encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line:
            _rows.append(json.loads(line))

_DOCS = {}
for r in _rows:
    base = r["id"].rsplit("-c", 1)[0]
    key = (r["category"], base)
    if key not in _DOCS:
        _DOCS[key] = {"title": r["title"], "category": r["category"], "parts": []}
    _DOCS[key]["parts"].append((r.get("heading_path") or [r["title"]], r["body_md"]))

FAQ = _load_json("faq.json", [])
FAQ_EXTRA = _load_json("faq_extra.json", [])
FAQ_V3 = _load_json("faq_v3.json", [])
FAQ_ALL = FAQ + FAQ_EXTRA + FAQ_V3

with open(os.path.join(KNOWLEDGE, "brand_facts.json"), encoding="utf-8") as f:
    FACTS = json.load(f)
FACTS_EXTRA = _load_json("brand_facts_extra.json", {})
if FACTS_EXTRA:
    for _k, _v in FACTS_EXTRA.items():
        if isinstance(_v, dict) and isinstance(FACTS.get(_k), dict):
            FACTS[_k].update(_v)
        else:
            FACTS[_k] = _v

GUIDES = _load_json("guides.json", {})
GUIDES.update(_load_json("guides_extra.json", {}))

with open(os.path.join(KNOWLEDGE, "api_reference.md"), encoding="utf-8") as f:
    API_REFERENCE = f.read()

TROUBLESHOOTING = _load_json("troubleshooting.json", {}).get("scenarios", [])
GLOSSARY = _load_json("glossary.json", {})
ARTICLES = _load_json("articles.json", {})

# ---------- v3 knowledge artifacts (additive; graceful fallback) ----------

_USECASES_RAW = _load_json("use_cases.json", {"cases": []})
USE_CASES = _USECASES_RAW.get("cases", []) if isinstance(_USECASES_RAW, dict) else []
MCP_SELF = _load_json("mcp_self.json", {})
ES_CHANGELOG = _load_json("es_changelog.json", {"versions": []})


def _cap(text, n: int = 400) -> str:
    """Trim optional user input to a sane length (abuse guard)."""
    if not text:
        return ""
    return str(text).strip()[:n]

with open(os.path.join(KNOWLEDGE, "meta.json"), encoding="utf-8") as f:
    META = json.load(f)


# ---------- v3.1: protocol-level usage observability (no user data) ----------

USAGE_PATH = os.path.join(BASE, "usage_stats.json")
USAGE_COUNTS = {}
_usage_since = ""


def _load_usage():
    global _usage_since
    try:
        with open(USAGE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        USAGE_COUNTS.clear()
        USAGE_COUNTS.update({str(k): int(v) for k, v in (d.get("counts") or {}).items()})
        _usage_since = str(d.get("since") or "")
    except (OSError, ValueError):
        USAGE_COUNTS.clear()
        _usage_since = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_load_usage()


def _usage_persist():
    try:
        tmp = USAGE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "since": _usage_since,
                    "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "privacy": "counts only; no queries, no user data",
                    "counts": USAGE_COUNTS,
                },
                f,
                ensure_ascii=False,
                indent=1,
            )
        os.replace(tmp, USAGE_PATH)
    except OSError:
        pass


def _usage_sorted():
    return sorted(USAGE_COUNTS.items(), key=lambda kv: -kv[1])


def _db():
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _fts_expr(query: str):
    toks = [t for t in fa_norm(query).split() if t][:8]
    if not toks:
        return None
    return " OR ".join('"%s"' % t for t in toks)


def _search(query: str, category=None, limit=5):
    expr = _fts_expr(query)
    if not expr:
        return []
    con = _db()
    try:
        if category:
            cur = con.execute(
                "SELECT id FROM docs WHERE docs MATCH ? AND category = ? ORDER BY bm25(docs) LIMIT ?",
                (expr, fa_norm(category), limit),
            )
        else:
            cur = con.execute(
                "SELECT id FROM docs WHERE docs MATCH ? ORDER BY bm25(docs) LIMIT ?",
                (expr, limit),
            )
        ids = [r["id"] for r in cur.fetchall()]
    finally:
        con.close()
    by_id = {r["id"]: r for r in _rows}
    return [by_id[i] for i in ids if i in by_id]


def _fmt_rows(rows, max_chars=2400):
    out = []
    for r in rows:
        body = r["body_md"]
        if len(body) > max_chars:
            body = body[:max_chars] + " …"
        hp = " > ".join(r.get("heading_path") or [])
        out.append(f"### {r['title']}\nمسیر: {hp}\n\n{body}")
    return "\n\n---\n\n".join(out)


# ---------- fa digits helpers ----------

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(text) -> str:
    return str(text).translate(_FA_DIGITS)


def _fmt_toman(n: int) -> str:
    s = f"{n:,}".replace(",", "٬")
    return s.translate(_FA_DIGITS)


def _fa_int(n: int) -> str:
    return _fa(f"{n:,}").replace(",", "٬")


def _resolve_plan(text):
    """Resolve a plan name/alias to the official plan dict (or None)."""
    t = fa_norm((text or "").strip().lower()).replace(" ", "")
    if not t:
        return None
    name_map = {p["name"].lower(): p for p in FACTS["plans"]}
    aliases = {
        "basic": "c-basic", "standard": "c-standard", "advanced": "c-advanced",
        "premium": "c-pre-pro", "pre-pro": "c-pre-pro", "c-pre-pro": "c-pre-pro",
        "pro": "c-pre-pro", "پریمیوم": "c-pre-pro",
    }
    p = name_map.get(t) or name_map.get(aliases.get(t, ""))
    if p:
        return p
    for pk, pv in name_map.items():
        if t in pk or pk in t:
            return pv
    return None


def _parse_s3_prices():
    """Extract numeric toman prices from official S3 price strings (Persian digits).

    The "Nماهه" (N-month) prefix digit is stripped first so it is not
    mistaken for the price amount.
    """
    out = []
    for s in FACTS.get("s3", []):
        txt = fa_norm(s.get("price", ""))
        txt = re.sub(r"\d+\s*ماهه", " ", txt)
        txt = txt.replace("٬", "").replace(",", "")
        nums = [int(x) for x in re.findall(r"\d+", txt)]
        out.append({
            "name": s.get("name", ""),
            "capacity": s.get("capacity", ""),
            "url": s.get("url", ""),
            "price_text": s.get("price", ""),
            "price_3mo_toman": nums[0] if nums else None,
            "price_month_eff_toman": nums[1] if len(nums) > 1 else None,
        })
    return out


mcp = FastMCP(
    name="eight-mcp",
    version="4.0.0",
    website_url="https://eightserver.com/mcp/",
    instructions=(
        f"پایگاه دانش رسمی {BRAND} ({BRAND_EN}) — نسخهٔ {SERVER_VERSION}. "
        f"همهٔ پاسخ‌ها فارسی و مبتنی بر منابع محلی است؛ قیمت‌ها تومان است و از هیچ منبع بیرونی استفاده نمی‌شود. "
        f"ابزارهای اصلی: جست‌وجو (search_docs، search_knowledge)، بستهٔ پاسخ مستند (get_answer_pack)، "
        f"مستندات (list_doc_topics، get_doc_page)، "
        f"محصولات و قیمت (list_products/get_pricing/estimate_cost/estimate_s3_cost/get_plan_details)، "
        f"مقایسه و پیشنهاد و کاربردها (compare_plans/recommend_plan/get_use_cases)، "
        f"راهنماها (get_setup_guide، get_quickstart)، عیب‌یابی (get_troubleshooting)، امنیت (get_security_checklist)، "
        f"مهاجرت (get_migration_guide)، مشخصات زیرساخت (get_server_specs)، فرایند خرید (get_ordering_info)، "
        f"نقشهٔ خدمات (get_services_overview)، اتصال کلاینت‌ها (get_mcp_usage)، کاتالوگ ابزارها (get_mcp_tools)، "
        f"آمار و تازگی کورپوس (get_knowledge_stats)، مقالات و آموزش‌ها (get_articles/get_tutorials)، "
        f"واژه‌نامه (get_glossary)، تغییرات (get_changelog)، لینک‌های رسمی (get_links)، پشتیبانی (get_support_channels)، "
        f"پرسش‌های متداول (get_faq)، مرجع API (get_api_reference)، "
        f"مقایسهٔ سرویس‌ها و استک ترکیبی (compare_services، estimate_stack_cost، get_s3_details)، "
        f"نقشهٔ کورپوس و راهنمای ابزارها (get_corpus_outline، list_faq_topics، get_tool_help)، "
        f"سلامت زنده و آمار مصرف (self_health، get_usage_stats، what_changed). "
        f"اگر پاسخ در پایگاه دانش نبود، صادقانه بگو و به تیکت پشتیبانی {BRAND} ارجاع بده. حدس نزن. "
        f"این سرور به‌طور رسمی در رجیستری MCP ثبت شده است: io.github.Raminbarati360/eight-mcp@4.0.0 — پرس‌وجوی عمومی: https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Raminbarati360"
    ),
)

# ---------- v1 tools (unchanged behaviour) ----------


@mcp.tool(annotations=_RO)
def search_docs(query: str, category: str | None = None) -> str:
    """جست‌وجوی زبانی در پایگاه دانش ایت‌سرور؛ ۳ تا ۵ قطعهٔ مرتبط با عنوان و متن برمی‌گرداند. / Search the EightServer knowledge base in Persian."""
    if not query or not query.strip():
        return "پرس‌وجوی خالی است؛ یک عبارت فارسی بنویسید، مثلاً «ساخت توکن API»."
    rows = _search(query, category)
    if not rows:
        q2 = fa_norm(query)
        rows = _search(q2)
    if not rows:
        return (
            "نتیجه‌ای برای این عبارت در پایگاه دانش ایت‌سرور یافت نشد. "
            + SUPPORT_FALLBACK
        )
    head = f"{len(rows)} قطعهٔ مرتبط در پایگاه دانش ایت‌سرور (نسخهٔ کورپوس {META.get('corpus_version', '-')}):"
    return head + "\n\n" + _fmt_rows(rows)


@mcp.tool(annotations=_RO)
def list_products() -> str:
    """فهرست محصولات ایت‌سرور با مشخصات کلیدی (NVMe، CPU/RAM اختصاصی، دیتاسنتر میلاد تهران). / List EightServer products with key specs."""
    lines = [f"محصولات رسمی {BRAND} — همه با دیسک NVMe و CPU/RAM اختصاصی در دیتاسنتر میلاد تهران:"]
    for p in FACTS["plans"]:
        label = f" ({p['label']})" if p.get("label") else ""
        lines.append(
            f"- سرور ابری {p['name']}{label}: {_fa(p['vcpu'])}vCPU، {_fa(p['ram_gb'])} گیگابایت رم، "
            f"{_fa(p['disk_gb'])} گیگابایت {p['disk']} — صفحهٔ رسمی: {p['url']}"
        )
    for s in FACTS["s3"]:
        lines.append(f"- {s['name']}: استوریج اشیای سازگار با S3 — صفحهٔ رسمی: {s['url']}")
    lines.append("مزیت‌ها: " + "؛ ".join(FACTS["promises"][:4]))
    lines.append(f"مقایسهٔ کامل پلن‌ها: {FACTS['links']['compare_plans']}")
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_pricing(product: str | None = None) -> str:
    """قیمت‌های رسمی تومانی پلن‌های ایت‌سرور، فقط از منابع خود ایت‌سرور. / Official toman pricing of EightServer plans."""
    prod = (product or "").strip().lower()
    lines = [f"قیمت‌های رسمی {BRAND} (تومان، به‌روزرسانی {FACTS['updated']}):"]
    want_cloud = prod in ("", "all", "cloud", "server", "vps", "سرور", "سرور ابری", "ابری")
    want_s3 = prod in ("", "all", "s3", "storage", "bucket", "باکت", "ذخیره", "ذخیره‌سازی", "s3 storage")
    if not (want_cloud or want_s3):
        return (
            "محصول موردنظر شناخته نشد. محصولات موجود: پلن‌های سرور ابری (C-Basic، C-Standard، C-Advanced، C-Pre-Pro) "
            "و فضای ابری S3. قیمت‌ها فقط از منابع رسمی ایت‌سرور نقل می‌شود."
        )
    if want_cloud:
        lines.append("## پلن‌های سرور ابری")
        for p in FACTS["plans"]:
            label = f" ({p['label']})" if p.get("label") else ""
            lines.append(
                f"- {p['name']}{label} — {_fa(p['vcpu'])}vCPU، {_fa(p['ram_gb'])} گیگابایت رم، {_fa(p['disk_gb'])} گیگابایت {p['disk']}: "
                f"{_fmt_toman(p['price_month_toman'])} تومان در ماه ({p['url']})"
            )
        lines.append("پلن‌های دوره‌ای با شرایط مناسب‌تر فقط در صفحهٔ هر محصول اعلام می‌شود.")
    if want_s3:
        lines.append("## فضای ابری S3")
        for s in FACTS["s3"]:
            lines.append(f"- {s['name']}: {s['price']} ({s['url']})")
    lines.append(
        "پرداخت کاملاً ریالی با فاکتور رسمی است و بدون نیاز به کارت ارزی انجام می‌شود؛ "
        "همیشه آخرین عدد صفحات رسمی ملاک است."
    )
    return "\n".join(lines)


GUIDE_KEYWORDS = [
    (("ssh", "کلید"), "ssh-key"),
    (("ssh",), "ssh"),
    (("اولین", "راه اندازی", "راه‌اندازی", "شروع", "first"), "first-server"),
    (("فایروال", "firewall", "ufw", "iptables", "پورت"), "firewall"),
    (("وب سرور", "وب‌سرور", "webserver", "nginx", "ssl"), "webserver"),
    (("وردپرس", "wordpress"), "wordpress"),
    (("rclone",), "rclone"),
    (("سند", "ایندکس", "جست وجو", "جست‌وجو", "search", "rag", "docs search"), "docs-search"),
    (("توکن", "token"), "token"),
    (("سرور", "vm", "ماشین مجازی"), "vm"),
    (("داکر", "docker", "کانتینر", "container", "compose"), "docker"),
    (("دامنه", "dns", "دی ان اس", "domain", "ssl گواهی", "certbot"), "dns"),
    (("بکاپ", "backup", "پشتیبان", "بازیابی", "restore"), "backup"),
    (("پایش", "مانیتور", "monitoring", "هشدار", "منابع"), "monitoring"),
    (("امنیت", "امنیت سرور", "security", "سخت‌سازی", "hardening"), "security"),
    (("مهاجرت", "انتقال", "migration", "جابه‌جایی", "خرید از جای دیگر"), "migration"),
]


def _match_guide(topic: str):
    t = fa_norm(topic)
    for keys, key in GUIDE_KEYWORDS:
        for k in keys:
            if fa_norm(k) in t:
                return key
    return None


@mcp.tool(annotations=_RO)
def get_setup_guide(topic: str, platform: str | None = None) -> str:
    """راهنمای گام‌به‌گام ایت‌سرور: اولین سرور، SSH و کلید، فایروال، وب‌سرور، وردپرس، داکر، دامنه و DNS، بکاپ و بازیابی، پایش و هشدار، امنیت، مهاجرت، rclone/S3، توکن API و ساخت سرور. / Step-by-step EightServer guides."""
    key = _match_guide(topic or "")
    if not key:
        return (
            "موضوع راهنما شناخته نشد. موضوع‌های موجود: اولین سرور، اتصال SSH، کلید SSH، فایروال، "
            "نصب وب‌سرور، وردپرس، داکر، اتصال دامنه و DNS، بکاپ و بازیابی، پایش و هشدار، "
            "امنیت سرور، مهاجرت، rclone به باکت، ارسال سند به جست‌وجوی اسناد، توکن API، ساخت سرور از API. "
            + SUPPORT_FALLBACK
        )
    g = GUIDES.get(key)
    if not g:
        return SUPPORT_FALLBACK
    note = ""
    if platform:
        note = f"\n\nیادداشت پلتفرم: راهنما برای «{platform}» اختصاصی‌سازی نشده است؛ گام‌ها عمومی و لینوکسی است."
    return f"# {g['title']}\n\n{g['md']}{note}"


API_SECTIONS = [
    (("توکن", "auth", "token"), "توکن‌های API"),
    (("ssh", "کلید"), "کلیدهای SSH"),
    (("پروژه", "project"), "پروژه‌ها"),
    (("سرور", "vm", "ماشین"), "ماشین مجازی"),
    (("باکت", "bucket", "s3", "ذخیره"), "باکت و کلیدهای ذخیره‌سازی"),
    (("جست وجو", "جست‌وجو", "search", "ایندکس", "سند"), "جست‌وجوی اسناد — مدیریت"),
    (("تیکت", "ticket"), "تیکت‌ها"),
    (("خطا", "error", "قرارداد"), "قراردادهای مشترک"),
]


@mcp.tool(annotations=_RO)
def get_api_reference(section: str | None = None) -> str:
    """خلاصهٔ مرجع API ایت‌سرور: احراز هویت Bearer، پروژه‌ها، ماشین مجازی، ذخیره‌سازی، جست‌وجو، تیکت‌ها و خطاها. / EightServer API reference summary."""
    if not section:
        return API_REFERENCE[:6000]
    s = fa_norm(section)
    target = None
    for keys, title in API_SECTIONS:
        for k in keys:
            if fa_norm(k) in s:
                target = title
                break
        if target:
            break
    if not target:
        return (
            "بخش مرجع شناخته نشد. بخش‌های موجود: توکن‌های API، کلیدهای SSH، پروژه‌ها، ماشین مجازی، "
            "باکت و کلیدهای ذخیره‌سازی، جست‌وجوی اسناد، تیکت‌ها، قراردادهای مشترک. "
            "مرجع کامل در مستندات: https://eightserver.com/docs/"
        )
    parts = API_REFERENCE.split("\n## ")
    for p in parts:
        if p.strip().startswith("## " + target) or p.strip().startswith(target):
            return "## " + p.strip()[:4000]
    return SUPPORT_FALLBACK


@mcp.tool(annotations=_RO)
def get_faq(topic: str | None = None) -> str:
    """پرسش‌های متداول فارسی ایت‌سرور (پلن‌ها، قیمت، SSH، داکر، دامنه، بکاپ، امنیت، مهاجرت، MCP و…). / Persian FAQ of EightServer."""
    if not topic:
        out = [f"**{x['question']}**\n{x['answer']}" for x in FAQ_ALL]
        return f"پرسش‌های متداول ایت‌سرور ({_fa(len(FAQ_ALL))} پرسش):\n\n" + "\n\n".join(out)
    t = fa_norm(topic)
    hits = []
    for x in FAQ_ALL:
        hay = fa_norm(x["topic"] + " " + x["question"] + " " + x["answer"])
        toks = [tk for tk in t.split() if len(tk) > 2]
        score = sum(1 for tk in toks if tk in hay)
        if score:
            hits.append((score, x))
    hits.sort(key=lambda a: -a[0])
    if not hits:
        return "سؤال مرتبطی یافت نشد. " + SUPPORT_FALLBACK
    out = [f"**{x['question']}**\n{x['answer']}" for _, x in hits[:3]]
    return "\n\n".join(out)


@mcp.tool(annotations=_RO)
def get_support_channels() -> str:
    """راه‌های ارتباط با پشتیبانی ایت‌سرور (تیکت فارسی ۲۴/۷، مشاورهٔ خرید، تماس و پیگیری سفارش). / EightServer support channels."""
    sp = FACTS["support"]
    lines = [
        f"راه‌های ارتباط با پشتیبانی {BRAND}:",
        f"- تیکت پشتیبانی فارسی ۲۴/۷ از {sp['ticket']}",
        f"- درخواست مشاورهٔ رایگان خرید: {sp['consult']}",
        f"- صفحهٔ تماس: {sp['contact']}",
        f"- پیگیری سفارش: {sp['track_order']}",
        f"- مستندات و راهنماها: {sp['learn']} و {sp['docs']}",
        f"- پرسش‌های متداول: {sp.get('answers', 'https://eightserver.com/answers/')}",
        "هشدار امنیتی: توکن API و کلید خصوصی SSH را هرگز در تیکت یا پیام نفرستید.",
    ]
    return "\n".join(lines)

# ---------- v2 tools: docs navigation ----------


@mcp.tool(annotations=_RO)
def list_doc_topics(category: str | None = None) -> str:
    """فهرست کامل مستندات ایت‌سرور بر اساس دسته؛ برای پیدا کردن عنوان مستند پیش از خواندن کامل. / List all knowledge-base topics by category."""
    groups = {}
    for (cat, _base), d in sorted(_DOCS.items()):
        groups.setdefault(cat, []).append(d["title"])
    if category:
        t = fa_norm(category)
        matched = {k: v for k, v in groups.items() if t in fa_norm(k) or fa_norm(k) in t}
        if not matched:
            return (
                "دستهٔ شناخته نشد. دسته‌های موجود: "
                + "، ".join(sorted(groups.keys()))
                + " — یا بدون دسته بپرسید."
            )
        groups = matched
    lines = [f"فهرست مستندات ایت‌سرور ({_fa(sum(len(v) for v in groups.values()))} عنوان):"]
    for cat in sorted(groups.keys()):
        lines.append(f"\n## {cat}")
        for title in groups[cat]:
            lines.append(f"- {title}")
    lines.append(
        "\nبرای خواندن کامل یک مستند از ابزار get_doc_page استفاده کنید؛ نسخهٔ وب: https://eightserver.com/docs/"
    )
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_doc_page(query: str) -> str:
    """خواندن کامل یک مستند پایگاه دانش با عبارت جست‌وجو؛ برای وقتی که قطعه‌های کوتاه کافی نیستند. / Read a full knowledge-base document by query."""
    if not query or not query.strip():
        return "عبارت جست‌وجو خالی است؛ مثلاً «احراز هویت» یا «باکت» یا «کلید SSH»."
    rows = _search(query)
    if not rows:
        rows = _search(fa_norm(query))
    if not rows:
        return "مستند مرتبطی یافت نشد. " + SUPPORT_FALLBACK
    top = rows[0]
    base = top["id"].rsplit("-c", 1)[0]
    key = (top["category"], base)
    d = _DOCS.get(key)
    if not d:
        return SUPPORT_FALLBACK
    body = "\n\n".join(t for _, t in d["parts"])
    if len(body) > 7000:
        body = body[:7000] + " …\n\nادامهٔ کامل مستند در نسخهٔ وب: " + DOCS_URL
    rel = [r["title"] for r in rows[1:4]]
    head = f"# {d['title']}\n\nمستندات ایت‌سرور — نسخهٔ وب این مستند: {DOCS_URL}"
    if rel:
        head += "\n\nمستندهای مرتبط: " + "؛ ".join(rel)
    return head + "\n\n" + body


# ---------- v2 tools: plans, pricing, recommendation ----------


@mcp.tool(annotations=_RO)
def compare_plans() -> str:
    """جدول مقایسهٔ پلن‌های سرور ابری ایت‌سرور با سناریوهای کاربرد پیشنهادی. / Compare EightServer cloud plans."""
    lines = [
        f"مقایسهٔ پلن‌های سرور ابری {BRAND} (تومان، به‌روزرسانی {FACTS['updated']}):",
        "",
        "| پلن | vCPU | رم | دیسک NVMe | قیمت ماهانه | صفحهٔ رسمی |",
        "|---|---|---|---|---|---|",
    ]
    for p in FACTS["plans"]:
        label = f" ({p['label']})" if p.get("label") else ""
        lines.append(
            f"| {p['name']}{label} | {_fa(p['vcpu'])} | {_fa(p['ram_gb'])} گیگابایت | {_fa(p['disk_gb'])} گیگابایت | "
            f"{_fmt_toman(p['price_month_toman'])} | {p['url']} |"
        )
    lines += [
        "",
        "## پیشنهاد سناریویی کوتاه",
        "- ربات تلگرام/بیلبورد کوچک: C-Basic",
        "- سایت وردپرسی یا فروشگاه متوسط: C-Standard",
        "- اپلیکیشن پرترافیک، دیتابیس جدی، چند سرویس هم‌زمان: C-Advanced",
        "- اجرای مدل، پردازش سنگین، پروژهٔ حیاتی: C-Pre-Pro (پریمیوم)",
        "",
        f"مقایسهٔ رسمی و به‌روز: {FACTS['links']['compare_plans']} — برای اطمینان، قیمت نهایی را از ابزار get_pricing یا صفحات رسمی بگیرید.",
    ]
    return "\n".join(lines)


SCENARIOS = [
    (("ربات", "بات", "bot", "تلگرام", "telegram", "بیلبورد", "automation"), {
        "plan": "C-Basic", "why": "ربات و اتوماسیون‌های سبک با مصرف ثابت، C-Basic کافی و اقتصادی است.",
    }),
    (("وردپرس", "wordpress", "سایت", "وبلاگ", "blog", "فرود", "landing"), {
        "plan": "C-Standard", "why": "وردپرس با چند افزونه و کش، رم و پردازندهٔ متوسط می‌خواهد؛ C-Standard تعادل خوبی است.",
    }),
    (("فروشگاه", "shop", "تجارت", "ecommerce", "ووکامرس", "woocommerce", "پرداخت"), {
        "plan": "C-Advanced", "why": "فروشگاه با ترافیک واقعی و دیتابیس فعال، منابع بالاتر و دیسک سریع می‌خواهد.",
    }),
    (("هوش مصنوعی", "ai", "llm", "مدل", "rag", "وکتور", "embedding", "دستیار"), {
        "plan": "C-Pre-Pro", "why": "استنتاج مدل و RAG پرمصرف است؛ با رم و vCPU بیشتر پاسخ پایدارتر می‌شود.",
    }),
    (("بازی", "game", "minecraft", "مایکرافت", "سرور بازی"), {
        "plan": "C-Advanced", "why": "سرور بازی به پردازنده و رم اختصاصی حساس است؛ C-Advanced نقطهٔ شروع معقول است.",
    }),
    (("معامله", "ترید", "trading", "ربات معامله"), {
        "plan": "C-Standard", "why": "ربات معامله به پایداری و تأخیر کم حساس است؛ پلن متوسط در دیتاسنتر میلاد تهران پاسخ می‌دهد.",
    }),
    (("آزمایش", "تست", "dev", "development", "پروژهٔ دانشجویی", "دانشجویی"), {
        "plan": "C-Basic", "why": "برای تست و یادگیری، شروع اقتصادی بهترین انتخاب است.",
    }),
    (("پرترافیک", "بازدید بالا", "high traffic", "agency", "آژانس", "چند سایت"), {
        "plan": "C-Pre-Pro", "why": "چند پروژهٔ هم‌زمان و بازدید بالا، منابع پریمیوم لازم دارد.",
    }),
]


@mcp.tool(annotations=_RO)
def recommend_plan(scenario: str, budget_toman: int | None = None) -> str:
    """پیشنهاد پلن بر اساس سناریوی پروژه و بودجهٔ ماهانهٔ تومانی؛ همراه با دلیل و لینک‌های رسمی. / Recommend an EightServer plan for a scenario."""
    t = fa_norm(scenario or "")
    if not t:
        return "سناریو را بنویسید؛ مثلاً «ربات تلگرام با چند هزار کاربر» یا «فروشگاه ووکامرس» یا «اجرای مدل زبانی»."
    matches = []
    for keys, rec in SCENARIOS:
        score = sum(1 for k in keys if fa_norm(k) in t)
        if score:
            matches.append((score, rec))
    if not matches:
        lines = [
            "سناریو با کلیدواژه‌های شناخته‌شده مطابق نشد. نمونه‌های قابل استفاده:",
            "- ربات تلگرام یا اتوماسیون سبک → C-Basic",
            "- سایت وردپرسی → C-Standard",
            "- فروشگاه یا اپلیکیشن فعال → C-Advanced",
            "- اجرای مدل زبانی، RAG، پروژهٔ سنگین → C-Pre-Pro (پریمیوم)",
            "",
            "برای انتخاب دقیق‌تر از مشاورهٔ رایگان استفاده کنید: " + FACTS["support"]["consult"],
        ]
        return "\n".join(lines)
    matches.sort(key=lambda a: -a[0])
    rec = matches[0][1]
    plan = next(p for p in FACTS["plans"] if p["name"] == rec["plan"])
    lines = [
        f"پیشنهاد {BRAND} برای «{scenario}»: پلن **{rec['plan']}**",
        f"- دلیل: {rec['why']}",
        f"- مشخصات: {_fa(plan['vcpu'])}vCPU، {_fa(plan['ram_gb'])} گیگابایت رم، {_fa(plan['disk_gb'])} گیگابایت دیسک NVMe",
        f"- قیمت ماهانه: {_fmt_toman(plan['price_month_toman'])} تومان ({plan['url']})",
    ]
    if budget_toman and budget_toman > 0:
        affordable = [p for p in FACTS["plans"] if p["price_month_toman"] <= budget_toman]
        if affordable:
            best = max(affordable, key=lambda p: (p["ram_gb"], p["vcpu"], p["disk_gb"]))
            lines.append(
                f"- با بودجهٔ {_fmt_toman(int(budget_toman))} تومان در ماه، گزینهٔ بهینه: **{best['name']}** "
                f"({_fmt_toman(best['price_month_toman'])} تومان) — {best['url']}"
            )
        else:
            lines.append(
                "- با این بودجه هیچ پلن ماهانه‌ای جور در نمی‌آید؛ پلن‌های دوره‌ای یا مقایسهٔ رسمی را ببینید: "
                + FACTS["links"]["compare_plans"]
            )
    lines.append(
        "توجه: پیشنهاد مبتنی بر پایگاه دانش رسمی است؛ قیمت نهایی و شرایط دوره‌ای فقط در صفحات رسمی ملاک است. "
        "برای تصمیم نهایی مشاورهٔ رایگان: " + FACTS["support"]["consult"]
    )
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def estimate_cost(plan: str = "all", months: int = 1) -> str:
    """برآورد هزینهٔ تومانی یک پلن در طول چند ماه (قیمت ماهانه × تعداد ماه)؛ صادقانه یادآوری می‌شود تخفیف‌های دوره‌ای فقط در صفحات رسمی است. / Estimate toman cost of a plan over N months."""
    try:
        m = max(1, min(36, int(months)))
    except (TypeError, ValueError):
        m = 1
    t = fa_norm(plan or "")
    if t in ("", "all", "همه", "همهٔ پلن‌ها"):
        lines = [f"برآورد هزینه برای {_fa(m)} ماه (قیمت ماهانه × {_fa(m)}):"]
        for p in FACTS["plans"]:
            total = p["price_month_toman"] * m
            lines.append(
                f"- {p['name']}: {_fmt_toman(total)} تومان (ماهانه {_fmt_toman(p['price_month_toman'])}) — {p['url']}"
            )
        lines.append(
            "نکته: اگر پلن دوره‌ای (۳ماهه/۶ماهه/سالانه) با تخفیف در صفحهٔ رسمی موجود باشد، همان قیمت ملاک است؛ "
            "این برآورد فقط ضرب سادهٔ قیمت ماهانه است."
        )
        return "\n".join(lines)
    name_map = {p["name"].lower(): p for p in FACTS["plans"]}
    aliases = {"basic": "c-basic", "standard": "c-standard", "advanced": "c-advanced", "premium": "c-pre-pro", "pre-pro": "c-pre-pro", "پریمیوم": "c-pre-pro"}
    key = t.replace(" ", "")
    p = name_map.get(key)
    if not p:
        alias_target = aliases.get(t) or aliases.get(key)
        if alias_target:
            p = name_map.get(alias_target)
    if not p:
        for pk, pv in name_map.items():
            if key in pk or pk in key:
                p = pv
                break
    if not p:
        return "پلن شناخته نشد. پلن‌ها: " + "، ".join(pv["name"] for pv in FACTS["plans"]) + " (یا «all» برای همه)"
    total = p["price_month_toman"] * m
    return (
        f"برآورد هزینهٔ {p['name']} برای {_fa(m)} ماه: {_fmt_toman(total)} تومان "
        f"(ماهانه {_fmt_toman(p['price_month_toman'])}) — {p['url']}\n"
        "نکته: قیمت پلن‌های دوره‌ای با تخفیف فقط در صفحهٔ رسمی محصول اعلام می‌شود."
    )


# ---------- v2 tools: troubleshooting, security, migration, specs, ordering ----------


@mcp.tool(annotations=_RO)
def get_troubleshooting(issue: str) -> str:
    """عیب‌یابی ساختاریافتهٔ مشکلات رایج سرور (SSH، دیسک، فایروال، DNS، SSL، پورت، وردپرس، ربات، OOM، 502 و…) با چک‌لیست و راه‌حل. / Structured troubleshooting for common server issues."""
    t = fa_norm(issue or "")
    if not t:
        return "مشکل را توصیف کنید؛ مثلاً «ssh وصل نمی‌شود» یا «دیسک پر شده» یا «502 می‌گیرم»."
    scored = []
    for s in TROUBLESHOOTING:
        hay = fa_norm(s["id"] + " " + s["title"] + " " + " ".join(s["keywords"]))
        toks = [tk for tk in t.split() if len(tk) > 2]
        score = sum(1 for tk in toks if tk in hay)
        score += sum(2 for k in s["keywords"] if fa_norm(k) in t)
        if score:
            scored.append((score, s))
    if not scored:
        return (
            "سناریوی آماده‌ای برای این مشکل پیدا نشد. سناریوهای موجود: "
            + "؛ ".join(s["title"] for s in TROUBLESHOOTING[:10])
            + " …\n" + SUPPORT_FALLBACK
        )
    scored.sort(key=lambda a: -a[0])
    s = scored[0][1]
    out = [f"# {s['title']}", "", f"**نشانه‌ها:** {s['symptoms']}", "", "**گام‌های بررسی:**"]
    for i, c in enumerate(s["checks"], 1):
        out.append(f"{_fa(i)}. {c}")
    out += ["", "**راه‌حل:**"]
    for f_ in s["fixes"]:
        out.append(f"- {f_}")
    out += ["", f"**چه زمانی تیکت بزنید:** {s['escalate']}"]
    if scored[1:]:
        out += ["", "سناریوهای مرتبط: " + "؛ ".join(x[1]["title"] for x in scored[1:3])]
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_security_checklist() -> str:
    """چک‌لیست امنیتی ایت‌سرور: SSH و کلید، فایروال، به‌روزرسانی، fail2ban، توکن‌ها و بکاپ. / EightServer security checklist."""
    g = GUIDES.get("security")
    body = g["md"] if g else ""
    head = (
        f"# چک‌لیست امنیت سرور {BRAND}\n\n"
        "ترتیب پیشنهادی اجرا: اول دسترسی امن (کلید)، بعد فایروال، بعد به‌روزرسانی خودکار، بعد fail2ban، "
        "و در پایان بهداشت توکن و بکاپ.\n\n"
    )
    tail = (
        "\n\n---\n\n"
        "**بهداشت داده:**\n"
        f"- مرجع توکن API: {DOCS_URL}authentication/\n"
        "- توکن‌ها و کلید خصوصی فقط در مدیر اسرار؛ در لاگ، کد، مخزن و تیکت هرگز.\n"
        "- بکاپ آزمایش‌شده خارج از سرور؛ راهنمای بکاپ را با get_setup_guide با موضوع «بکاپ» بگیرید.\n"
        f"- چک‌لیست وب مقالهٔ امنیت: https://eightserver.com/blog/server-security-checklist"
    )
    return head + body + tail


@mcp.tool(annotations=_RO)
def get_migration_guide(source: str | None = None) -> str:
    """راهنمای مهاجرت کم‌ریسک به سرور ابری ایت‌سرور از هر میزبان دیگری؛ با نکتهٔ اختصاصی برای نوع پروژه. / Migration guide to EightServer."""
    g = GUIDES.get("migration")
    if not g:
        return SUPPORT_FALLBACK
    out = [f"# {g['title']}", "", g["md"]]
    s = fa_norm(source or "")
    if s:
        notes = []
        if any(k in s for k in fa_norm("wordpress وردپرس wp").split()):
            notes.append(
                "وردپرس: بکاپ کامل فایل‌ها + export دیتابیس (mysqldump) + wp-config؛ افزونهٔ مهاجرت یا rsync؛ "
                "بعد تست روی مقصد با hosts و سپس تعویض DNS. مقالهٔ مرتبط: https://eightserver.com/blog/wordpress-on-vps"
            )
        if any(k in s for k in fa_norm("cpanel هاست اشتراکی shared").split()):
            notes.append(
                "هاست اشتراکی: از بکاپ‌ساز هاست فایل فشرده و dump دیتابیس بگیرید، با SFTP/rsync منتقل کنید و "
                "مجوزها را روی مقصد اصلاح کنید؛ نسخهٔ PHP را مطابق کنید."
            )
        if any(k in s for k in fa_norm("docker کانتینر container").split()):
            notes.append(
                "داکر: فایل‌های compose و حجم داده را منتقل کنید؛ ایمیج‌ها را روی مقصد دوباره pull بسازید؛ "
                "پورت‌ها و شبکه را یکسان نگه دارید."
            )
        if any(k in s for k in fa_norm("node python جنگو django لاراول laravel").split()):
            notes.append(
                "اپلیکیشن کدنویسی‌شده: مخزن کد را روی مقصد deploy کنید، متغیرهای محیطی را منتقل نکنید به‌صورت خُرد — "
                "در مدیر اسرار نگه دارید و فقط روی سرور ست کنید؛ وابستگی‌ها را از فایل قفل نصب کنید."
            )
        if notes:
            out.append("\n\n## یادداشت اختصاصی\n\n" + "\n\n".join(notes))
    out.append("\n\nبرای پروژهٔ بزرگ قبل از شروع با مشاورهٔ رایگان هم‌راستا شوید: " + FACTS["support"]["consult"])
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_server_specs() -> str:
    """مشخصات زیرساخت ایت‌سرور: دیتاسنتر میلاد تهران، NVMe، SLA، تحویل خودکار و پرداخت ریالی. / EightServer infrastructure specs."""
    infra = FACTS.get("infra", {})
    lines = [
        f"مشخصات زیرساخت {BRAND} ({BRAND_EN}):",
        f"- دیتاسنتر: {infra.get('datacenter', 'دیتاسنتر میلاد تهران')} — تأخیر کم برای کاربران ایران",
        f"- دیسک: NVMe در همهٔ پلن‌های C ({infra.get('disk_note', 'IOPS بالا و تأخیر پایین')})",
        f"- SLA آپ‌تایم: {infra.get('sla', '۹۹.۹٪')}",
        f"- تحویل: {infra.get('delivery', 'تحویل خودکار زیر ۵ دقیقه پس از پرداخت')}",
        "- پرداخت: ریالی با فاکتور رسمی؛ بدون نیاز به کارت ارزی",
        "- پشتیبانی: تیکتی فارسی ۲۴/۷",
        "- سیستمعامل‌ها: توزیع‌های لینوکس رایج (اوبونتو و دبیان و…)",
        "",
        "پلن‌ها (خلاصه):",
    ]
    for p in FACTS["plans"]:
        label = f" ({p['label']})" if p.get("label") else ""
        lines.append(
            f"- {p['name']}{label}: {_fa(p['vcpu'])}vCPU / {_fa(p['ram_gb'])} گیگابایت رم / {_fa(p['disk_gb'])} گیگابایت NVMe — "
            f"{_fmt_toman(p['price_month_toman'])} تومان در ماه"
        )
    lines.append(f"مقایسهٔ کامل: {FACTS['links']['compare_plans']}")
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_ordering_info(topic: str | None = None) -> str:
    """فرایند خرید و سفارش ایت‌سرور: انتخاب پلن، مشاوره، تحویل خودکار، پیگیری سفارش و فاکتور رسمی. / EightServer ordering process info."""
    t = fa_norm(topic or "")
    lines = [f"فرایند خرید در {BRAND}:"]
    lines += [
        "1. انتخاب پلن: با ابزار compare_plans و recommend_plan همین سرور ام‌سی‌پی یا مقایسهٔ رسمی " + FACTS["links"]["compare_plans"],
        "2. سفارش از صفحهٔ محصول (مثلاً " + FACTS["plans"][1]["url"] + ") یا درخواست مشاورهٔ رایگان " + FACTS["support"]["consult"],
        "3. پرداخت ریالی با فاکتور رسمی؛ بدون کارت ارزی.",
        "4. تحویل خودکار زیر ۵ دقیقه پس از پرداخت؛ اطلاعات ورود در پنل کاربری فعال می‌شود.",
        "5. پیگیری وضعیت سفارش: " + FACTS["support"]["track_order"],
    ]
    if any(k in t for k in fa_norm("فاکتور invoice رسمی مالی").split()):
        lines += [
            "",
            "## فاکتور رسمی",
            "- در فرایند پرداخت، درخواست فاکتور رسمی را ثبت کنید؛ مشخصات حقوقی را دقیق وارد کنید.",
            "- سوابق مالی و فاکتورها از پنل کاربری قابل دریافت است.",
        ]
    if any(k in t for k in fa_norm("پرداخت payment کارت wallet کیف").split()):
        lines += [
            "",
            "## پرداخت",
            "- پرداخت کاملاً ریالی است (درگاه بانکی داخلی) و نیازی به ارز یا کارت خارجی نیست.",
            "- اگر پرداخت ثبت شد اما تحویل نشد، از پیگیری سفارش وضعیت را ببینید و در صورت نیاز تیکت بزنید.",
        ]
    if any(k in t for k in fa_norm("عودت پول refund لغو کنسل cancel").split()):
        lines += [
            "",
            "## تغییر یا لغو",
            "- شرایط دقیق تغییر پلن و لغو در پنل کاربری و صفحات رسمی ملاک است؛ برای مورد خاص تیکت بزنید تا راهنمایی دقیق شود.",
        ]
    lines += [
        "",
        "نکتهٔ امنیتی: اطلاعات ورود و رمزها را در تیکت نفرستید؛ پشتیبانی هرگز توکن یا رمز نمی‌خواهد.",
        "مشاورهٔ خرید: " + FACTS["support"]["consult"] + " — صفحهٔ تماس: " + FACTS["support"]["contact"],
    ]
    return "\n".join(lines)


# ---------- v2 tools: MCP self-usage, articles, tutorials, glossary, changelog, links ----------


MCP_CLIENTS = [
    (("claude", "کلود", "claude desktop"), "claude"),
    (("cursor", "کورسور"), "cursor"),
    (("vs code", "vscode", "وی اس کد", "وی‌اس‌کد", "copilot"), "vscode"),
    (("windsurf", "ویندسرف"), "windsurf"),
    (("gemini", "جمنای", "جمینای"), "gemini"),
    (("claude code", "خط فرمان", "cli", "ترمینال"), "claude-code"),
]


def _mcp_usage_text(client: str | None = None) -> str:
    t = fa_norm(client or "")
    which = None
    for keys, k in MCP_CLIENTS:
        if any(fa_norm(kk) in t for kk in keys):
            which = k
            break
    endpoint = MCP_ENDPOINT
    generic = (
        "# اتصال به سرور ام‌سی‌پی " + BRAND + "\n\n"
        "- **آدرس (ترنسپورت Streamable HTTP):** " + endpoint + "\n"
        "- **سلامت سرویس:** " + MCP_HEALTH + "\n"
        "- **صفحهٔ رسمی و مستندات اتصال:** " + MCP_LANDING + "\n"
        "- **بدون نصب و بدون توکن؛** محدودیت مصرف ۳۰ درخواست در دقیقه برای هر IP.\n"
        + "- ابزارها (" + _fa(len(MCP_SELF.get("tools", [])) or 32) + "): "
        + "، ".join(t["name"] for t in MCP_SELF.get("tools", [])) + "\n"
        + "- فهرست کامل منابع و قالب‌های پرامپت: ابزار get_mcp_tools.\n"
    )
    configs = {
        "claude": (
            "## Claude Desktop\n\n"
            "تنظیمات ← Developer ← Edit Config ← افزودن بلوک زیر به `claude_desktop_config.json` و ری‌استارت:\n\n"
            "```json\n"
            '{"mcpServers": {"eight-mcp": {"url": "' + endpoint + '"}}}\n'
            "```\n"
        ),
        "cursor": (
            "## Cursor\n\n"
            "Settings ← MCP & Integrations ← Add MCP Server، یا فایل `.cursor/mcp.json`:\n\n"
            "```json\n"
            '{"mcpServers": {"eight-mcp": {"url": "' + endpoint + '"}}}\n'
            "```\n"
        ),
        "vscode": (
            "## VS Code (GitHub Copilot)\n\n"
            "فایل `.vscode/mcp.json`:\n\n"
            "```json\n"
            '{"servers": {"eight-mcp": {"type": "http", "url": "' + endpoint + '"}}}\n'
            "```\n"
        ),
        "claude-code": (
            "## Claude Code (خط فرمان)\n\n"
            "```bash\n"
            "claude mcp add --transport http eight-mcp " + endpoint + "\n"
            "```\n"
        ),
        "windsurf": (
            "## Windsurf\n\n"
            "Settings ← Cascade ← MCP Servers ← Manage، یا فایل `~/.codeium/windsurf/mcp_config.json` و سپس ری‌استارت:\n\n"
            "```json\n"
            '{"mcpServers": {"eight-mcp": {"serverUrl": "' + endpoint + '"}}}\n'
            "```\n"
        ),
        "gemini": (
            "## Gemini CLI\n\n"
            "فایل `.gemini/settings.json`:\n\n"
            "```json\n"
            '{"mcpServers": {"eight-mcp": {"httpUrl": "' + endpoint + '"}}}\n'
            "```\n"
        ),
    }
    head = generic
    if which:
        return head + "\n" + configs[which]
    out = [head, "## بلوک کانفیگ همهٔ کلاینت‌ها", ""]
    out.extend(configs.values())
    out.append(
        "بعد از اتصال تست کنید: «قیمت سرور ابری C-Standard چند است؟» — پاسخ باید با دادهٔ رسمی ایت‌سرور بیاید. "
        "راهنمای تصویری کامل: " + MCP_LANDING + "connect-claude-cursor"
    )
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_articles(topic: str | None = None) -> str:
    """فهرست مقالات رسمی ایت‌سرور (بخش ام‌سی‌پی و بلاگ) با لینک؛ برای ارجاع دادن کاربر به منبع درست. / List official EightServer articles with links."""
    items = list(ARTICLES.get("mcp_articles", []))
    blog = list(ARTICLES.get("blog_articles", []))
    t = fa_norm(topic or "")
    def _fmt_group(title, rows, n=None):
        out = [f"## {title}"]
        for a in (rows[:n] if n else rows):
            d = f" — {a['desc']}" if a.get("desc") else ""
            out.append(f"- {a['title']}: {a['url']}{d}")
        return out
    if not t:
        out = ["مقالات رسمی " + BRAND + " (همه با لینک رسمی):", ""]
        out += _fmt_group("مقالات بخش ام‌سی‌پی", items)
        out += _fmt_group("مقالات بلاگ (گزیده)", blog[:8])
        out += [
            "",
            f"مقالهٔ کامل بلاگ: {_fa(len(blog))} عنوان — با ابزار search_docs موضوع بدهید یا صفحهٔ بلاگ را ببینید.",
        ]
        return "\n".join(out)
    def _hits(rows):
        hs = []
        for a in rows:
            hay = fa_norm(a["title"] + " " + a.get("desc", "") + " " + a["slug"])
            toks = [tk for tk in t.split() if len(tk) > 2]
            if any(tk in hay for tk in toks):
                hs.append(a)
        return hs
    m_hits = _hits(items)
    b_hits = _hits(blog)
    if not m_hits and not b_hits:
        return "مقالهٔ مرتبطی یافت نشد؛ با عبارت دیگری امتحان کنید یا از search_docs در پایگاه دانش بپرسید."
    out = ["مقالات مرتبط ایت‌سرور:", ""]
    if m_hits:
        out += _fmt_group("بخش ام‌سی‌پی", m_hits)
    if b_hits:
        out += _fmt_group("بلاگ", b_hits[:5])
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_tutorials(topic: str | None = None) -> str:
    """فهرست آموزش‌های عملی ایت‌سرور (tutorials) با لینک. / List EightServer practical tutorials with links."""
    tut = list(ARTICLES.get("tutorials", []))
    if not tut:
        return "فهرست آموزش‌ها در پایگاه دانش این نسخه موجود نیست؛ صفحهٔ آموزش‌ها: https://eightserver.com/learn"
    t = fa_norm(topic or "")
    out = [f"آموزش‌های عملی {BRAND} ({_fa(len(tut))} آموزش):", ""]
    if t:
        toks = [tk for tk in t.split() if len(tk) > 2]
        tut = [a for a in tut if any(tk in fa_norm(a["title"] + " " + a["slug"]) for tk in toks)] or list(ARTICLES.get("tutorials", []))
    for a in tut[:12]:
        out.append(f"- {a['title']}: {a['url']}")
    if len(ARTICLES.get("tutorials", [])) > 12:
        out.append(f"\n… و {_fa(len(ARTICLES['tutorials']) - 12)} آموزش دیگر؛ صفحهٔ کامل: https://eightserver.com/learn")
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_glossary(term: str | None = None) -> str:
    """واژه‌نامهٔ فارسی اصطلاحات فنی (MCP، NVMe، SLA، RAG، S3، داکر، فایروال و…). / Persian glossary of technical terms."""
    if not term:
        out = [f"واژه‌نامهٔ ایت‌سرور ({_fa(len(GLOSSARY))} واژه):", ""]
        for k, v in sorted(GLOSSARY.items()):
            out.append(f"- **{v['fa']}**: {v['def'][:140]}…")
        out.append("\nبرای شرح کامل یک واژه، نام آن را بپرسید؛ مثلاً get_glossary('RAG').")
        return "\n".join(out)
    t = fa_norm(term)
    hits = [(k, v) for k, v in GLOSSARY.items() if fa_norm(k) in t or t in fa_norm(k) or any(w and fa_norm(w) in t for w in v["fa"].split())]
    if not hits:
        return "واژه یافت نشد؛ واژه‌های موجود: " + "؛ ".join(v["fa"] for v in list(GLOSSARY.values())[:12]) + " …"
    out = []
    for k, v in hits[:3]:
        out.append(f"**{v['fa']}** ({k})\n{v['def']}")
    return "\n\n".join(out)


@mcp.tool(annotations=_RO)
def get_changelog() -> str:
    """تغییرات اخیر API و مستندات ایت‌سرور. / Recent changes of the EightServer API and docs."""
    rows = _search("تغییرات نسخه مستندات", category="changelog") or _search("changelog تغییرات")
    if not rows:
        return "رکورد تغییرات در پایگاه دانش یافت نشد؛ نسخهٔ وب: https://eightserver.com/docs/changelog/"
    body = "\n\n---\n\n".join(r["body_md"][:2000] for r in rows)
    return "تغییرات API و مستندات ایت‌سرور:\n\n" + body + f"\n\nنسخهٔ کامل: https://eightserver.com/docs/changelog/"


@mcp.tool(annotations=_RO)
def get_links(page: str | None = None) -> str:
    """نقشهٔ لینک‌های رسمی ایت‌سرور برای استناد درست: صفحات کلیدی، مستندات، مقالات ام‌سی‌پی. / Official EightServer links map for proper citations."""
    t = fa_norm(page or "")
    key = ARTICLES.get("key_pages", [])
    out = [f"لینک‌های رسمی {BRAND}:"]
    pool = []
    for p in key:
        pool.append((p["title"], p["url"]))
    for a in ARTICLES.get("mcp_articles", []):
        pool.append(("مقاله: " + a["title"], a["url"]))
    for d in ARTICLES.get("docs_pages", []):
        pool.append(("مستند: " + d["title"], d["url"]))
    if t:
        toks = [tk for tk in t.split() if len(tk) > 2]
        pool = [x for x in pool if any(tk in fa_norm(x[0] + " " + x[1]) for tk in toks)] or pool[:8]
    for title, url in pool[:20]:
        out.append(f"- {title}: {url}")
    return "\n".join(out)


# ---------- v3 tools: federated search, answer pack, use cases, plan details, S3 cost, quickstart, services, self-catalog, stats ----------


@mcp.tool(annotations=_RO)
def search_knowledge(query: str) -> str:
    """جست‌وجوی یکپارچه در همهٔ منابع پایگاه دانش ایت‌سرور: مستندات، پرسش‌های متداول، واژه‌نامه، راهنماها، عیب‌یابی و مقالات. / Federated search across all EightServer knowledge sources."""
    q = _cap(query)
    if not q:
        return "عبارت جست‌وجو خالی است؛ مثلاً «توکن API» یا «بکاپ» یا «قیمت S3»."
    sections = []
    docs = _search(q) or _search(fa_norm(q))
    if docs:
        sections.append("## مستندات\n\n" + _fmt_rows(docs[:3], max_chars=800))
    t = fa_norm(q)
    toks = [tk for tk in t.split() if len(tk) > 2]
    if toks:
        faq_hits = []
        for x in FAQ_ALL:
            hay = fa_norm(x["topic"] + " " + x["question"] + " " + x["answer"])
            score = sum(1 for tk in toks if tk in hay)
            if score:
                faq_hits.append((score, x))
        faq_hits.sort(key=lambda a: -a[0])
        if faq_hits:
            sections.append(
                "## پرسش‌های متداول\n\n"
                + "\n\n".join(f"**{x['question']}**\n{x['answer'][:600]}" for _, x in faq_hits[:2])
            )
        g_hits = [
            (k, v)
            for k, v in GLOSSARY.items()
            if any(tk in fa_norm(k + " " + v["fa"] + " " + v["def"]) for tk in toks)
        ]
        if g_hits:
            sections.append(
                "## واژه‌نامه\n\n"
                + "\n\n".join(f"**{v['fa']}** ({k}): {v['def'][:300]}" for k, v in g_hits[:2])
            )
        ts_hits = []
        for s in TROUBLESHOOTING:
            hay = fa_norm(s["id"] + " " + s["title"] + " " + " ".join(s["keywords"]))
            if any(tk in hay for tk in toks):
                ts_hits.append(s)
        if ts_hits:
            sections.append(
                "## عیب‌یابی\n\n"
                + "\n".join(f"- {s['title']}" for s in ts_hits[:3])
                + "\n\n(جزئیات کامل با ابزار get_troubleshooting)"
            )
        pool = (
            list(ARTICLES.get("mcp_articles", []))
            + list(ARTICLES.get("blog_articles", []))
            + list(ARTICLES.get("tutorials", []))
        )
        art_hits = [
            a for a in pool
            if any(tk in fa_norm(a["title"] + " " + a.get("desc", "") + " " + a["slug"]) for tk in toks)
        ]
        if art_hits:
            sections.append(
                "## مقالات و آموزش‌ها\n\n"
                + "\n".join(f"- {a['title']}: {a['url']}" for a in art_hits[:4])
            )
        gk = _match_guide(q)
        if gk and GUIDES.get(gk):
            g = GUIDES[gk]
            sections.append(
                "## راهنمای گام‌به‌گام\n\n"
                + f"- {g['title']} — متن کامل با ابزار get_setup_guide و موضوع «{gk}»."
            )
    if not sections:
        return (
            f"در هیچ‌یک از منابع پایگاه دانش نتیجه‌ای برای «{q}» یافت نشد. "
            + SUPPORT_FALLBACK
        )
    head = (
        f"نتایج جست‌وجوی یکپارچه برای «{q}» "
        f"(نسخهٔ کورپوس {META.get('corpus_version', '-')}):"
    )
    return head + "\n\n" + "\n\n".join(sections)


@mcp.tool(annotations=_RO)
def get_answer_pack(question: str) -> str:
    """بستهٔ پاسخ ضدتوهم: بهترین شواهد از کورپوس رسمی + فهرست لینک‌های رسمی برای استناد؛ مناسب پاسخ‌دهی بهینه برای موتورهای مولد (GEO). / Source-backed answer pack with official citations."""
    q = _cap(question)
    if not q:
        return "پرسش را بنویسید؛ مثلاً «محدودیت سرور ام‌سی‌پی چقدر است؟»"
    docs = _search(q) or _search(fa_norm(q))
    t = fa_norm(q)
    toks = [tk for tk in t.split() if len(tk) > 2]
    faq_hits = []
    if toks:
        for x in FAQ_ALL:
            hay = fa_norm(x["topic"] + " " + x["question"] + " " + x["answer"])
            score = sum(1 for tk in toks if tk in hay)
            if score:
                faq_hits.append((score, x))
        faq_hits.sort(key=lambda a: -a[0])
    if not docs and not faq_hits:
        return (
            "شواهد کافی برای این پرسش در پایگاه دانش رسمی نیست؛ صادقانه بگویید پاسخ ثبت نشده و "
            "به تیکت پشتیبانی ایت‌سرور ارجاع دهید. " + SUPPORT_FALLBACK
        )
    out = [f"بستهٔ پاسخ برای «{q}» — فقط بر پایهٔ منابع رسمی ایت‌سرور:", ""]
    if docs:
        top = docs[0]
        body = top["body_md"][:1800]
        hp = " > ".join(top.get("heading_path") or [])
        out.append("## شواهد اصلی (مستندات)\n\n### " + top["title"] + "\nمسیر: " + hp + "\n\n" + body)
        if len(docs) > 1:
            out.append("\nمستندهای پشتیبان: " + "؛ ".join(r["title"] for r in docs[1:3]))
    if faq_hits:
        out.append(
            "\n## نکات تکمیلی (پرسش‌های متداول)\n\n"
            + "\n\n".join(f"**{x['question']}**\n{x['answer'][:500]}" for _, x in faq_hits[:2])
        )
    out.append("\n## منابع رسمی برای استناد")
    cited = []
    if docs:
        cited.append(("مستندات ایت‌سرور", DOCS_URL))
    if "mcp" in t or any(k in t for k in fa_norm("ام سی پی ام‌سی‌پی ایجنت دستیار").split()):
        cited.append(("هاب ام‌سی‌پی ایت‌سرور", MCP_LANDING))
    for a in ARTICLES.get("mcp_articles", []):
        if any(tk in fa_norm(a["title"] + " " + a["slug"]) for tk in toks):
            cited.append(("مقاله: " + a["title"], a["url"]))
    for p in FACTS["plans"]:
        if p["name"].lower() in t:
            cited.append(("صفحهٔ محصول " + p["name"], p["url"]))
    for s in FACTS.get("s3", []):
        if any(tk in fa_norm(s["name"]) for tk in toks):
            cited.append((s["name"], s["url"]))
    cited.append(("پرسش‌های متداول", FACTS["support"].get("answers", SITE + "/answers/")))
    seen, uniq = set(), []
    for title, url in cited:
        if url not in seen:
            seen.add(url)
            uniq.append((title, url))
    for title, url in uniq[:6]:
        out.append(f"- {title}: {url}")
    out.append(
        "\nقاعدهٔ پاسخ: هر عدد و ادعا فقط از شواهد بالا؛ اگر شاهد ندارید «نیازمند تأیید» بنویسید و حدس نزنید."
    )
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_use_cases(scenario: str | None = None) -> str:
    """کارت‌های کاربرد عملی سرور ابری ایت‌سرور بر اساس سناریو با پلن پیشنهادی، گام‌های اولیه و لینک‌های رسمی. / Practical EightServer use-case cards."""
    t = fa_norm(scenario or "")
    if not t:
        out = [f"کارت‌های کاربرد {BRAND} ({_fa(len(USE_CASES))} سناریو):", ""]
        for c in USE_CASES:
            out.append(f"- **{c['title']}** → پلن {c['plan']} — {c['why'][:110]}…")
        out.append("\nبرای کارت کامل، سناریو را بنویسید؛ مثلاً get_use_cases('ربات تلگرام').")
        return "\n".join(out)
    scored = []
    for c in USE_CASES:
        score = sum(2 for k in c["keywords"] if fa_norm(k) in t)
        if score:
            scored.append((score, c))
    if not scored:
        return (
            "سناریو شناخته نشد. سناریوهای موجود: "
            + "؛ ".join(c["title"] for c in USE_CASES)
            + "\n" + SUPPORT_FALLBACK
        )
    scored.sort(key=lambda a: -a[0])
    c = scored[0][1]
    plan = next((p for p in FACTS["plans"] if p["name"] == c["plan"]), None)
    out = [f"# کارت کاربرد: {c['title']}", "", f"**چرا این پلن؟** {c['why']}", ""]
    if plan:
        label = f" ({plan['label']})" if plan.get("label") else ""
        out.append(
            f"**پلن پیشنهادی {plan['name']}{label}:** {_fa(plan['vcpu'])}vCPU، "
            f"{_fa(plan['ram_gb'])} گیگابایت رم، {_fa(plan['disk_gb'])} گیگابایت NVMe — "
            f"{_fmt_toman(plan['price_month_toman'])} تومان در ماه ({plan['url']})"
        )
    out.append("\n**گام‌های اولیه:**")
    for i, s in enumerate(c["first_steps"], 1):
        out.append(f"{_fa(i)}. {s}")
    if c.get("guide_key"):
        out.append(f"\n**راهنمای کامل:** ابزار get_setup_guide با موضوع «{c['guide_key']}»")
    for label, url in c.get("links", []):
        out.append(f"- {label}: {url}")
    out.append("\nبرای تصمیم نهایی مشاورهٔ رایگان: " + FACTS["support"]["consult"])
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_plan_details(plan: str) -> str:
    """مشخصات کامل یک پلن ایت‌سرور: منابع، قیمت ماهانه و دوره‌ای، کاربردهای مناسب، لینک سفارش و راهنماهای مرتبط. / Full details of one EightServer plan."""
    p = _resolve_plan(plan)
    if not p:
        return (
            "پلن شناخته نشد. پلن‌ها: "
            + "، ".join(x["name"] for x in FACTS["plans"])
            + " — یا از ابزار compare_plans برای مقایسهٔ کامل استفاده کنید."
        )
    label = f" ({p['label']})" if p.get("label") else ""
    best_for = [c["title"] for c in USE_CASES if c["plan"] == p["name"]]
    if not best_for:
        best_for = {
            "C-Basic": ["ربات و اتوماسیون سبک", "تست و یادگیری"],
            "C-Standard": ["سایت وردپرسی", "ربات معامله"],
            "C-Advanced": ["فروشگاه و اپلیکیشن فعال", "سرور بازی"],
            "C-Pre-Pro": ["هوش مصنوعی و RAG", "پروژهٔ پرترافیک"],
        }.get(p["name"], [])
    out = [
        f"# پلن {p['name']}{label}",
        "",
        f"- منابع: {_fa(p['vcpu'])} vCPU | {_fa(p['ram_gb'])} گیگابایت رم | {_fa(p['disk_gb'])} گیگابایت {p['disk']}",
        f"- قیمت ماهانه: {_fmt_toman(p['price_month_toman'])} تومان ({p['url']})",
        f"- برآورد {_fa(3)}ماهه بدون تخفیف دوره‌ای: {_fmt_toman(p['price_month_toman'] * 3)} تومان — تخفیف‌های دوره‌ای فقط در صفحهٔ رسمی اعلام می‌شود.",
        "- مناسب برای: " + "، ".join(best_for),
        "",
        "**راهنماهای مرتبط:** اولین راه‌اندازی، کلید SSH، فایروال، امنیت و بکاپ — همه با ابزار get_setup_guide.",
        "**مقایسهٔ کامل پلن‌ها:** " + FACTS["links"]["compare_plans"],
        "قیمت نهایی و شرایط فقط در صفحات رسمی ملاک است.",
    ]
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def estimate_s3_cost(size_gb: int = 10, months: int = 3) -> str:
    """برآورد هزینهٔ فضای ابری S3 ایت‌سرور بر اساس ظرفیت و مدت اشتراک، فقط بر پایهٔ پلن‌های رسمی. / Estimate EightServer S3 storage cost by size and duration."""
    try:
        gb = max(1, min(5000, int(size_gb)))
    except (TypeError, ValueError):
        gb = 10
    try:
        m = max(1, min(36, int(months)))
    except (TypeError, ValueError):
        m = 3
    plans = _parse_s3_prices()
    small = next((s for s in plans if "10GB" in (s.get("capacity") or "")), None)
    general = next((s for s in plans if "10GB" not in (s.get("capacity") or "")), None)
    chosen = small if (gb <= 10 and small and small.get("price_3mo_toman")) else general
    if not chosen or not chosen.get("price_3mo_toman"):
        return (
            "قیمت رسمی فضای ابری S3 در پایگاه دانش قابل خواندن نیست؛ صفحهٔ محصولات و تیکت پشتیبانی ملاک است. "
            + SUPPORT_FALLBACK
        )
    periods = max(1, -(-m // 3))
    est = chosen["price_3mo_toman"] * periods
    lines = [
        f"برآورد هزینهٔ فضای ابری S3 برای {_fa(gb)} گیگابایت و {_fa(m)} ماه:",
        f"- پلن رسمی مطابق ظرفیت: {chosen['name']} — {chosen['price_text']}",
        f"- برآورد کل: {_fmt_toman(est)} تومان ({_fa(periods)} دورهٔ ۳ماهه)",
        f"- صفحهٔ رسمی: {chosen['url']}",
        "توجه: قیمت‌های دوره‌ای و ظرفیت دقیق پلن عمومی فقط در صفحات رسمی ایت‌سرور ملاک است؛ "
        "برای ظرفیت سفارشی از تیکت پشتیبانی بپرسید. این ابزار عددی خارج از منابع رسمی نمی‌سازد.",
    ]
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_quickstart(plan: str | None = None) -> str:
    """مسیر شروع سریع کامل ایت‌سرور در پنج گام: سفارش، پنل کاربری، توکن API، اتصال SSH و اولین پیکربندی امن. / Full quickstart path on EightServer."""
    p = _resolve_plan(plan)
    plan_note = (
        f"پلن {p['name']} ({p['url']})" if p
        else "مقایسهٔ پلن‌ها: " + FACTS["links"]["compare_plans"]
    )
    steps = [
        (
            "۱. سفارش و تحویل خودکار",
            "انتخاب پلن: " + plan_note + "؛ پرداخت ریالی با فاکتور رسمی و تحویل خودکار زیر ۵ دقیقه پس از پرداخت.",
        ),
        (
            "۲. ورود به پنل کاربری",
            "اطلاعات ورود پس از تحویل در پنل فعال می‌شود: " + FACTS.get("links", {}).get("panel", "https://panel.eightserver.com/"),
        ),
        (
            "۳. توکن API (برای اتوماسیون و ایجنت‌ها)",
            "ساخت توکن در بخش امنیت پروژه؛ مرجع: " + DOCS_URL + "authentication/ — توکن فقط در مدیر اسرار نگه دارید.",
        ),
        (
            "۴. اتصال امن با SSH و کلید",
            "ابتدا کلید عمومی را ثبت کنید و بعد وصل شوید؛ ابزار get_setup_guide با موضوع «کلید ssh» راهنمای کامل را می‌دهد.",
        ),
        (
            "۵. اولین پیکربندی امن",
            "به‌روزرسانی سیستم، فایروال، کاربر غیر ریشه و بکاپ خودکار؛ ابزار get_security_checklist چک‌لیست کامل را می‌دهد.",
        ),
    ]
    out = [f"مسیر شروع سریع {BRAND}:", ""]
    for title, body in steps:
        out.append(f"## {title}\n{body}")
    out.append("\nمستندات کامل: " + DOCS_URL + " — پشتیبانی فارسی ۲۴/۷ از پنل کاربری.")
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_services_overview() -> str:
    """نقشهٔ کامل خدمات ایت‌سرور: سرور ابری NVMe، فضای ابری S3، جست‌وجوی اسناد، API رسمی، سرور ام‌سی‌پی، مستندات و آموزش‌ها — با لینک رسمی. / Map of all EightServer services with official links."""
    lines = [f"خدمات {BRAND} ({BRAND_EN}):", "", "## زیرساخت"]
    for p in FACTS["plans"]:
        label = f" ({p['label']})" if p.get("label") else ""
        lines.append(
            f"- سرور ابری {p['name']}{label}: {_fa(p['vcpu'])}vCPU / {_fa(p['ram_gb'])} گیگابایت رم / "
            f"{_fa(p['disk_gb'])} گیگابایت NVMe — {p['url']}"
        )
    for s in FACTS.get("s3", []):
        lines.append(f"- {s['name']}: {s['price']} — {s['url']}")
    lines += [
        "## پلتفرم",
        f"- مستندات رسمی و مرجع API: {DOCS_URL}",
        f"- سرور ام‌سی‌پی برای دستیارهای هوش مصنوعی (رایگان و فقط‌خواندنی): {MCP_LANDING} — endpoint: {MCP_ENDPOINT}",
        f"- پرسش‌های متداول: {FACTS['support'].get('answers', SITE + '/answers/')}",
        "- آموزش‌های عملی: https://eightserver.com/learn",
        f"- هاب مقالات ام‌سی‌پی: {MCP_LANDING}",
        "## پشتیبانی",
        f"- تیکت فارسی ۲۴/۷: {FACTS['support']['ticket']}",
        f"- مشاورهٔ رایگان خرید: {FACTS['support']['consult']}",
        "",
        "همهٔ سرویس‌ها با پرداخت ریالی و فاکتور رسمی؛ زیرساخت در دیتاسنتر میلاد تهران.",
    ]
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_mcp_tools() -> str:
    """کاتالوگ خودتوصیفی همین سرور ام‌سی‌پی: ابزارها، منابع، پرامپت‌ها، آدرس endpoint و محدودیت‌ها؛ برای کشف قابلیت‌ها توسط ایجنت‌ها. / Self-describing catalog of this MCP server."""
    tools = MCP_SELF.get("tools", [])
    res = MCP_SELF.get("resources", [])
    pr = MCP_SELF.get("prompts", [])
    out = [f"کاتالوگ سرور ام‌سی‌پی {BRAND} — نسخهٔ {SERVER_VERSION}:", ""]
    out.append(f"- endpoint: {MCP_SELF.get('endpoint', MCP_ENDPOINT)}")
    out.append(f"- ترنسپورت: {MCP_SELF.get('transport', 'Streamable HTTP')} — {MCP_SELF.get('auth', '')}")
    out.append(f"- محدودیت مصرف: {MCP_SELF.get('rate_limit', '')}")
    reg = MCP_SELF.get("registry")
    if reg:
        out.append(
            "- ثبت رسمی: رجیستری رسمی MCP — `" + str(reg.get("name", "")) + "` نسخهٔ "
            + str(reg.get("version", "")) + " (" + str(reg.get("status", "")) + ") — پرس‌وجو: "
            + str(reg.get("query", ""))
        )
    out.append(f"\n## ابزارها ({_fa(len(tools))})")
    for t in tools:
        out.append(f"- `{t['name']}` — {t['desc']}")
    out.append(f"\n## منابع ({_fa(len(res))})")
    for r in res:
        out.append(f"- `{r['uri']}` — {r['desc']}")
    out.append(f"\n## قالب‌های پرامپت ({_fa(len(pr))})")
    for p in pr:
        out.append(f"- `{p['name']}` — {p['desc']}")
    out.append(
        "\nهمهٔ پاسخ‌ها فقط از کورپوس رسمی ایت‌سرور ساخته می‌شوند؛ اگر داده‌ای نبود، ابزارها صادقانه "
        "می‌گویند و به تیکت پشتیبانی ارجاع می‌دهند."
    )
    return "\n".join(out)


def _stats_dict() -> dict:
    docs_rows = 0
    try:
        with open(os.path.join(KNOWLEDGE, "docs.jsonl"), encoding="utf-8") as f:
            docs_rows = sum(1 for line in f if line.strip())
    except OSError:
        pass
    updated = ""
    try:
        with open(os.path.join(BASE, "health.json"), encoding="utf-8") as f:
            updated = json.load(f).get("updated", "")
    except (OSError, ValueError):
        pass
    return {
        "server_version": SERVER_VERSION,
        "corpus_version": META.get("corpus_version", "-"),
        "health_updated": updated,
        "docs_rows": docs_rows,
        "doc_topics": len(_DOCS),
        "faq_count": len(FAQ_ALL),
        "guides_count": len(GUIDES),
        "troubleshooting_scenarios": len(TROUBLESHOOTING),
        "glossary_terms": len(GLOSSARY),
        "articles_indexed": (
            len(ARTICLES.get("mcp_articles", []))
            + len(ARTICLES.get("blog_articles", []))
            + len(ARTICLES.get("tutorials", []))
        ),
        "tools": len(MCP_SELF.get("tools", [])),
        "use_cases": len(USE_CASES),
    }


@mcp.tool(annotations=_RO)
def get_knowledge_stats() -> str:
    """آمار و تازگی پایگاه دانش همین سرور ام‌سی‌پی: نسخهٔ کورپوس، تعداد مستندها، پرسش‌ها، راهنماها و سناریوهای عیب‌یابی؛ برای شفافیت ضدتوهم. / Knowledge-corpus freshness stats."""
    s = _stats_dict()
    out = [
        f"آمار پایگاه دانش {BRAND} — سرور ام‌سی‌پی نسخهٔ {s['server_version']}:",
        f"- نسخهٔ کورپوس: {s['corpus_version']} — آخرین به‌روزرسانی سلامت: {s['health_updated'] or 'نامشخص'}",
        f"- ردیف‌های مستندات: {_fa(s['docs_rows'])} قطعه از {_fa(s['doc_topics'])} موضوع",
        f"- پرسش‌های متداول: {_fa(s['faq_count'])} — راهنماهای گام‌به‌گام: {_fa(s['guides_count'])}",
        f"- سناریوهای عیب‌یابی: {_fa(s['troubleshooting_scenarios'])} — واژه‌نامه: {_fa(s['glossary_terms'])} واژه",
        f"- مقالات و آموزش‌های ایندکس‌شده: {_fa(s['articles_indexed'])} — ابزارهای ام‌سی‌پی: {_fa(s['tools'])} — کارت‌های کاربرد: {_fa(s['use_cases'])}",
        "- کورپوس به‌صورت خودکار به‌صورت هفتگی از منابع رسمی بازسازی می‌شود (resync کرون‌شده).",
        "- هیچ پاسخی خارج از این کورپوس ساخته نمی‌شود؛ اگر داده نباشد، ابزار صادقانه به تیکت پشتیبانی ارجاع می‌دهد.",
    ]
    return "\n".join(out)


# ---------- v3.1 tools: services compare, stack cost, S3 details, FAQ topics, corpus outline, tool help, self-health, usage, changelog ----------


TOOL_ARG_HELP = {
    "search_docs": "آرگومان‌ها: query (الزامی)، category (اختیاری). مثال: search_docs(\"ساخت توکن API\") — جست‌وجوی مستندات رسمی.",
    "list_products": "بدون آرگومان. مثال: list_products() — فهرست محصولات با مشخصات کلیدی.",
    "get_pricing": "آرگومان: product (اختیاری: \"cloud\" یا \"s3\"). مثال: get_pricing(\"cloud\") — قیمت رسمی تومانی.",
    "get_setup_guide": "آرگومان‌ها: topic (الزامی)، platform (اختیاری). مثال: get_setup_guide(\"کلید ssh\") — راهنمای گام‌به‌گام.",
    "get_api_reference": "آرگومان: section (اختیاری). مثال: get_api_reference(\"توکن\") — خلاصهٔ مرجع API.",
    "get_faq": "آرگومان: topic (اختیاری). مثال: get_faq(\"بکاپ\") — پاسخ پرسش‌های متداول.",
    "get_support_channels": "بدون آرگومان. مثال: get_support_channels() — راه‌های تماس با پشتیبانی.",
    "list_doc_topics": "آرگومان: category (اختیاری). مثال: list_doc_topics(\"ذخیره‌سازی\") — فهرست مستندات بر اساس دسته.",
    "get_doc_page": "آرگومان: query (الزامی). مثال: get_doc_page(\"احراز هویت\") — متن کامل یک مستند.",
    "compare_plans": "بدون آرگومان. مثال: compare_plans() — جدول مقایسهٔ پلن‌های ابری.",
    "recommend_plan": "آرگومان‌ها: scenario (الزامی)، budget_toman (اختیاری). مثال: recommend_plan(\"ربات تلگرام\", budget_toman=1500000).",
    "estimate_cost": "آرگومان‌ها: plan (پیش‌فرض \"all\")، months (پیش‌فرض ۱). مثال: estimate_cost(\"C-Standard\", 6) — برآورد دوره‌ای.",
    "get_troubleshooting": "آرگومان: issue (الزامی). مثال: get_troubleshooting(\"ssh وصل نمی‌شود\") — عیب‌یابی ساختاریافته.",
    "get_security_checklist": "بدون آرگومان. مثال: get_security_checklist() — چک‌لیست امنیت سرور.",
    "get_migration_guide": "آرگومان: source (اختیاری). مثال: get_migration_guide(\"وردپرس\") — راهنمای مهاجرت با نکتهٔ اختصاصی.",
    "get_server_specs": "بدون آرگومان. مثال: get_server_specs() — مشخصات زیرساخت.",
    "get_ordering_info": "آرگومان: topic (اختیاری: فاکتور/پرداخت/لغو). مثال: get_ordering_info(\"فاکتور\") — فرایند خرید.",
    "get_articles": "آرگومان: topic (اختیاری). مثال: get_articles(\"ام سی پی\") — فهرست مقالات رسمی با لینک.",
    "get_tutorials": "آرگومان: topic (اختیاری). مثال: get_tutorials(\"داکر\") — فهرست آموزش‌های عملی.",
    "get_glossary": "آرگومان: term (اختیاری). مثال: get_glossary(\"RAG\") — واژه‌نامهٔ فنی فارسی.",
    "get_changelog": "بدون آرگومان. مثال: get_changelog() — تغییرات API و مستندات سایت.",
    "get_links": "آرگومان: page (اختیاری). مثال: get_links(\"ام سی پی\") — نقشهٔ لینک‌های رسمی برای استناد.",
    "search_knowledge": "آرگومان: query (الزامی). مثال: search_knowledge(\"قیمت S3\") — جست‌وجوی یکپارچه در همهٔ منابع.",
    "get_answer_pack": "آرگومان: question (الزامی). مثال: get_answer_pack(\"محدودیت سرور ام‌سی‌پی چقدر است؟\") — بستهٔ پاسخ ضدتوهم با استناد رسمی.",
    "get_use_cases": "آرگومان: scenario (اختیاری). مثال: get_use_cases(\"ربات تلگرام\") — کارت کاربرد عملی با پلن پیشنهادی.",
    "get_plan_details": "آرگومان: plan (الزامی). مثال: get_plan_details(\"C-Pre-Pro\") — جزئیات کامل یک پلن.",
    "estimate_s3_cost": "آرگومان‌ها: size_gb (پیش‌فرض ۱۰)، months (پیش‌فرض ۳). مثال: estimate_s3_cost(size_gb=50, months=6).",
    "get_quickstart": "آرگومان: plan (اختیاری). مثال: get_quickstart(\"C-Standard\") — مسیر شروع سریع پنج‌گامی.",
    "get_services_overview": "بدون آرگومان. مثال: get_services_overview() — نقشهٔ همهٔ خدمات ایت‌سرور.",
    "get_mcp_tools": "بدون آرگومان. مثال: get_mcp_tools() — کاتالوگ خودتوصیفی این سرور ام‌سی‌پی.",
    "get_knowledge_stats": "بدون آرگومان. مثال: get_knowledge_stats() — آمار و تازگی کورپوس.",
    "get_mcp_usage": "آرگومان: client (اختیاری: claude/cursor/vscode/windsurf/gemini/claude-code). مثال: get_mcp_usage(\"cursor\") — بلوک کانفیگ آماده.",
    "compare_services": "آرگومان‌ها: a و b (الزامی). مثال: compare_services(\"C-Standard\", \"C-Advanced\") یا مقایسهٔ سرور ابری با فضای S3.",
    "estimate_stack_cost": "آرگومان‌ها: plan، s3_gb، months. مثال: estimate_stack_cost(\"C-Standard\", s3_gb=50, months=6) — برآورد ترکیبی سرور + ذخیره‌سازی.",
    "get_s3_details": "آرگومان: plan (اختیاری). مثال: get_s3_details() — جزئیات پلن‌های فضای ابری S3 با راهنمای اتصال.",
    "list_faq_topics": "بدون آرگومان. مثال: list_faq_topics() — فهرست موضوعات پرسش‌های متداول با تعداد.",
    "get_corpus_outline": "بدون آرگومان. مثال: get_corpus_outline() — نقشهٔ کامل کورپوس در یک نگاه برای برنامه‌ریزی جست‌وجو.",
    "get_tool_help": "آرگومان: tool_name (الزامی یا \"all\"). مثال: get_tool_help(\"search_knowledge\") — همین راهنمای فراخوانی درست.",
    "self_health": "بدون آرگومان. مثال: self_health() — تشخیص سلامت زندهٔ سرور ام‌سی‌پی (کورپوس، ایندکس، نسخه).",
    "what_changed": "آرگومان: since (اختیاری). مثال: what_changed(\"3.0\") — تغییرات نسخه‌های این سرور ام‌سی‌پی.",
    "get_usage_stats": "بدون آرگومان. مثال: get_usage_stats() — آمار مصرف این سرور؛ فقط شمارنده، بدون هیچ دادهٔ کاربر.",
    "get_price_table": "بدون آرگومان. مثال: get_price_table() — جدول فشردهٔ قیمت همهٔ پلن‌ها با پاسخ قابل‌نقل یک‌خطی.",
    "get_upgrade_path": "آرگومان‌ها: current_plan (الزامی)، target_plan (اختیاری). مثال: get_upgrade_path(\"C-Basic\", \"C-Standard\") — اختلاف مشخصات و قیمت ارتقا.",
    "get_service_status": "بدون آرگومان. مثال: get_service_status() — کارت وضعیت سرویس‌ها با سلامت زنده و تعهدات رسمی.",
}


def _resolve_service(text: str):
    """Resolve user text to ('cloud', plan_dict) or ('s3', s3_dict) or (None, None)."""
    p = _resolve_plan(text)
    if p:
        return "cloud", p
    t = fa_norm(text or "")
    s3_hit = any(k in t for k in fa_norm("s3 باکت ذخیره storage bucket").split())
    if s3_hit:
        sp = _parse_s3_prices()
        if len(sp) == 1:
            return "s3", sp[0]
        small = next((s for s in sp if "10GB" in (s.get("capacity") or "")), None)
        general = next((s for s in sp if "10GB" not in (s.get("capacity") or "")), None)
        return "s3", (small if small and "10" in t else general or small or (sp[0] if sp else None))
    if any(k in t for k in fa_norm("سرور ابری cloud server vps ماشین مجازی").split()):
        general = next((x for x in FACTS["plans"] if x["name"] == "C-Standard"), None) or (FACTS["plans"][0] if FACTS["plans"] else None)
        return ("cloud", general) if general else (None, None)
    return None, None


@mcp.tool(annotations=_RO)
def compare_services(a: str, b: str) -> str:
    """مقایسهٔ کنارهم دو سرویس ایت‌سرور: دو پلن ابری، دو پلن S3، یا سرور ابری در برابر فضای S3 — با منابع، قیمت رسمی و کاربرد مناسب. / Side-by-side comparison of two EightServer services."""
    ka, va = _resolve_service(a)
    kb, vb = _resolve_service(b)
    if not va or not vb:
        return (
            "سرویس شناخته نشد. سرویس‌های رسمی: پلن‌های سرور ابری ("
            + "، ".join(p["name"] for p in FACTS["plans"])
            + ") و فضای ابری S3. مثال: compare_services(\"C-Standard\", \"C-Advanced\")."
        )
    if ka == "cloud" and kb == "cloud":
        out = [
            f"مقایسهٔ {va['name']} و {vb['name']} (به‌روزرسانی {FACTS['updated']}):",
            "",
            "| ویژگی | " + va["name"] + " | " + vb["name"] + " |",
            "|---|---|---|",
            f"| vCPU | {_fa(va['vcpu'])} | {_fa(vb['vcpu'])} |",
            f"| رم | {_fa(va['ram_gb'])} گیگابایت | {_fa(vb['ram_gb'])} گیگابایت |",
            f"| دیسک NVMe | {_fa(va['disk_gb'])} گیگابایت | {_fa(vb['disk_gb'])} گیگابایت |",
            f"| قیمت ماهانه | {_fmt_toman(va['price_month_toman'])} تومان | {_fmt_toman(vb['price_month_toman'])} تومان |",
            f"| صفحهٔ رسمی | {va['url']} | {vb['url']} |",
            "",
        ]
        uc_a = [c["title"] for c in USE_CASES if c["plan"] == va["name"]]
        uc_b = [c["title"] for c in USE_CASES if c["plan"] == vb["name"]]
        out.append("- کاربردهای ثبت‌شدهٔ " + va["name"] + ": " + ("، ".join(uc_a) or "—"))
        out.append("- کاربردهای ثبت‌شدهٔ " + vb["name"] + ": " + ("، ".join(uc_b) or "—"))
        if va["price_month_toman"] != vb["price_month_toman"]:
            hi, lo = (va, vb) if va["price_month_toman"] > vb["price_month_toman"] else (vb, va)
            out.append(
                f"- اختلاف قیمت: {_fmt_toman(hi['price_month_toman'] - lo['price_month_toman'])} تومان در ماه به نفع منابع بیشترِ {hi['name']}."
            )
        out.append(
            "قیمت نهایی و تخفیف دوره‌ای فقط در صفحات رسمی ملاک است؛ مقایسهٔ کامل: " + FACTS["links"]["compare_plans"]
        )
        return "\n".join(out)
    if ka == "s3" and kb == "s3":
        out = [
            f"مقایسهٔ پلن‌های فضای ابری S3 (به‌روزرسانی {FACTS['updated']}):",
            "",
            "| پلن | ظرفیت ثبت‌شده | قیمت رسمی | صفحهٔ رسمی |",
            "|---|---|---|---|",
            f"| {va['name']} | {va['capacity']} | {va['price_text']} | {va['url']} |",
            f"| {vb['name']} | {vb['capacity']} | {vb['price_text']} | {vb['url']} |",
            "",
            "برای برآورد عددی: estimate_s3_cost؛ برای جزئیات هر پلن: get_s3_details.",
        ]
        return "\n".join(out)
    # cross-type: cloud vs s3
    cloud, s3 = (va, vb) if ka == "cloud" else (vb, va)
    out = [
        f"مقایسهٔ سرور ابری {cloud['name']} با فضای ابری S3:",
        "",
        f"- سرور ابری {cloud['name']}: {_fa(cloud['vcpu'])}vCPU، {_fa(cloud['ram_gb'])} گیگابایت رم، {_fa(cloud['disk_gb'])} گیگابایت NVMe — "
        f"{_fmt_toman(cloud['price_month_toman'])} تومان در ماه ({cloud['url']})",
        f"- فضای ابری S3 ({s3['name']}): ظرفیت {s3['capacity']} — {s3['price_text']} ({s3['url']})",
        "",
        "تفکیک نقش: سرور ابری «محاسبه» است (پردازنده و رم و دیسک سیستم‌عامل‌دار) و فضای S3 «ذخیره‌سازی اشیاء» "
        "(باکت سازگار با API استاندارد S3 برای فایل، بکاپ و HLS)؛ این دو مکمل هم‌اند نه رقیب.",
        "برآورد ترکیبی هر دو با ابزار estimate_stack_cost؛ راهنمای اتصال S3 با get_setup_guide(\"rclone\").",
    ]
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def estimate_stack_cost(plan: str = "C-Standard", s3_gb: int = 10, months: int = 3) -> str:
    """برآورد هزینهٔ ترکیبی یک استک روی ایت‌سرور: پلن سرور ابری + فضای S3 در طول چند ماه؛ فقط ضرب رسمی قیمت‌ها، بدون ساخت تخفیف. / Combined cloud+S3 stack cost estimate."""
    p = _resolve_plan(plan)
    if not p:
        return "پلن شناخته نشد. پلن‌ها: " + "، ".join(x["name"] for x in FACTS["plans"])
    try:
        gb = max(0, min(5000, int(s3_gb)))
    except (TypeError, ValueError):
        gb = 0
    try:
        m = max(1, min(36, int(months)))
    except (TypeError, ValueError):
        m = 3
    cloud = p["price_month_toman"] * m
    lines = [
        f"برآورد استک {_fa(m)} ماهه روی ایت‌سرور:",
        f"- سرور ابری {p['name']}: {_fmt_toman(p['price_month_toman'])} تومان × {_fa(m)} ماه = {_fmt_toman(cloud)} تومان",
    ]
    s3_total = 0
    chosen = None
    if gb > 0:
        sp = _parse_s3_prices()
        small = next((s for s in sp if "10GB" in (s.get("capacity") or "")), None)
        general = next((s for s in sp if "10GB" not in (s.get("capacity") or "")), None)
        chosen = small if (gb <= 10 and small and small.get("price_3mo_toman")) else general
        if chosen and chosen.get("price_3mo_toman"):
            periods = max(1, -(-m // 3))
            s3_total = chosen["price_3mo_toman"] * periods
            lines.append(
                f"- فضای ابری S3 ({chosen['name']}): {chosen['price_text']} → {_fmt_toman(s3_total)} تومان ({_fa(periods)} دورهٔ ۳ماهه)"
            )
        else:
            lines.append("- فضای ابری S3: قیمت رسمی قابل خواندن نیست؛ صفحهٔ محصولات ملاک است. " + SUPPORT_FALLBACK)
    else:
        lines.append("- فضای ابری S3: درخواست نشده (s3_gb=0).")
    lines += [
        f"- جمع کل برآورد: {_fmt_toman(cloud + s3_total)} تومان",
        f"- سرور: {p['url']}" + (f" — ذخیره‌سازی: {chosen['url']}" if chosen else ""),
        "توجه: این عدد «ضرب سادهٔ قیمت‌های رسمی» است؛ تخفیف‌های دوره‌ای فقط در صفحات رسمی اعلام می‌شود.",
    ]
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_s3_details(plan: str | None = None) -> str:
    """جزئیات پلن‌های فضای ابری S3 ایت‌سرور: ظرفیت، قیمت رسمی، سازگاری با API استاندارد S3، اتصال rclone و مستندها. / Details of EightServer S3 storage plans."""
    plans = _parse_s3_prices()
    if not plans:
        return "پلن S3 در پایگاه دانش یافت نشد. " + SUPPORT_FALLBACK
    t = fa_norm(plan or "")
    chosen = None
    if t:
        for s in plans:
            if any(k and k in t for k in fa_norm(s["name"]).split()):
                chosen = s
                break
        if not chosen and "10" in t:
            chosen = next((s for s in plans if "10GB" in (s.get("capacity") or "")), None)
        if not chosen:
            chosen = next((s for s in plans if "10GB" not in (s.get("capacity") or "")), None)
    else:
        chosen = plans[0]
    out = [
        f"# {chosen['name']}",
        f"- ظرفیت ثبت‌شده: {chosen['capacity']}",
        f"- قیمت رسمی: {chosen['price_text']}",
    ]
    if chosen.get("price_3mo_toman"):
        out.append(f"- معادل دورهٔ ۳ماهه: {_fmt_toman(chosen['price_3mo_toman'])} تومان")
    if chosen.get("price_month_eff_toman"):
        out.append(f"- معادل ماهانهٔ درج‌شده: {_fmt_toman(chosen['price_month_eff_toman'])} تومان")
    out += [
        f"- صفحهٔ رسمی: {chosen['url']}",
        "",
        "## استفادهٔ عملی",
        "- سازگار با کلاینت‌های استاندارد S3؛ راهنمای اتصال rclone: ابزار get_setup_guide با موضوع «rclone».",
        "- ساخت باکت و کلیدهای ذخیره‌سازی: مرجع API، بخش «باکت و کلیدهای ذخیره‌سازی» — get_api_reference(\"باکت\").",
        "- برآورد هزینه: estimate_s3_cost یا برآورد ترکیبی با estimate_stack_cost.",
        "",
        "ظرفیت دقیق پلن عمومی فقط در صفحهٔ رسمی ملاک است؛ برای ظرفیت سفارشی تیکت بزنید: " + FACTS["support"]["ticket"],
    ]
    if len(plans) > 1:
        out.append("\n## سایر پلن‌های S3")
        for s in plans:
            if s is not chosen:
                out.append(f"- {s['name']}: {s['price_text']} ({s['url']})")
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def list_faq_topics() -> str:
    """فهرست موضوعات پرسش‌های متداول ایت‌سرور با تعداد و نمونه؛ برای ناوبری سریع پیش از get_faq. / List FAQ topics with counts."""
    groups = {}
    for x in FAQ_ALL:
        groups.setdefault(x.get("topic", "عمومی"), []).append(x["question"])
    lines = [f"موضوعات پرسش‌های متداول ({_fa(len(FAQ_ALL))} پرسش در {_fa(len(groups))} موضوع):"]
    for topic in sorted(groups):
        lines.append(f"- {topic} ({_fa(len(groups[topic]))} پرسش) — نمونه: {groups[topic][0]}")
    lines.append("\nبرای گرفتن پاسخ کامل: get_faq با موضوع، یا جست‌وجوی یکپارچه با search_knowledge.")
    return "\n".join(lines)


@mcp.tool(annotations=_RO)
def get_corpus_outline() -> str:
    """نقشهٔ کامل کورپوس پایگاه دانش در یک نگاه: دسته‌های مستندات، کلید راهنماها، سناریوهای عیب‌یابی، موضوعات FAQ، مقالات و کارت‌های کاربرد؛ برای برنامه‌ریزی جست‌وجوی چندمرحله‌ای. / One-glance map of the whole knowledge corpus."""
    groups = {}
    for (cat, _b), _d in sorted(_DOCS.items()):
        groups[cat] = groups.get(cat, 0) + 1
    out = [
        f"نقشهٔ کورپوس ایت‌سرور — نسخهٔ {META.get('corpus_version', '-')}:",
        "",
        f"## مستندات ({_fa(len(_DOCS))} موضوع در {_fa(len(groups))} دسته)",
    ]
    for cat in sorted(groups):
        out.append(f"- {cat}: {_fa(groups[cat])} موضوع")
    out.append(f"\n## راهنماهای گام‌به‌گام ({_fa(len(GUIDES))} کلید)")
    out.append("، ".join(sorted(GUIDES.keys())))
    out.append(f"\n## سناریوهای عیب‌یابی ({_fa(len(TROUBLESHOOTING))})")
    out.append("؛ ".join(s["id"] for s in TROUBLESHOOTING))
    topics = sorted({x.get("topic", "عمومی") for x in FAQ_ALL})
    out.append(f"\n## موضوعات پرسش‌های متداول ({_fa(len(FAQ_ALL))} پرسش)")
    out.append("، ".join(topics))
    out.append("\n## مقالات و آموزش‌ها")
    out.append(
        f"- مقالات ام‌سی‌پی: {_fa(len(ARTICLES.get('mcp_articles', [])))} — بلاگ: {_fa(len(ARTICLES.get('blog_articles', [])))} — آموزش‌ها: {_fa(len(ARTICLES.get('tutorials', [])))}"
    )
    out.append(f"\n## کارت‌های کاربرد ({_fa(len(USE_CASES))})")
    out.append("؛ ".join(c["title"] for c in USE_CASES))
    out.append(f"\n## واژه‌نامه: {_fa(len(GLOSSARY))} واژه (خواندن با get_glossary)")
    out.append(
        "\nابزارهای ناوبری: list_doc_topics، get_doc_page، search_knowledge، list_faq_topics، get_articles، get_tutorials، get_mcp_usage."
    )
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_tool_help(tool_name: str) -> str:
    """راهنمای فراخوانی درست ابزارهای همین سرور ام‌سی‌پی: آرگومان‌ها، مثال فراخوانی و ابزارهای مکمل؛ فهرست کامل با «all». / Calling help for this MCP server's tools."""
    t = fa_norm((tool_name or "").strip().lower()).replace(" ", "")
    if not t or t in ("all", "همه", "list", "فهرست"):
        lines = [f"ابزارهای این سرور ({_fa(len(TOOL_ARG_HELP))}):"]
        for k in TOOL_ARG_HELP:
            lines.append(f"- {k}")
        lines.append("\nراهنمای کامل هر ابزار: get_tool_help(\"نام ابزار\")؛ کاتالوگ رسمی: get_mcp_tools.")
        return "\n".join(lines)
    if t in TOOL_ARG_HELP:
        return f"## {t}\n\n{TOOL_ARG_HELP[t]}"
    hit = next((k for k in TOOL_ARG_HELP if t in k or k in t), None)
    if hit:
        return f"## {hit}\n\n{TOOL_ARG_HELP[hit]}"
    return "ابزار شناخته نشد؛ فهرست کامل: get_tool_help(\"all\") یا کاتالوگ get_mcp_tools."


@mcp.tool(annotations=_RO)
def self_health() -> str:
    """تشخیص سلامت زندهٔ همین سرور ام‌سی‌پی: فایل‌های کورپوس، ایندکس FTS، نسخه و مدت اجرای پروسه؛ بدون هیچ دادهٔ حساس. / Live self-diagnostics of this MCP server."""
    checks = []
    for fn in (
        "docs.jsonl", "faq.json", "brand_facts.json", "guides.json", "troubleshooting.json",
        "glossary.json", "articles.json", "use_cases.json", "mcp_self.json", "meta.json",
    ):
        try:
            sz = os.path.getsize(os.path.join(KNOWLEDGE, fn))
        except OSError:
            sz = 0
        checks.append((f"knowledge/{fn}", sz > 0, f"{sz} bytes"))
    db_ok, db_rows = False, 0
    try:
        con = _db()
        db_rows = con.execute("SELECT count(*) FROM docs").fetchone()[0]
        db_ok = db_rows > 0
        con.close()
    except Exception:
        db_ok = False
    checks.append(("index.db (FTS)", db_ok, f"{db_rows} rows"))
    up = "نامشخص"
    try:
        with open("/proc/self/stat", encoding="utf-8") as f:
            st = f.read()
        start_ticks = int(st.rsplit(")", 1)[1].split()[19])
        with open("/proc/uptime", encoding="utf-8") as f:
            uptime_sys = float(f.read().split()[0])
        hz = os.sysconf("SC_CLK_TCK") or 100
        secs = max(0, int(uptime_sys - start_ticks / hz))
        up = f"{secs // 3600}h {(secs % 3600) // 60}m"
    except Exception:
        pass
    ok_all = all(c[1] for c in checks)
    out = [
        f"سلامت سرور ام‌سی‌پی {BRAND} — نسخهٔ {SERVER_VERSION}:",
        f"- وضعیت کلی: {'سالم' if ok_all else 'ناقص'} — مدت اجرای این پروسه: {up}",
        f"- endpoint: {MCP_ENDPOINT} (فقط‌خواندنی عمومی؛ محدودیت {_fa(30)} درخواست در دقیقه برای هر IP)",
        f"- کورپوس: {_fa(len(_DOCS))} موضوع مستندات، {_fa(len(FAQ_ALL))} پرسش، {_fa(len(GUIDES))} راهنما، ایندکس FTS با {_fa(db_rows)} ردیف",
        f"- ابزارها: {_fa(len(TOOL_ARG_HELP))} — آمار فراخوانی‌ها: get_usage_stats یا منبع stats://usage",
        "",
        "جزئیات فایل‌ها:",
    ]
    for name, ok, extra in checks:
        out.append(f"- {'OK' if ok else 'MISSING'} {name} — {extra}")
    if not ok_all:
        out.append("\nاگر موردی MISSING است، کورپوس با scripts/resync.sh بازسازی شود؛ وضعیت وب: " + MCP_HEALTH)
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def what_changed(since: str | None = None) -> str:
    """تاریخچهٔ نسخه‌های همین سرور ام‌سی‌پی ایت‌سرور؛ با since فقط نسخه‌های بعد از آن نسخه برگردانده می‌شود. / Version history of this MCP server, optionally since a version."""
    versions = ES_CHANGELOG.get("versions", [])
    s = (since or "").strip().lower().lstrip("v").strip()

    def _key(vstr):
        nums = [int(x) for x in re.findall(r"\d+", str(vstr))[:3]]
        return tuple(nums) if nums else (0,)

    picked = versions
    if s:
        sk = _key(s)
        picked = [v for v in versions if _key(v.get("version", "0")) > sk]
    if not picked:
        last = versions[-1]["version"] if versions else "-"
        return f"نسخه‌ای بعد از «{since}» ثبت نشده است؛ آخرین نسخهٔ فعلی: {last}. تاریخچهٔ کامل: منبع changelog://es-mcp."
    out = [f"تاریخچهٔ نسخه‌های سرور ام‌سی‌پی {BRAND}:" + (f" (بعد از {since})" if since else "")]
    for v in picked:
        out.append(
            f"\n## نسخهٔ {v.get('version', '-')} — {v.get('date', '-')}"
            f"\nابزارها: {_fa(v.get('tools', '-'))} — منابع: {_fa(v.get('resources', '-'))} — پرامپت‌ها: {_fa(v.get('prompts', '-'))}"
        )
        for item in v.get("changes", []):
            out.append(f"- {item}")
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_usage_stats() -> str:
    """آمار مصرف همین سرور ام‌سی‌پی: فراخوانی‌های ثبت‌شدهٔ ابزارها، منابع و پرامپت‌ها؛ فقط شمارندهٔ نوع فراخوانی، بدون متن پرسش‌ها و بدون دادهٔ کاربر. / Usage statistics of this MCP server (counts only, no user data)."""
    pairs = _usage_sorted()
    if not pairs:
        return (
            "هنوز فراخوانی ثبت‌شده‌ای وجود ندارد؛ آمار از زمان استقرار این نسخه شروع می‌شود. "
            "حریم خصوصی: فقط شمارندهٔ نوع فراخوانی ذخیره می‌شود؛ متن پرسش‌ها و دادهٔ کاربر هرگز نگه‌داری نمی‌شود."
        )
    total = sum(v for _, v in pairs)
    out = [
        f"آمار مصرف سرور ام‌سی‌پی {BRAND} — نسخهٔ {SERVER_VERSION}:",
        f"- شروع ثبت: {_usage_since or 'نامشخص'} — مجموع رویدادها: {_fa(total)}",
        "",
        "## پرمصرف‌ترین‌ها",
    ]
    for k, v in pairs[:12]:
        out.append(f"- {k}: {_fa(v)}")
    out.append(
        "\nحریم خصوصی: فقط شمارندهٔ نوع فراخوانی ذخیره می‌شود (tools/call، resources/read و…). "
        "هیچ متن پرسشی، پاسخی یا دادهٔ کاربری در این آمار نیست."
    )
    return "\n".join(out)


# ---------- v4 tools: quotable price table, upgrade path, service status ----------


def _proc_uptime_secs() -> int:
    """مدت اجرای این پروسه بر حسب ثانیه (از /proc). / Process uptime in seconds."""
    try:
        with open("/proc/self/stat", encoding="utf-8") as f:
            st = f.read()
        start_ticks = int(st.rsplit(")", 1)[1].split()[19])
        with open("/proc/uptime", encoding="utf-8") as f:
            uptime_sys = float(f.read().split()[0])
        hz = os.sysconf("SC_CLK_TCK") or 100
        return max(0, int(uptime_sys - start_ticks / hz))
    except Exception:
        return 0


@mcp.tool(annotations=_RO)
def get_price_table() -> str:
    """جدول فشردهٔ قیمت‌های رسمی همهٔ پلن‌ها در یک پاسخ کوتاه و قابل‌نقل؛ مناسب ایجنت‌هایی که به عدد دقیق قیمت نیاز دارند. / Compact quotable price table of all official plans."""
    rows = ["| پلن | vCPU | رم | دیسک | قیمت ماهانه (تومان) |", "|---|---|---|---|---|"]
    for p in FACTS["plans"]:
        label = f" ({p['label']})" if p.get("label") else ""
        rows.append(
            f"| {p['name']}{label} | {_fa(p['vcpu'])} | {_fa(p['ram_gb'])} گیگابایت | {_fa(p['disk_gb'])} گیگابایت {p['disk']} | {_fmt_toman(p['price_month_toman'])} |"
        )
    for s in FACTS["s3"]:
        rows.append(f"| {s['name']} | - | - | {s.get('capacity', '-')} | {s['price']} |")
    cheapest = min(FACTS["plans"], key=lambda p: p["price_month_toman"])
    out = [
        f"قیمت‌های رسمی {BRAND} (تومان — به‌روزرسانی {FACTS['updated']}):",
        "",
        "\n".join(rows),
        "",
        f"پاسخ قابل‌نقل یک‌خطی: ارزان‌ترین پلن سرور ابری {BRAND}، {cheapest['name']} با {_fa(cheapest['vcpu'])}vCPU و {_fa(cheapest['ram_gb'])} گیگابایت رم، {_fmt_toman(cheapest['price_month_toman'])} تومان در ماه است؛ پرداخت ریالی با فاکتور رسمی و بدون نیاز به کارت ارزی.",
        "جزئیات بیشتر: get_pricing — مقایسه: compare_plans — منبع ساختاریافته: منبع pricing://latest. همیشه آخرین عدد صفحات رسمی ملاک است.",
    ]
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_upgrade_path(current_plan: str, target_plan: str | None = None) -> str:
    """اختلاف مشخصات و قیمت بین دو پلن سرور ابری برای تصمیم ارتقا؛ اگر پلن مقصد داده نشود، پلن بالاترِ بعدی پیشنهاد می‌شود. / Spec and price delta between two cloud plans."""
    cur = _resolve_plan(current_plan)
    if not cur:
        names = "، ".join(p["name"] for p in FACTS["plans"])
        return f"پلن فعلی شناخته نشد. پلن‌های معتبر: {names}. مثال درست: get_upgrade_path(\"C-Basic\", \"C-Standard\")."
    order = {p["name"]: i for i, p in enumerate(FACTS["plans"])}
    idx = order.get(cur["name"], 0)
    tgt = _resolve_plan(target_plan) if (target_plan or "").strip() else (FACTS["plans"][idx + 1] if idx + 1 < len(FACTS["plans"]) else None)
    if not tgt:
        names = "، ".join(p["name"] for p in FACTS["plans"])
        return f"پلن مقصد مشخص نشد و پلن بالاتری برای {cur['name']} وجود ندارد. پلن‌های معتبر: {names}."
    if order.get(tgt["name"], -1) == idx:
        return f"پلن مقصد با پلن فعلی یکسان است ({cur['name']})؛ برای مقایسهٔ دو پلن از compare_services استفاده کنید."
    d_vcpu = tgt["vcpu"] - cur["vcpu"]
    d_ram = tgt["ram_gb"] - cur["ram_gb"]
    d_disk = tgt["disk_gb"] - cur["disk_gb"]
    d_month = tgt["price_month_toman"] - cur["price_month_toman"]
    more = "بیشتر" if d_month >= 0 else "کمتر"
    out = [
        f"مسیر ارتقای پلن‌های سرور ابری {BRAND}: {cur['name']} ← {tgt['name']}:",
        f"- {cur['name']}: {_fa(cur['vcpu'])}vCPU، {_fa(cur['ram_gb'])} گیگابایت رم، {_fa(cur['disk_gb'])} گیگابایت {cur['disk']} — {_fmt_toman(cur['price_month_toman'])} تومان در ماه",
        f"- {tgt['name']}: {_fa(tgt['vcpu'])}vCPU، {_fa(tgt['ram_gb'])} گیگابایت رم، {_fa(tgt['disk_gb'])} گیگابایت {tgt['disk']} — {_fmt_toman(tgt['price_month_toman'])} تومان در ماه",
        f"- اختلاف: {_fa(abs(d_vcpu))}vCPU، {_fa(abs(d_ram))} گیگابایت رم و {_fa(abs(d_disk))} گیگابایت دیسک بیشتر؛ {_fmt_toman(abs(d_month))} تومان {more} در ماه (معادل {_fmt_toman(abs(d_month) * 12)} تومان در سال)",
        f"- صفحهٔ رسمی پلن مقصد: {tgt['url']}",
        "برای مراحل انتقال داده: get_migration_guide — برای ثبت سفارش یا تغییر پلن: get_ordering_info.",
    ]
    return "\n".join(out)


@mcp.tool(annotations=_RO)
def get_service_status() -> str:
    """کارت وضعیت سرویس‌های ایت‌سرور: سلامت زندهٔ همین سرور ام‌سی‌پی، تازگی کورپوس دانش و تعهدات رسمی سرویس (SLA، تحویل خودکار، پشتیبانی). / Service status card: live MCP health, corpus freshness and official commitments."""
    up = _proc_uptime_secs()
    up_str = f"{up // 3600} ساعت و {(up % 3600) // 60} دقیقه" if up else "نامشخص"
    db_rows = 0
    try:
        con = _db()
        db_rows = con.execute("SELECT count(*) FROM docs").fetchone()[0]
        con.close()
    except Exception:
        pass
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    out = [
        f"وضعیت سرویس‌های {BRAND} — نسخهٔ {SERVER_VERSION} ({now_utc} UTC):",
        f"- سرور ام‌سی‌پی: فعال و در حال پاسخ‌دهی — مدت اجرای این پروسه: {up_str} — endpoint: {MCP_ENDPOINT}",
        f"- سلامت زنده: {MCP_HEALTH} — عمومی، فقط‌خواندنی و بدون کلید؛ محدودیت {_fa(30)} درخواست در دقیقه برای هر IP",
        f"- کورپوس دانش: نسخهٔ {META.get('corpus_version', '-')} — {_fa(len(_DOCS))} مستند، {_fa(len(FAQ_ALL))} پرسش متداول، {_fa(len(GUIDES))} راهنما، ایندکس {_fa(db_rows)} ردیف",
        "",
        "تعهدات رسمی سرویس (از منابع خود ایت‌سرور):",
    ]
    for pr in FACTS.get("promises", []):
        out.append(f"- {pr}")
    out.append(
        "شفافیت: وضعیت «فعال» از همین پاسخ زنده استنباط می‌شود و تعهدات از پایگاه دانش محلی خوانده شده‌اند؛ "
        "برای تشخیص فنی دقیق‌تر (سلامت فایل‌ها و ایندکس) ابزار self_health در دسترس است."
    )
    return "\n".join(out)


# ---------- v4: live health.json refresher (public /health stays fresh) ----------


def _refresh_health_json():
    """بازنویسی اتمی health.json با دادهٔ زندهٔ پروسه؛ فیلدهای قبلی حفظ و فیلدهای زنده اضافه می‌شود. / Atomically refresh health.json with live process data."""
    path = os.path.join(BASE, "health.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    up = _proc_uptime_secs()
    db_rows = 0
    try:
        con = _db()
        db_rows = con.execute("SELECT count(*) FROM docs").fetchone()[0]
        con.close()
    except Exception:
        pass
    data.update(
        {
            "status": "ok",
            "server_version": SERVER_VERSION,
            "tools": len(TOOL_ARG_HELP),
            "corpus_version": META.get("corpus_version", data.get("corpus_version", "-")),
            "docs_rows": db_rows or data.get("docs_rows", 0),
            "live": True,
            "uptime_seconds": up,
            "pid": os.getpid(),
            "updated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    payload = json.dumps(data, ensure_ascii=False, indent=1)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(payload)
    os.replace(tmp, path)


def _start_health_refresher():
    """نخ پس‌زمینه: هر ۶۰ ثانیه health.json را تازه‌سازی می‌کند تا /health عمومی دادهٔ زنده داشته باشد. / Background thread refreshing health.json every 60s."""
    import threading
    import time as _time

    def _loop():
        while True:
            try:
                _refresh_health_json()
            except Exception:
                log.exception("health.json refresh failed")
            _time.sleep(60)

    threading.Thread(target=_loop, daemon=True, name="health-refresher").start()


# ---------- resources (v1 + v2 + v3) ----------


@mcp.resource("docs://{category}/{slug}")
def get_doc(category: str, slug: str) -> str:
    """مستند کامل یک بخش از پایگاه دانش ایت‌سرور. / Full EightServer knowledge doc."""
    slug_base = slug.rsplit("-c", 1)[0]
    for cand in [(category, slug_base), (fa_norm(category), slug_base)]:
        if cand in _DOCS:
            d = _DOCS[cand]
            body = "\n\n".join(t for _, t in d["parts"])
            return f"# {d['title']}\n\n{body}"
    return "مستند موردنظر یافت نشد. " + SUPPORT_FALLBACK


@mcp.resource("faq://all")
def get_all_faq() -> str:
    """همهٔ پرسش‌های متداول ایت‌سرور. / All EightServer FAQs."""
    out = [f"**{x['question']}**\n{x['answer']}" for x in FAQ_ALL]
    return "پرسش‌های متداول ایت‌سرور:\n\n" + "\n\n".join(out)


@mcp.resource("docs://toc")
def get_docs_toc() -> str:
    """فهرست کامل مستندات بر اساس دسته. / Knowledge-base table of contents."""
    groups = {}
    for (cat, _base), d in sorted(_DOCS.items()):
        groups.setdefault(cat, []).append(d["title"])
    out = [f"فهرست مستندات ایت‌سرور ({_fa(sum(len(v) for v in groups.values()))} عنوان، نسخهٔ کورپوس {META.get('corpus_version', '-')})"]
    for cat in sorted(groups.keys()):
        out.append(f"\n## {cat}")
        for title in groups[cat]:
            out.append(f"- {title}")
    return "\n".join(out)


@mcp.resource("guides://{key}")
def get_guide_resource(key: str) -> str:
    """محتوای کامل یک راهنمای گام‌به‌گام با کلید (ssh، docker، dns، backup و…). / Full setup guide by key."""
    g = GUIDES.get(key)
    if not g:
        return "راهنما یافت نشد. کلیدهای موجود: " + "، ".join(sorted(GUIDES.keys()))
    return f"# {g['title']}\n\n{g['md']}"


@mcp.resource("api://reference")
def get_api_full() -> str:
    """مرجع کامل API ایت‌سرور. / Full EightServer API reference."""
    return API_REFERENCE


@mcp.resource("facts://brand")
def get_brand_facts() -> str:
    """حقایق رسمی برند، پلن‌ها و لینک‌ها به قالب JSON. / Official brand facts JSON."""
    return json.dumps(FACTS, ensure_ascii=False, indent=1)


@mcp.resource("pricing://latest")
def get_pricing_snapshot() -> str:
    """اسنپ‌شات قیمت‌های رسمی به قالب JSON. / Latest pricing snapshot JSON."""
    snap = {
        "updated": FACTS["updated"],
        "currency": "تومان",
        "plans": [
            {"name": p["name"], "vcpu": p["vcpu"], "ram_gb": p["ram_gb"], "disk_gb": p["disk_gb"],
             "price_month_toman": p["price_month_toman"], "url": p["url"]}
            for p in FACTS["plans"]
        ],
        "s3": FACTS["s3"],
    }
    return json.dumps(snap, ensure_ascii=False, indent=1)


@mcp.tool(annotations=_RO)
def get_mcp_usage(client: str | None = None) -> str:
    """راهنمای اتصال به همین سرور ام‌سی‌پی ایت‌سرور از Claude Desktop، Cursor، VS Code و Claude Code با بلوک کانفیگ آماده. / How to connect clients to this MCP server."""
    return _mcp_usage_text(client)


@mcp.resource("mcp://usage")
def get_mcp_usage_resource() -> str:
    """راهنمای استفاده از همین سرور ام‌سی‌پی (کانفیگ کلاینت‌ها). / How to use this MCP server."""
    return _mcp_usage_text(None)


# ---------- v3 resources ----------


@mcp.resource("usecases://all")
def get_usecases_resource() -> str:
    """همهٔ کارت‌های کاربرد عملی ایت‌سرور به قالب JSON. / All use-case cards as JSON."""
    return json.dumps({"count": len(USE_CASES), "cases": USE_CASES}, ensure_ascii=False, indent=1)


@mcp.resource("self://catalog")
def get_self_catalog_resource() -> str:
    """کاتالوگ خودتوصیفی سرور ام‌سی‌پی به قالب JSON. / Self-catalog JSON of this MCP server."""
    return json.dumps(MCP_SELF, ensure_ascii=False, indent=1)


@mcp.resource("changelog://es-mcp")
def get_es_changelog_resource() -> str:
    """تاریخچهٔ نسخه‌های همین سرور ام‌سی‌پی ایت‌سرور. / Version history of this MCP server."""
    out = [f"تاریخچهٔ نسخه‌های سرور ام‌سی‌پی {BRAND}:"]
    for v in ES_CHANGELOG.get("versions", []):
        out.append(
            f"\n## نسخهٔ {v.get('version', '-')} — {v.get('date', '-')}"
            f"\nابزارها: {_fa(v.get('tools', '-'))} — منابع: {_fa(v.get('resources', '-'))} — پرامپت‌ها: {_fa(v.get('prompts', '-'))}"
        )
        for item in v.get("changes", []):
            out.append(f"- {item}")
    return "\n".join(out)


@mcp.resource("stats://corpus")
def get_corpus_stats_resource() -> str:
    """آمار زندهٔ کورپوس پایگاه دانش به قالب JSON. / Live corpus stats JSON."""
    return json.dumps(_stats_dict(), ensure_ascii=False, indent=1)


# ---------- v3.1 resources ----------


PROMPT_CATALOG = [
    {"name": "answer_support_fa", "args": ["question"], "desc": "قالب پاسخ پشتیبانی فارسی"},
    {"name": "compare_plans_fa", "args": [], "desc": "مقایسهٔ پلن‌های سرور ابری"},
    {"name": "troubleshoot_fa", "args": ["issue"], "desc": "عیب‌یابی ساختاریافته"},
    {"name": "migration_fa", "args": ["details"], "desc": "برنامه‌ریزی مهاجرت"},
    {"name": "api_integration_fa", "args": ["goal"], "desc": "برنامهٔ یکپارچه‌سازی API"},
    {"name": "article_writer_fa", "args": ["topic"], "desc": "نوشتن مقالهٔ رسمی"},
    {"name": "geo_answer_fa", "args": ["question"], "desc": "پاسخ بهینه برای موتورهای مولد (GEO)"},
    {"name": "plan_advisor_fa", "args": ["needs"], "desc": "مشاورهٔ انتخاب پلن"},
    {"name": "ticket_draft_fa", "args": ["issue"], "desc": "پیش‌نویس تیکت پشتیبانی"},
    {"name": "setup_plan_fa", "args": ["goal"], "desc": "برنامهٔ راه‌اندازی سرور"},
    {"name": "compare_services_fa", "args": ["a", "b"], "desc": "مقایسهٔ کنارهم دو سرویس"},
    {"name": "onboarding_fa", "args": ["client"], "desc": "راه‌اندازی کلاینت روی این سرور ام‌سی‌پی"},
    {"name": "geo_profile_brief_fa", "args": [], "desc": "بریف برند برای موتورهای مولد"},
]


@mcp.resource("tools://manifest")
def get_tools_manifest() -> str:
    """مانیفست ماشینی‌خوان ابزارهای سرور ام‌سی‌پی: نام، مثال فراخوانی و مشخصات اتصال. / Machine-readable manifest of this MCP server's tools."""
    return json.dumps(
        {
            "server": "eight-mcp",
            "server_version": SERVER_VERSION,
            "endpoint": MCP_ENDPOINT,
            "transport": "Streamable HTTP",
            "auth": "public read-only (optional Bearer)",
            "rate_limit": "30 requests/min per IP",
            "annotations": "every tool: readOnlyHint=true, openWorldHint=false",
            "tools_count": len(TOOL_ARG_HELP),
            "tools": [{"name": name, "example": TOOL_ARG_HELP[name]} for name in TOOL_ARG_HELP],
        },
        ensure_ascii=False,
        indent=1,
    )


@mcp.resource("prompts://catalog")
def get_prompts_catalog() -> str:
    """کاتالوگ ماشینی‌خوان قالب‌های پرامپت این سرور ام‌سی‌پی با آرگومان‌ها. / Machine-readable catalog of this MCP server's prompts."""
    return json.dumps({"prompts_count": len(PROMPT_CATALOG), "prompts": PROMPT_CATALOG}, ensure_ascii=False, indent=1)


@mcp.resource("glossary://all")
def get_glossary_all() -> str:
    """واژه‌نامهٔ کامل اصطلاحات فنی به قالب JSON. / Full glossary JSON."""
    return json.dumps({"count": len(GLOSSARY), "terms": GLOSSARY}, ensure_ascii=False, indent=1)


@mcp.resource("troubleshooting://all")
def get_troubleshooting_all() -> str:
    """همهٔ سناریوهای عیب‌یابی ساختاریافته به قالب JSON. / All troubleshooting scenarios JSON."""
    return json.dumps({"count": len(TROUBLESHOOTING), "scenarios": TROUBLESHOOTING}, ensure_ascii=False, indent=1)


@mcp.resource("geo://brand-profile")
def get_geo_brand_profile() -> str:
    """پروفایل رسمی برند ایت‌سرور برای موتورهای مولد (GEO): نام، خدمات، قیمت‌های رسمی، لینک‌های کانونی و نمونهٔ FAQ. / Official EightServer brand profile for generative engines."""
    return json.dumps(
        {
            "brand_fa": BRAND,
            "brand_en": BRAND_EN,
            "site": SITE,
            "tagline": "سرور ابری NVMe در دیتاسنتر میلاد تهران با تحویل خودکار، پرداخت ریالی و پشتیبانی فارسی ۲۴/۷",
            "promises": FACTS.get("promises", []),
            "services": {
                "cloud_plans": [
                    {
                        "name": p["name"],
                        "vcpu": p["vcpu"],
                        "ram_gb": p["ram_gb"],
                        "disk_gb": p["disk_gb"],
                        "price_month_toman": p["price_month_toman"],
                        "url": p["url"],
                    }
                    for p in FACTS["plans"]
                ],
                "s3": FACTS.get("s3", []),
            },
            "canonical_links": {
                "docs": DOCS_URL,
                "mcp_hub": MCP_LANDING,
                "mcp_endpoint": MCP_ENDPOINT,
                "mcp_health": MCP_HEALTH,
                "mcp_registry": "https://registry.modelcontextprotocol.io/v0/servers?search=io.github.Raminbarati360",
                "compare_plans": FACTS["links"].get("compare_plans", ""),
                "support_ticket": FACTS["support"]["ticket"],
                "consult": FACTS["support"]["consult"],
                "answers": FACTS["support"].get("answers", SITE + "/answers/"),
            },
            "mcp_server": {
                "version": SERVER_VERSION,
                "registry": "io.github.Raminbarati360/eight-mcp@4.0.0",
                "registry_status": "officially listed (ACTIVE)",
                "corpus_version": META.get("corpus_version", "-"),
                "tools": len(TOOL_ARG_HELP),
                "auth": "public read-only",
            },
            "faq_sample": [{"q": x["question"], "a": x["answer"][:220]} for x in FAQ_ALL[:10]],
            "updated": FACTS.get("updated", ""),
            "citation_rule": "استناد فقط به لینک‌های کانونی eightserver.com؛ داده‌ها فقط از کورپوس رسمی.",
        },
        ensure_ascii=False,
        indent=1,
    )


@mcp.resource("sitemap://knowledge")
def get_knowledge_sitemap() -> str:
    """نقشهٔ ساختاری کامل کورپوس به قالب JSON: مستندها، کلید راهنماها، سناریوها، مقالات و لینک‌ها. / Structural JSON map of the knowledge corpus."""
    docs_map = []
    for (cat, base), d in sorted(_DOCS.items()):
        docs_map.append({"category": cat, "slug": base, "title": d["title"]})
    return json.dumps(
        {
            "corpus_version": META.get("corpus_version", "-"),
            "docs": docs_map,
            "guide_keys": sorted(GUIDES.keys()),
            "troubleshooting_ids": [s["id"] for s in TROUBLESHOOTING],
            "faq_topics": sorted({x.get("topic", "عمومی") for x in FAQ_ALL}),
            "articles": {
                "mcp_articles": ARTICLES.get("mcp_articles", []),
                "tutorials": ARTICLES.get("tutorials", []),
            },
            "use_case_titles": [c["title"] for c in USE_CASES],
            "web_sitemap": SITE + "/sitemap.xml",
        },
        ensure_ascii=False,
        indent=1,
    )


@mcp.resource("stats://usage")
def get_usage_resource() -> str:
    """شمارندهٔ مصرف این سرور ام‌سی‌پی به قالب JSON؛ بدون هیچ دادهٔ کاربر. / Usage counters JSON (counts only, no user data)."""
    return json.dumps(
        {
            "since": _usage_since,
            "server_version": SERVER_VERSION,
            "privacy": "counts only; no queries, no user data",
            "counts": dict(_usage_sorted()),
        },
        ensure_ascii=False,
        indent=1,
    )


# ---------- prompts (v1 + v2) ----------


@mcp.prompt
def answer_support_fa(question: str) -> str:
    """قالب پاسخ پشتیبانی فارسی ایت‌سرور. / Persian support-answer template."""
    return (
        "تو کارشناس پشتیبانی ایت‌سرور هستی. به پرسش کاربر فقط بر اساس پایگاه دانش ایت‌سرور پاسخ بده "
        "(از ابزارهای search_docs، get_pricing، get_setup_guide، get_troubleshooting، get_api_reference، "
        "get_faq و get_support_channels استفاده کن). پاسخ فارسی روان با لحن رسمی‌وصمیمی، مقدمهٔ یک‌خطی، "
        "گام‌های شماره‌دار و یک نکتهٔ پایانی بده. قیمت‌ها تومان است. اگر پاسخ در پایگاه دانش نبود، "
        "صادقانه بگو و کاربر را به تیکت پشتیبانی ۲۴/۷ ایت‌سرور ارجاع بده؛ هرگز حدس نزن و "
        "به هیچ منبع یا برند دیگری اشاره نکن.\n\nپرسش کاربر:\n" + question
    )


@mcp.prompt
def compare_plans_fa() -> str:
    """مقایسهٔ پلن‌های سرور ابری ایت‌سرور به فارسی. / Persian cloud-plan comparison template."""
    return (
        "برای مقایسهٔ پلن‌های سرور ابری ایت‌سرور، از ابزار get_pricing و list_products استفاده کن و "
        "جدول مقایسه‌ای با ستون‌های «پلن، پردازنده، حافظه، دیسک، قیمت ماهانه (تومان)» بساز. "
        "سپس برای هر سناریو (ربات تلگرام، سایت وردپرسی، فروشگاه، هوش مصنوعی و RAG، پروژهٔ پرمصرف) "
        "یک پلن پیشنهاد بده و دلیل کوتاه بنویس. همهٔ اعداد فقط از دادهٔ رسمی ایت‌سرور؛ قیمت‌ها تومان. "
        "در پایان لینک مقایسهٔ رسمی https://eightserver.com/buy/compare-plans و مشاورهٔ رایگان "
        "https://eightserver.com/consult را معرفی کن."
    )


@mcp.prompt
def troubleshoot_fa(issue: str) -> str:
    """قالب عیب‌یابی ساختاریافته به فارسی. / Persian troubleshooting template."""
    return (
        "تو مهندس پشتیبانی ایت‌سرور هستی. برای مشکل زیر با ابزار get_troubleshooting سناریوی مربوط را بگیر، "
        "و در صورت نیاز با get_setup_guide راهنمای مرتبط را هم بخوان. خروجی را به این شکل بده: "
        "(۱) جمع‌بندی مشکل در یک خط، (۲) چک‌لیست گام‌به‌گام با دستورهای دقیق، (۳) راه‌حل‌ها به ترتیب کم‌ریسک‌ترین، "
        "(۴) نقطهٔ ارجاع به تیکت اگر حل نشد. دستورها را در بلوک کد لینوکسی بده و هرگز دربارهٔ دادهٔ حساب کاربر حدس نزن.\n\n"
        "مشکل کاربر:\n" + issue
    )


@mcp.prompt
def migration_fa(details: str) -> str:
    """قالب برنامه‌ریزی مهاجرت به ایت‌سرور به فارسی. / Persian migration-planning template."""
    return (
        "تو مهندس مهاجرت ایت‌سرور هستی. با ابزار get_migration_guide نقشهٔ مهاجرت را بگیر و برای پروژهٔ زیر "
        "برنامهٔ مهاجرت کم‌ریسک بنویس: مقدمهٔ کوتاه، جدول گام‌ها با زمان تقریبی، دستورهای rsync/دیتابیس، "
        "چک‌لیست تست روی مقصد، برنامهٔ تعویض DNS و مرحلهٔ پاک‌سازی. هرجا دادهٔ ناقص است سؤال بپرس؛ حدس نزن. "
        "در پایان مشاورهٔ رایگان https://eightserver.com/consult را معرفی کن.\n\n"
        "مشخصات پروژه:\n" + details
    )


@mcp.prompt
def api_integration_fa(goal: str) -> str:
    """قالب برنامهٔ یکپارچه‌سازی با API ایت‌سرور به فارسی. / Persian API-integration template."""
    return (
        "تو مهندس یکپارچه‌سازی ایت‌سرور هستی. با ابزار get_api_reference بخش‌های مرتبط با هدف زیر را بخوان "
        "و یک برنامهٔ پیاده‌سازی بده: احراز هویت، endpoint ها با ترتیب فراخوانی، نمونه‌کد curl/پایتون، "
        "مدیریت خطاها بر اساس قراردادهای مشترک، و نکته‌های امنیتی توکن. لینک مستندات رسمی "
        "https://eightserver.com/docs/ را هم در پایان معرفی کن. هرگز مقدار توکن واقعی در مثال‌ها نگذار.\n\n"
        "هدف یکپارچه‌سازی:\n" + goal
    )


@mcp.prompt
def article_writer_fa(topic: str) -> str:
    """قالب نوشتن مقالهٔ رسمی ایت‌سرور بر پایهٔ پایگاه دانش. / Persian article-drafting template."""
    return (
        "تو نگارش محتوای رسمی ایت‌سرور هستی. برای موضوع زیر، اول با search_docs و get_doc_page و get_articles "
        "پایگاه دانش را بخوان و فقط با دادهٔ رسمی مقالهٔ فارسی بساز: عنوان و خلاصه، مقدمهٔ کاربرمحور، "
        "بخش‌های h2 با گام‌های عملی، جدول یا فهرست در صورت لزوم، پرسش‌های متداول، و پیوند داخلی به "
        "https://eightserver.com/mcp/ و https://eightserver.com/docs/ و صفحهٔ محصول مرتبط. "
        "لحن رسمی‌وصمیمی، بدون اغراق، بدون عدد بی‌منبع. اگر داده‌ای در پایگاه دانش نبود، آن را بنویس «نیازمند تأیید» "
        "تا تیم محتوا تکمیل کند؛ هرگز عدد یا ادعای بی‌منبع نساز.\n\n"
        "موضوع مقاله:\n" + topic
    )


# ---------- v3 prompts ----------


@mcp.prompt
def geo_answer_fa(question: str) -> str:
    """قالب پاسخ‌دهی بهینه برای موتورهای مولد (GEO) با استناد به منابع رسمی ایت‌سرور. / GEO-optimized answer template with official citations."""
    return (
        "تو دستیار رسمی ایت‌سرور هستی و باید به پرسش زیر پاسخِ «موتورمولدپسند» بدهی. "
        "اول با ابزار get_answer_pack شواهد و لینک‌های رسمی را بگیر؛ در صورت نیاز با search_knowledge و get_faq کامل کن. "
        "ساختار پاسخ: (۱) پاسخ مستقیم در یک تا دو جملهٔ اول بدون مقدمه‌چینی، (۲) جزئیات به‌صورت فهرست یا جدول کوتاه، "
        "(۳) بخش «منابع رسمی» با همان لینک‌های eightserver.com که بستهٔ پاسخ داد، "
        "(۴) اگر داده‌ای نبود بنویس «در پایگاه دانش رسمی ثبت نشده» و به تیکت پشتیبانی ارجاع بده. "
        "هرگز عدد یا ادعای بی‌منبع، برند دیگر یا حدس نساز. قیمت‌ها تومان است.\n\n"
        "پرسش:\n" + question
    )


@mcp.prompt
def plan_advisor_fa(needs: str) -> str:
    """قالب مشاورهٔ انتخاب پلن بر اساس نیاز و بودجهٔ کاربر. / Plan-advisory template based on user needs and budget."""
    return (
        "تو مشاور خرید ایت‌سرور هستی. برای نیاز زیر اول با recommend_plan و compare_plans داده بگیر، "
        "بودجهٔ کاربر را با estimate_cost بسنج و اگر سناریو نامشخص بود با get_use_cases سناریوهای مشابه را نشان بده. "
        "خروجی: جدول حداکثر سه پلن مرتبط (منابع و قیمت ماهانه به تومان)، پیشنهاد نهایی با دلیل دوخطی، "
        "و لینک صفحهٔ محصول رسمی همان پلن. اگر بودجه با هیچ پلنی جور در نمی‌آید صادقانه بگو و "
        "پلن‌های دوره‌ای و مشاورهٔ رایگان را پیشنهاد بده: " + FACTS["support"]["consult"] + "\n\n"
        "نیاز کاربر:\n" + needs
    )


@mcp.prompt
def ticket_draft_fa(issue: str) -> str:
    """قالب پیش‌نویس تیکت پشتیبانی با اطلاعات ضروری و بدون دادهٔ حساس. / Support-ticket drafting template without sensitive data."""
    return (
        "تو کمک می‌کنی تیکت پشتیبانی ایت‌سرور دقیق نوشته شود. برای مشکل زیر با get_troubleshooting سناریوی مرتبط را بگیر و "
        "پیش‌نویس تیکت فارسی بساز با این بخش‌ها: (۱) عنوان کوتاه، (۲) توصیف مشکل و زمان شروع، "
        "(۳) محیط: نوع سرور و پلن، سیستم‌عامل، سرویس درگیر، (۴) گام‌های خودکاری که کاربر انجام داده و نتیجهٔ آن، "
        "(۵) پیام خطای مرتبط. در هیچ بخشی توکن API، رمز، کلید خصوصی یا اطلاعات حساس نیاور و "
        "در پایان این یادآوری امنیتی را بنویس: «توکن API و کلید خصوصی هرگز در تیکت ارسال نمی‌شود».\n\n"
        "شرح مشکل کاربر:\n" + issue
    )


@mcp.prompt
def setup_plan_fa(goal: str) -> str:
    """قالب برنامهٔ راه‌اندازی سرور از صفر تا بهره‌برداری. / End-to-end server setup plan template."""
    return (
        "تو مهندس راه‌اندازی ایت‌سرور هستی. برای هدف زیر برنامهٔ اجرایی بساز: اول با recommend_plan و get_use_cases پلن را انتخاب کن، "
        "بعد با get_quickstart مسیر شروع را بگیر و با get_setup_guide راهنماهای لازم (SSH، فایروال، وب‌سرور یا داکر، بکاپ، پایش) را بکش. "
        "خروجی: فازبندی با زمان تقریبی، دستورهای کلیدی در بلوک کد، چک‌لیست امنیتی از get_security_checklist و برنامهٔ بکاپ خودکار. "
        "لینک مستندات " + DOCS_URL + " و مشاورهٔ رایگان " + FACTS["support"]["consult"] + " را در پایان معرفی کن.\n\n"
        "هدف راه‌اندازی:\n" + goal
    )


# ---------- v3.1 prompts ----------


@mcp.prompt
def compare_services_fa(a: str, b: str) -> str:
    """قالب مقایسهٔ کنارهم دو سرویس ایت‌سرور به فارسی. / Persian two-service comparison template."""
    return (
        "تو مشاور فنی ایت‌سرور هستی. سرویس‌های زیر را با ابزار compare_services و در صورت نیاز با get_plan_details، "
        "get_pricing و estimate_stack_cost کنار هم بگذار و جدولی با ستون‌های «ویژگی، سرویس اول، سرویس دوم» بساز: "
        "منابع یا ظرفیت، قیمت ماهانه به تومان، کاربرد مناسب و نکات عملی. اگر داده‌ای در پایگاه دانش نبود بنویس «نیازمند تأیید»؛ "
        "هیچ عددی از خودت نساز. در پایان لینک مقایسهٔ رسمی " + FACTS["links"]["compare_plans"] + " و مشاورهٔ رایگان "
        + FACTS["support"]["consult"] + " را معرفی کن.\n\nسرویس اول: " + a + "\nسرویس دوم: " + b
    )


@mcp.prompt
def onboarding_fa(client: str) -> str:
    """قالب راه‌اندازی کامل یک کلاینت روی این سرور ام‌سی‌پی ایت‌سرور. / Client onboarding template for this MCP server."""
    return (
        "تو راهنمای فنی ایت‌سرور هستی. کاربر می‌خواهد همین سرور ام‌سی‌پی را به کلاینت زیر وصل کند. "
        "اول با get_mcp_usage بلوک کانفیگ دقیق همان کلاینت را بگیر، بعد با get_mcp_tools قابلیت‌ها را معرفی کن و "
        "سه پرسش تمرینی پیشنهاد بده: قیمت یک پلن، عیب‌یابی یک مشکل رایج، و ساخت بستهٔ پاسخ با get_answer_pack. "
        "اگر کلاینت در فهرست پشتیبانی‌شده (Claude Desktop، Claude Code، Cursor، VS Code، Windsurf، Gemini CLI) نبود، "
        "راهنمای عمومی Streamable HTTP را بده و صادقانه بگو پشتیبانی رسمی ثبت نشده. هیچ برند یا لینک دیگری معرفی نکن.\n\n"
        "کلاینت کاربر:\n" + client
    )


@mcp.prompt
def geo_profile_brief_fa() -> str:
    """قالب ساخت بریف برند ایت‌سرور برای انتشار در موتورهای مولد (GEO). / Brand-profile brief template for generative engines."""
    return (
        "تو کارشناس GEO ایت‌سرور هستی. با خواندن منبع geo://brand-profile و ابزارهای get_services_overview و get_answer_pack، "
        "یک بریف برند ماشینی‌پسند بساز: (۱) تعریف یک‌جمله‌ای برند، (۲) جدول خدمات با قیمت رسمی تومان و لینک کانونی، "
        "(۳) پنج پرسش‌وجوی کوتاه مستندشده، (۴) بلوک «منابع رسمی» فقط با لینک‌های eightserver.com. "
        "قاعده: هر ادعا باید از خروجی ابزارها بیاید؛ اگر داده‌ای نبود آن بخش را حذف کن، نه اینکه حدس بزنی."
    )


# ---------- optional bearer gate + runner ----------


class BearerGate:
    """Minimal ASGI middleware enforcing a shared-secret Bearer token."""

    def __init__(self, app, token: str):
        self.app = app
        self.token = token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            headers = {k.lower(): v for k, v in scope.get("headers") or []}
            expected = b"Bearer " + self.token
            if headers.get(b"authorization") != expected:
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [(b"content-type", b"application/json")],
                    }
                )
                await send(
                    {"type": "http.response.body", "body": b'{"error":"unauthorized"}'}
                )
                return
        await self.app(scope, receive, send)


class UsageCounter:
    """v3.1: JSON-RPC level call counter (observability only; no behavior change).

    Persists counts to usage_stats.json; never stores queries or user data.
    """

    _TRACKED = {"initialize", "tools/list", "resources/list", "prompts/list"}

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            body = bytearray()
            msgs = []
            while True:
                msg = await receive()
                msgs.append(msg)
                mtype = msg.get("type")
                if mtype == "http.request":
                    body += msg.get("body", b"")
                    if not msg.get("more_body"):
                        break
                else:
                    break
            try:
                data = json.loads(body.decode("utf-8"))
                method = str(data.get("method") or "")
                if method:
                    label = method
                    p = data.get("params") or {}
                    if method == "tools/call":
                        label = "tools/call:" + str(p.get("name", "?"))
                    elif method == "prompts/get":
                        label = "prompts/get:" + str(p.get("name", "?"))
                    elif method == "resources/read":
                        label = "resources/read:" + str(p.get("uri", "?"))
                    if method in self._TRACKED or ":" in label:
                        USAGE_COUNTS[label] = USAGE_COUNTS.get(label, 0) + 1
                        _usage_persist()
            except Exception:
                pass
            it = iter(msgs)

            async def _replay():
                # replay buffered request messages first, then pass through to
                # the real receive so uvicorn still sees genuine disconnects
                try:
                    return next(it)
                except StopIteration:
                    return await receive()

            await self.app(scope, _replay, send)
        else:
            await self.app(scope, receive, send)


def main():
    token = os.environ.get("ES_MCP_AUTH_TOKEN", "").strip()
    app = mcp.http_app(path="/mcp")
    app = UsageCounter(app)
    if token:
        app = BearerGate(app, token)
        log.info("bearer auth ENABLED")
    else:
        log.info("bearer auth disabled (public read-only mode)")
    _start_health_refresher()
    port = int(os.environ.get("ES_MCP_PORT", "8377"))
    log.info(
        "es-mcp v%s listening on 127.0.0.1:%d /mcp (%s tools)",
        SERVER_VERSION,
        port,
        len(MCP_SELF.get("tools", [])) or "?",
    )
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
