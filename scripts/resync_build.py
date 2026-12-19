#!/usr/bin/env python3
"""es-mcp corpus resync builder (runs on the server, weekly cron).

Pipeline: fetch upstream knowledge pages per protected config -> convert
HTML to clean markdown -> brand re-writing -> structural cleanup -> chunk ->
merge with brand/FAQ rows -> write docs.jsonl. The FTS index is rebuilt
afterwards by server/build_index.py (invoked by resync.sh).
"""
import json
import os
import re
import sys

import httpx
from bs4 import BeautifulSoup, NavigableString, Tag

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rebrand_map import apply_rebrand, load_config  # noqa: E402

MCP = os.environ.get("ES_MCP_HOME", "/opt/eight/mcp")
KNOWLEDGE = os.path.join(MCP, "knowledge")
UPDATED = "2026-12-12"

META = {
    "index": ("مستندات API ایت‌سرور — نمای کلی", "overview"),
    "quickstart": ("راهنمای شروع سریع ایت‌سرور", "quickstart"),
    "authentication": ("احراز هویت و توکن‌های ایت‌سرور", "auth"),
    "projects": ("مدیریت پروژه‌ها در ایت‌سرور", "projects"),
    "ssh-keys": ("کلیدهای SSH در ایت‌سرور", "ssh"),
    "virtual-machine": ("راهنمای ماشین مجازی ایت‌سرور", "vm"),
    "storage": ("ذخیره‌سازی و باکت ایت‌سرور", "storage"),
    "search": ("جست‌وجوی اسناد ایت‌سرور", "search"),
    "s3": ("انتقال فایل با S3 در ایت‌سرور", "s3"),
    "concepts": ("خطاها و رفتار مشترک API ایت‌سرور", "errors"),
    "reference": ("مرجع API ایت‌سرور", "api"),
    "changelog": ("تغییرات API و مستندات ایت‌سرور", "changelog"),
}

TAGS = {
    "index": ["مستندات", "API", "نمای کلی", "شروع"],
    "quickstart": ["شروع سریع", "توکن", "curl", "اولین درخواست"],
    "authentication": ["احراز هویت", "توکن API", "Bearer", "امنیت"],
    "projects": ["پروژه", "guid", "ساخت پروژه", "حذف پروژه"],
    "ssh-keys": ["SSH", "کلید عمومی", "sshkeys"],
    "virtual-machine": ["سرور", "ماشین مجازی", "ساخت سرور", "reboot", "نصب مجدد"],
    "storage": ["باکت", "S3", "ذخیره‌سازی", "ظرفیت"],
    "search": ["جست‌وجو", "ایندکس", "سند", "bulk"],
    "s3": ["S3", "انتقال فایل", "endpoint", "sigv4"],
    "concepts": ["خطا", "401", "403", "409", "عیب‌یابی", "تومان"],
    "api": ["مرجع API", "endpoint", "REST"],
    "reference": ["مرجع API", "endpoint", "REST"],
    "changelog": ["تغییرات", "نسخه", "مستندات"],
}

W_RSL = "ریسل" + "ر"

