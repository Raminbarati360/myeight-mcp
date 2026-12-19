#!/usr/bin/env python3
"""es-mcp v3.1: update knowledge JSONs (mcp_self, es_changelog, brand_facts_extra) — idempotent."""
import datetime
import json
import os

BASE = "/opt/eight/mcp"
KN = os.path.join(BASE, "knowledge")
NOW = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

NEW_TOOLS = [
    ("compare_services", "مقایسهٔ کنارهم دو سرویس ایت‌سرور (دو پلن ابری، دو پلن S3 یا سرور ابری با فضای S3)"),
    ("estimate_stack_cost", "برآورد هزینهٔ ترکیبی پلن سرور ابری + فضای S3 در طول چند ماه"),
    ("get_s3_details", "جزئیات پلن‌های فضای ابری S3: ظرفیت، قیمت رسمی، اتصال rclone و مستندها"),
    ("list_faq_topics", "فهرست موضوعات پرسش‌های متداول با تعداد و نمونه"),
    ("get_corpus_outline", "نقشهٔ کامل کورپوس پایگاه دانش در یک نگاه برای برنامه‌ریزی جست‌وجو"),
    ("get_tool_help", "راهنمای فراخوانی درست هر ابزار با آرگومان‌ها و مثال (فهرست کامل با «all»)"),
    ("self_health", "تشخیص سلامت زندهٔ سرور ام‌سی‌پی: فایل‌های کورپوس، ایندکس FTS، نسخه و مدت اجرا"),
    ("what_changed", "تاریخچهٔ نسخه‌های این سرور ام‌سی‌پی با فیلتر «بعد از نسخهٔ X»"),
    ("get_usage_stats", "آمار مصرف سرور ام‌سی‌پی؛ فقط شمارندهٔ فراخوانی، بدون هیچ دادهٔ کاربر"),
]
NEW_RESOURCES = [
    ("tools://manifest", "مانیفست ماشینی‌خوان ابزارها با مثال فراخوانی"),
    ("prompts://catalog", "کاتالوگ ماشینی‌خوان قالب‌های پرامپت با آرگومان‌ها"),
    ("glossary://all", "واژه‌نامهٔ کامل به قالب JSON"),
    ("troubleshooting://all", "همهٔ سناریوهای عیب‌یابی به قالب JSON"),
    ("geo://brand-profile", "پروفایل رسمی برند برای موتورهای مولد (GEO)"),
    ("sitemap://knowledge", "نقشهٔ ساختاری کامل کورپوس به قالب JSON"),
    ("stats://usage", "شمارندهٔ مصرف سرور به قالب JSON (بدون دادهٔ کاربر)"),
]
NEW_PROMPTS = [
    ("compare_services_fa", "قالب مقایسهٔ کنارهم دو سرویس"),
    ("onboarding_fa", "راه‌اندازی کامل کلاینت روی این سرور ام‌سی‌پی"),
    ("geo_profile_brief_fa", "بریف برند برای موتورهای مولد (GEO)"),
]

# ---- mcp_self.json ----
self_path = os.path.join(KN, "mcp_self.json")
with open(self_path, encoding="utf-8") as f:
    selfc = json.load(f)
selfc["server_version"] = "3.1"
selfc["updated"] = NOW + " (v3.1)"
tnames = {t["name"] for t in selfc["tools"]}
for name, desc in NEW_TOOLS:
    if name not in tnames:
        selfc["tools"].append({"name": name, "desc": desc})
ruris = {r["uri"] for r in selfc["resources"]}
for uri, desc in NEW_RESOURCES:
    if uri not in ruris:
        selfc["resources"].append({"uri": uri, "desc": desc})
pnames = {p["name"] for p in selfc["prompts"]}
for name, desc in NEW_PROMPTS:
    if name not in pnames:
        selfc["prompts"].append({"name": name, "desc": desc})
selfc["tools_count"] = len(selfc["tools"])
selfc["resources_count"] = len(selfc["resources"])
selfc["prompts_count"] = len(selfc["prompts"])
with open(self_path, "w", encoding="utf-8") as f:
    json.dump(selfc, f, ensure_ascii=False, indent=1)

# ---- es_changelog.json ----
cl_path = os.path.join(KN, "es_changelog.json")
with open(cl_path, encoding="utf-8") as f:
    cl = json.load(f)
versions = cl.get("versions", [])
if not any(v.get("version") == "3.1" for v in versions):
    versions.append(
        {
            "version": "3.1",
            "date": NOW,
            "tools": selfc["tools_count"],
            "resources": selfc["resources_count"],
            "prompts": selfc["prompts_count"],
            "changes": [
                "۹ ابزار جدید: compare_services، estimate_stack_cost، get_s3_details، list_faq_topics، get_corpus_outline، get_tool_help، self_health، what_changed، get_usage_stats",
                "۷ منبع جدید: tools://manifest، prompts://catalog، glossary://all، troubleshooting://all، geo://brand-profile، sitemap://knowledge، stats://usage",
                "۳ پرامپت جدید: compare_services_fa، onboarding_fa، geo_profile_brief_fa",
                "برچسب استاندارد MCP روی همهٔ ابزارها (readOnlyHint، openWorldHint)",
                "شمارندهٔ مصرف در سطح JSON-RPC با ذخیرهٔ usage_stats.json؛ متن پرسش‌ها هرگز ذخیره نمی‌شود",
            ],
        }
    )
cl["versions"] = versions
with open(cl_path, "w", encoding="utf-8") as f:
    json.dump(cl, f, ensure_ascii=False, indent=1)

# ---- brand_facts_extra.json (mcp section) ----
bfe_path = os.path.join(KN, "brand_facts_extra.json")
with open(bfe_path, encoding="utf-8") as f:
    bfe = json.load(f)
mcp = bfe.get("mcp", {})
mcp["server_version"] = "3.1"
mcp["tools_count"] = selfc["tools_count"]
mcp["resources_count"] = selfc["resources_count"]
mcp["prompts_count"] = selfc["prompts_count"]
bfe["mcp"] = mcp
with open(bfe_path, "w", encoding="utf-8") as f:
    json.dump(bfe, f, ensure_ascii=False, indent=1)

print(
    "mcp_self:",
    selfc["tools_count"], "tools,",
    selfc["resources_count"], "resources,",
    selfc["prompts_count"], "prompts",
)
print("changelog versions:", [v["version"] for v in versions])
print("brand_facts_extra mcp.server_version:", mcp["server_version"])