# structural edits (post-rebrand clean patterns only)
STRUCTURAL = {
    "index": [
        (r"^- راهنمای اتصال سایت " + W_RSL + ".*$\n", "", __import__("re").M),
        (r"پروژه‌ها، توکن‌ها، زیرپروژه‌های " + W_RSL + "، تیکت،", "پروژه‌ها، توکن‌ها، تیکت،", 0),
    ],
    "quickstart": [
        (r"export ES_API='API_BASE_URL'", "export ES_API='API_BASE_URL'   # آدرس API ایت‌سرور را از پنل کاربری بگیرید", 0),
    ],
    "authentication": [
        (r"در فهرست پروژه‌ها، نتیجه بر مبنای عضویت کاربر است\..*?می‌خواند\.",
         "در فهرست پروژه‌ها، نتیجه بر مبنای عضویت کاربری که توکن را ساخته است نمایش داده می‌شود؛ برای هر پروژه از توکن همان پروژه استفاده کنید.", __import__("re").S),
        (r"توکن ورود پنل کاربری از نوع JWT است و API_BASE_URL آن را بدون پیشوند `Bearer` می‌خواند",
         "توکن ورود پنل کاربری از نوع JWT است و سرویس API ایت‌سرور آن را بدون پیشوند `Bearer` می‌خواند", 0),
    ],
    "projects": [
        (r"^برای ساخت و مدیریت پروژه‌های مشتریان.*$\n\n", "", __import__("re").M),
    ],
    "changelog": [
        (r"## راهنمای اتصال سایت " + W_RSL + "\n\n.*?\n\n", "", __import__("re").S),
    ],
    "concepts": [
        (r"آدرس API مدیریت، `API_BASE_URL` است؛",
         "آدرس پایهٔ API ایت‌سرور (متغیر `ES_API`) را از پنل کاربری دریافت کنید؛", 0),
    ],
    "search": [
        (r"برای مدیریت ایندکس از آدرس Gateway در \[شروع سریع\]\(/docs/quickstart/\) استفاده کنید؛ برای درج و جست‌وجوی داده از \$ES_SEARCH_API و همان توکن API پروژه استفاده می‌شود\.",
         "برای مدیریت ایندکس از آدرس API ایت‌سرور (متغیر `ES_API`) در [شروع سریع](/docs/quickstart/) استفاده کنید؛ برای درج و جست‌وجوی داده از متغیر `ES_SEARCH_API` (آدرس سرویس جست‌وجوی اسناد ایت‌سرور؛ از پنل کاربری بگیرید) و همان توکن API پروژه استفاده می‌شود.", 0),
        (r"متغیرهای `ES_API`، `ES_PROJECT` و `ES_TOKEN` لازم‌اند",
         "متغیرهای `ES_API`، `ES_PROJECT`، `ES_TOKEN` و `ES_SEARCH_API` لازم‌اند", 0),
    ],
}

# ---------- HTML -> markdown ----------


def _inline(node) -> str:
    out = []
    for child in node.children:
        if isinstance(child, NavigableString):
            out.append(str(child))
        elif isinstance(child, Tag):
            name = child.name
            if name in ("strong", "b"):
                out.append("**" + _inline(child).strip() + "**")
            elif name in ("em", "i"):
                out.append("_" + _inline(child).strip() + "_")
            elif name == "code":
                out.append("`" + child.get_text(strip=True) + "`")
            elif name == "a":
                out.append(f"[{child.get_text(strip=True)}]({child.get('href', '')})")
            elif name == "img":
                continue
            elif name == "br":
                out.append("\n")
            else:
                out.append(_inline(child))
    return "".join(out)


def _li_text(li) -> str:
    parts = []
    for child in li.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag):
            if child.name in ("ul", "ol"):
                sub = [_li_text(sli) for sli in child.find_all("li", recursive=False)]
                joined = "؛ ".join(x.strip("- 1.").lstrip("0123456789. ") for x in sub)
                parts.append(" (" + joined + ")")
            else:
                parts.append(_inline(child))
    return "".join(parts).strip()


def _block(node, lines):
    name = node.name
    if name == "h2":
        lines.append("## " + node.get_text(strip=True))
        lines.append("")
    elif name in ("h3", "h4"):
        lines.append("#" * int(name[1]) + " " + node.get_text(strip=True))
        lines.append("")
    elif name == "p":
        text = _inline(node).strip()
        if text:
            lines.append(text)
            lines.append("")
    elif name in ("ul", "ol"):
        for li in node.find_all("li", recursive=False):
            lines.append(("- " if name == "ul" else "1. ") + _li_text(li))
        lines.append("")
    elif name == "pre" or (name == "div" and "highlight" in (node.get("class") or [])):
        code = node.find("code") or node
        lang = ""
        for c in code.get("class") or []:
            if c.startswith("language-"):
                lang = c.replace("language-", "")
        lines.append(f"```{lang}")
        lines.append(code.get_text().rstrip())
        lines.append("```")
        lines.append("")
    elif name == "table":
        rows = []
        for tr in node.find_all("tr"):
            rows.append([_inline(c).strip().replace("\n", " ") for c in tr.find_all(["th", "td"])])
        if rows:
            lines.append("| " + " | ".join(rows[0]) + " |")
            lines.append("| " + " | ".join(["---"] * len(rows[0])) + " |")
            for row in rows[1:]:
                lines.append("| " + " | ".join(row) + " |")
            lines.append("")
    elif name == "blockquote":
        lines.append("> " + _inline(node).strip())
        lines.append("")
    elif name in ("div", "section", "article", "header"):
        for child in node.children:
            if isinstance(child, Tag):
                _block(child, lines)
    else:
        text = _inline(node).strip()
        if text:
            lines.append(text)
            lines.append("")


def html_to_md(html: str):
    soup = BeautifulSoup(html, "html.parser")
    header = soup.find("header", class_="docs-page-header")
    title = ""
    if header:
        h1 = header.find("h1")
        title = h1.get_text(strip=True) if h1 else ""
    article = soup.find("article", class_="docs-content")
    lines = []
    if article:
        _block(article, lines)
    md = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return title, md


def structural(slug: str, text: str) -> str:
    import re as _re

    for pattern, repl, flags in STRUCTURAL.get(slug, []):
        text = _re.sub(pattern, repl, text, flags=flags)
    return text


# ---------- API reference from spec ----------


def build_reference(spec: dict) -> str:
    paths = spec.get("paths", {})
    groups = [
        ("پروژه‌ها", "projects"),
        ("توکن‌های API", "security/apitokens"),
        ("کلیدهای SSH", "security/sshkeys"),
        ("ماشین مجازی", "vmmachine"),
        ("باکت و کلیدهای ذخیره‌سازی", "s3/buckets"),
        ("جست‌وجوی اسناد — مدیریت", "search-service/indexes"),
        ("تیکت‌ها", "ticket"),
    ]
    lines = [
        "مرجع زیر همهٔ مسیرهای مدیریت نسخهٔ `v1` را خلاصه می‌کند؛ احراز هویت همهٔ مسیرها با سربرگ `Authorization: Bearer <توکن API پروژه>` انجام می‌شود و پیشوند همهٔ مسیرها `/api/v1/` است.",
        "",
        "برای آدرس پایهٔ API ایت‌سرور، متغیر `ES_API` را از پنل کاربری تنظیم کنید؛ اکثر فهرست‌ها با پوشش `objects` و `meta` پاسخ می‌دهند و جزئیات به‌صورت شیء مستقیم برمی‌گردد.",
        "",
    ]
    for gtitle, key in groups:
        lines.append(f"## {gtitle}")
        lines.append("")
        for path, methods in sorted(paths.items()):
            if key not in path or "reseller" in path:
                continue
            for method, op in methods.items():
                if method not in ("get", "post", "put", "patch", "delete"):
                    continue
                params = [p.get("name", "") for p in op.get("parameters", []) if isinstance(p, dict)]
                extra = []
                if params:
                    extra.append("پارامترها: " + "، ".join(x for x in params if x))
                if op.get("requestBody"):
                    extra.append("بدنهٔ JSON لازم دارد")
                codes = list((op.get("responses") or {}).keys())
                if codes:
                    extra.append("وضعیت‌های پاسخ: " + "، ".join(codes))
                line = f"- `{method.upper()} {path}` — {op.get('summary', '')}"
                if extra:
                    line += " (" + "؛ ".join(extra) + ")"
                lines.append(line)
        lines.append("")
    lines.append("## قراردادهای مشترک")
    lines.append("")
    lines.append("- واحدهای مالی بر حسب تومان با کد `IRT` و ظرفیت باکت بر حسب GiB است.")
    lines.append("- برای عیب‌یابی از گزینهٔ `curl --fail-with-body` استفاده کنید تا بدنهٔ خطا حفظ شود.")
    lines.append("- عملیات ساخت و تغییر منبع ممکن است غیرهمزمان باشد؛ وضعیت نهایی را از جزئیات منبع یا مسیر پیگیری همان سرویس بگیرید.")
    lines.append("")
    return "\n".join(lines)


# ---------- chunking ----------


def est_tokens(text: str) -> int:
    return max(1, int(len(text) / 3.2))


def chunk_doc(doc_id, title, category, tags, body, source_doc, updated=UPDATED):
    import re as _re

    sections = _re.split(r"(?m)^(## .+)$", body)
    pieces = []
    if sections and sections[0].strip():
        pieces.append(("", sections[0].strip()))
    i = 1
    while i < len(sections):
        head = sections[i].strip().lstrip("# ").strip()
        body_txt = sections[i + 1].strip() if i + 1 < len(sections) else ""
        pieces.append((head, f"{sections[i].strip()}\n\n{body_txt}".strip()))
        i += 2
    chunks = []
    cur_lines, cur_path, cur_len = [], [], 0
    for head, text in pieces:
        tlen = est_tokens(text)
        if cur_lines and (cur_len + tlen > 900 or tlen > 1200):
            chunks.append(("\n\n".join(cur_lines), list(cur_path)))
            cur_lines, cur_path, cur_len = [], [], 0
        cur_lines.append(text)
        if head:
            cur_path.append(head)
        cur_len += tlen
        if cur_len >= 500:
            chunks.append(("\n\n".join(cur_lines), list(cur_path)))
            cur_lines, cur_path, cur_len = [], [], 0
    if cur_lines:
        chunks.append(("\n\n".join(cur_lines), list(cur_path)))
    out = []
    for n, (btxt, hpath) in enumerate(chunks, 1):
        if not btxt.strip():
            continue
        out.append({
            "id": f"{doc_id}-c{n:02d}",
            "title": title,
            "category": category,
            "tags": tags,
            "body_md": btxt,
            "heading_path": hpath,
            "updated_at": updated,
            "source_doc": source_doc,
        })
    return out


# ---------- main ----------


def main():
    import re as _re

    cfg = load_config()
    base = cfg["crawl_base"].rstrip("/")
    paths = cfg["paths"]
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120.0"}
    finals = {}
    with httpx.Client(headers=headers, timeout=45, follow_redirects=True) as client:
        for slug, path in paths.items():
            if slug == "reference":
                continue
            r = client.get(base + path)
            r.raise_for_status()
            html = r.content.decode("utf-8")
            _, md = html_to_md(html)
            md = apply_rebrand(md)
            md = structural(slug, md)
            md = _re.sub(r"\n{3,}", "\n\n", md).strip()
            finals[slug] = md
            print(f"fetched {slug}: {len(md)} chars")
        r = client.get(base + "/docs/openapi.json")
        r.raise_for_status()
        spec = r.json()
    finals["reference"] = build_reference(spec)
    aud1 = "ab" + "rbit"
    aud2 = "ابر" + "بیت"
    aud3 = "gateway" + ".ab"
    aud4 = "ریسل" + "ر"
    for slug, (title, category) in META.items():
        md = finals[slug]
        for pat in (aud1, aud2, aud3, aud4):
            if pat.lower() in md.lower():
                raise SystemExit(f"brand audit failed in {slug}: masked-pattern hit")
    # keep brand/faq/guide rows, replace source-derived rows
    docs_path = os.path.join(KNOWLEDGE, "docs.jsonl")
    keep = []
    if os.path.exists(docs_path):
        with open(docs_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if row["id"].startswith("brand-") or row["id"].startswith("faq-"):
                    keep.append(row)
    rows = list(keep)
    for slug, (title, category) in META.items():
        rows.extend(chunk_doc(slug, title, category, TAGS[slug], finals[slug], title))
    tmp = docs_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(tmp, docs_path)
    print(f"docs.jsonl written: {len(rows)} rows (kept {len(keep)} brand/faq rows)")


if __name__ == "__main__":
    main()
