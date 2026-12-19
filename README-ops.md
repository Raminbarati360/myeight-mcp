# es-mcp — راهنمای عملیاتی سرور MCP ایت‌سرور

نشانی عمومی: `https://mcp.eightserver.com/mcp` — سلامت: `https://mcp.eightserver.com/health`
استک: Python 3.12 + FastMCP (Streamable HTTP) روی `127.0.0.1:8377` + nginx با TLS و rate-limit 30r/m (burst 10) + سرویس systemd.

## ساختار

```
/opt/eight/mcp/
├── server/            server.py، build_index.py، fa_norm.py
├── knowledge/         docs.jsonl، faq.json، brand_facts.json، guides.json، api_reference.md، index.db، meta.json
├── scripts/           resync.sh، resync_build.py، rebrand_map.py
├── tests/             test_smoke.py
├── venv/
├── health.json
└── OPEN_QUESTIONS.md
/etc/es-mcp/source.json   ← کانفیگ محافظت‌شده (perm 600)
/var/log/es-mcp/app.log   ← لاگ اپلیکیشن (logrotate هفتگی)
/etc/systemd/system/es-mcp.service
/etc/nginx/sites-enabled/eit-mcp-eightserver-com.conf
/etc/logrotate.d/es-mcp
```

## دستورهای متداول

```bash
# وضعیت و سلامت
systemctl status es-mcp
systemctl is-enabled es-mcp
curl -s --compressed https://mcp.eightserver.com/health

# ری‌استارت
sudo systemctl restart es-mcp

# بازسازی کورپوس و ایندکس (کراول + بازنویسی + ایندکس + ممیزی + سلامت)
/opt/eight/mcp/scripts/resync.sh

# تست‌های دود
/opt/eight/mcp/venv/bin/python /opt/eight/mcp/tests/test_smoke.py

# ممیزی برند (باید خروجی خالی بدهد؛ الگوها در فایل محافظت‌شدهٔ خارج از مسیر ممیزی هستند)
sudo grep -rniIE --include='*.jsonl' --include='*.json' --include='*.py' --include='*.md' \
  -f /etc/es-mcp/audit-patterns.txt /opt/eight/mcp
```

## Rollback کامل

```bash
# ۱) حذف نقطهٔ پایانی nginx (کانفیگ اصلی سایت را از بکاپ برگردانید اگر ویرایش شده بود)
sudo cp /tmp/es-conf-mcp.bak /etc/nginx/sites-enabled/eit-site-eightserver-com.conf
sudo rm /etc/nginx/sites-enabled/eit-mcp-eightserver-com.conf
sudo nginx -t && sudo systemctl reload nginx

# ۲) توقف و حذف سرویس
sudo systemctl disable --now es-mcp
sudo rm /etc/systemd/system/es-mcp.service /etc/logrotate.d/es-mcp
sudo systemctl daemon-reload

# ۳) حذف فایل‌ها (اختیاری)
sudo rm -rf /opt/eight/mcp /etc/es-mcp /var/log/es-mcp
# ۴) حذف گواهی (اختیاری)
sudo certbot delete --cert-name mcp.eightserver.com
```

## نکته‌های امنیتی

- رمز و کلیدی در هیچ فایلی از این پروژه نیست؛ احراز هویت اختیاری فقط با `ES_MCP_AUTH_TOKEN`.
- لاگ‌ها هدر Authorization را ثبت نمی‌کنند (access_log خاموش در اپ و nginx فقط لاگ استاندارد می‌نویسد).
- نسخهٔ ۱ فقط‌خواندنی است؛ هیچ ابزار نوشتن یا اجرای دستور ندارد.

---

## نسخهٔ ۲ (۲۰۲۶-۱۲-۱۲) — ارتقای «۱۲۰ درجه»

**سرور (server/server.py) از v1 به v2 ارتقا یافت؛ رفتار v1 حفظ شده و همه چیز superset است:**

- ابزارها: ۷ → **۲۳** (افزودن: list_doc_topics، get_doc_page، compare_plans، recommend_plan، estimate_cost، get_troubleshooting، get_security_checklist، get_migration_guide، get_server_specs، get_ordering_info، get_mcp_usage، get_articles، get_tutorials، get_glossary، get_changelog، get_links)
- منابع: ۲ → **۸** (افزودن: docs://toc، guides://{key}، api://reference، facts://brand، pricing://latest، mcp://usage)
- قالب‌های پرامپت: ۲ → **۶** (افزودن: troubleshoot_fa، migration_fa، api_integration_fa، article_writer_fa)
- متغیر سرور: `SERVER_VERSION = "2.0"` — در instructions و لاگ دیده می‌شود.

**فایل‌های دانش جدید (additive؛ کورپوس v1 دست‌نخورده ماند تا resync بدون تغییر کار کند):**

```
knowledge/guides_extra.json        ۶ راهنمای جدید (داکر، DNS/دامنه، بکاپ، پایش، امنیت، مهاجرت)
knowledge/troubleshooting.json     ۱۶ سناریوی عیب‌یابی ساختاریافته
knowledge/glossary.json            ۲۸ اصطلاح فارسی
knowledge/articles.json            ایندکس مقالات/آموزش‌ها/مستندات سایت برای link building
knowledge/faq_extra.json           ۱۰ پرسش‌وپاسخ جدید (با v1 ادغام می‌شود)
knowledge/brand_facts_extra.json   infra + mcp facts (با brand_facts.json ادغام می‌شود)
```

- server.py این فایل‌ها را در startup با graceful fallback می‌خواند؛ اگر فایل حذف شود فقط کم می‌شود، سرویس نمی‌میرد.
- `health.json` حالا `server_version/tools/resources/prompts` هم دارد.
- توضیح یونیت systemd: «read-only v2 — 23 tools».
- بکاپ v1: `/opt/eight/mcp/.bak-v1-2026-12-12/`

**تست‌ها:** `tests/test_smoke.py` حالا ۶۷ چک دارد (شامل regression v1 + همهٔ ابزارهای v2 + ممیزی برند).

**محتوای سایت (دیتابیس StorePage، بدون ری‌بیلد ایمیج):**

- ۲ مقالهٔ جدید MCP: `mcp/mcp-security` و `mcp/mcp-troubleshooting` (sp-es-mcp-art7/8)
- هاب `mcp`: فهرست ابزارها به ۲۳ رسید + ۲ مقالهٔ جدید + ۴ FAQ جدید
- صفحهٔ مستندات جدید `docs/mcp` + افزودن گروه «سرور ام‌سی‌پی» به ایندکس `docs`
- sitemap.xml و rss/llms داینامیک‌اند و صفحات جدید را خودکار پوشش می‌دهند.

**هماهنگی با چت پیشخوان:** هیچ فایل admin/panel/theme تغییر نکرده؛ فقط مسیرهای /opt/eight/mcp/* و ردیف‌های StorePage با slugهای mcp/* و docs/mcp.

---

## نسخهٔ ۳ (۲۰۲۶-۱۲-۱۳) — ارتقای «۱۰۰ درجه کامل‌تر»

**سرور (server/server.py) از v2 به v3 ارتقا یافت؛ رفتار v1/v2 حفظ شده و همه‌چیز superset است:**

- ابزارها: ۲۳ → **۳۲** (افزودن: search_knowledge جست‌وجوی یکپارچهٔ همهٔ منابع، get_answer_pack بستهٔ پاسخ ضدتوهم با استناد رسمی برای GEO، get_use_cases کارت‌های کاربرد سناریومحور، get_plan_details نگاه عمیق به یک پلن، estimate_s3_cost برآورد هزینهٔ S3 با تحلیل امن قیمت‌های فارسی، get_quickstart مسیر شروع سریع پنج‌گامی، get_services_overview نقشهٔ کامل خدمات، get_mcp_tools کاتالوگ خودتوصیفی، get_knowledge_stats آمار و تازگی کورپوس)
- منابع: ۸ → **۱۲** (افزودن: usecases://all، self://catalog، changelog://es-mcp، stats://corpus)
- قالب‌های پرامپت: ۶ → **۱۰** (افزودن: geo_answer_fa، plan_advisor_fa، ticket_draft_fa، setup_plan_fa)
- بلوک اتصال Windsurf و Gemini CLI به get_mcp_usage اضافه شد (در کنار Claude Desktop، Cursor، VS Code و Claude Code)
- محدودسازی طول ورودی (_cap) در ابزارهای جدید؛ سازگار و همیشه با پاسخ صادقانه در حالت بی‌نتیجه
- متغیر سرور: `SERVER_VERSION = "3.0"` — در instructions و لاگ دیده می‌شود.

**فایل‌های دانش جدید (additive؛ کورپوس v1/v2 دست‌نخورده ماند تا resync بدون تغییر کار کند):**

```
knowledge/use_cases.json        ۱۰ کارت کاربرد عملی سناریومحور (پلن + گام‌ها + لینک‌های رسمی)
knowledge/mcp_self.json         کاتالوگ خودتوصیفی سرور — منبع واحد ابزارها/منابع/پرامپت‌ها
knowledge/es_changelog.json     تاریخچهٔ نسخه‌های همین سرور
knowledge/faq_v3.json           ۸ پرسش‌وپاسخ جدید (با v1/v2 ادغام می‌شود؛ مجموع ۳۰)
```

- `knowledge/brand_facts_extra.json`: بخش mcp به‌روز شد (server_version: 3.0، tools_count: 32، resources_count: 12، prompts_count: 10).
- server.py این فایل‌ها را در startup با graceful fallback می‌خواند؛ اگر فایل حذف شود فقط کم می‌شود، سرویس نمی‌میرد.

**سلامت و خط تولید:**

- `scripts/health_build.py` جدید: health.json حالا شامل server_version، tools/resources/prompts، docs_rows، faq_count، guides_count، سناریوهای عیب‌یابی، واژه‌نامه، مقالات و کارت‌های کاربرد است.
- `scripts/resync.sh`: پس از ممیزی برند، health را با health_build.py می‌سازد (بخش قدیمی printf حذف شد).
- `tests/test_smoke.py` حالا **۱۹۶ چک** دارد (رجکشن v1/v2 + همهٔ ابزارها/منابع/پرامپت‌های v3 + سازگاری کاتالوگ خودتوصیفی با ثبت واقعی FastMCP + تحلیل قیمت S3 + ممیزی برند).
- `tests/verify_live.py` جدید: تأیید زندهٔ endpoint عمومی (initialize، tools/list، tools/call واقعی، resources/list، prompts/list) — خروجی v3: «LIVE VERIFY: OK».

**بکاپ v2:** `/opt/eight/mcp/.bak-v2-2026-12-13/` (بدون venv — venv از requirements.txt قابل بازسازی است)

**توصیف یونیت:** «EightServer MCP knowledge server (es-mcp, read-only v3 — 32 tools)»

**هماهنگی با چت موازی (پیشخوان):** فقط فایل‌های `/opt/eight/mcp/*` و یونیت `es-mcp.service` تغییر کرد؛ هیچ تغییری در nginx، کانتینرهای storefront/admin/api، منو، دیتابیس سایت یا پیشخوان داده نشد. فقط سرویس es-mcp ری‌استارت شد.

---

## نسخهٔ ۳.۱ (۲۰۲۶-۱۲-۱۴) — ارتقای «۱۰۰ درجه کامل‌تر» (تکمیل قابلیت‌ها)

**سرور (server/server.py) از v3 به v3.1 ارتقا یافت؛ رفتار v1/v2/v3 حفظ شده و همه‌چیز superset است:**

- ابزارها: ۳۲ → **۴۱** (افزودن: compare_services مقایسهٔ کنارهم دو سرویس — دو پلن ابری، دو پلن S3 یا ابری در برابر S3؛ estimate_stack_cost برآورد ترکیبی سرور+ذخیره‌سازی؛ get_s3_details جزئیات پلن‌های S3 با راهنمای rclone؛ list_faq_topics نقشهٔ موضوعات FAQ؛ get_corpus_outline نقشهٔ کامل کورپوس در یک نگاه؛ get_tool_help راهنمای فراخوانی درست هر ابزار با آرگومان و مثال؛ self_health تشخیص سلامت زنده؛ what_changed تاریخچهٔ نسخه‌ها با فیلتر «بعد از نسخهٔ X»؛ get_usage_stats آمار مصرف)
- منابع: ۱۲ → **۱۹** (افزودن: tools://manifest مانیفست ماشینی‌خوان، prompts://catalog، glossary://all، troubleshooting://all، geo://brand-profile پروفایل برند برای موتورهای مولد، sitemap://knowledge نقشهٔ ساختاری کورپوس، stats://usage شمارندهٔ مصرف)
- قالب‌های پرامپت: ۱۰ → **۱۳** (افزودن: compare_services_fa، onboarding_fa، geo_profile_brief_fa)
- **برچسب استاندارد MCP روی همهٔ ۴۱ ابزار:** `readOnlyHint=true، openWorldHint=false` (در tools/list قابل خواندن توسط کلاینت‌ها)
- **رصد مصرف در سطح JSON-RPC:** میان‌افزار `UsageCounter` فراخوانی‌های initialize/tools/list/tools/call/prompts/get/resources/read را می‌شمارد و در `usage_stats.json` ذخیره می‌کند؛ **فقط شمارنده — هیچ متن پرسش، پاسخ یا دادهٔ کاربر ذخیره نمی‌شود.** خواندن با get_usage_stats یا stats://usage.
- متغیر سرور: `SERVER_VERSION = "3.1"`.

**فایل‌های دانش به‌روز (توسط scripts/update_knowledge_v31.py — ایدمپوتنت):**

```
knowledge/mcp_self.json          tools_count: 41، resources_count: 19، prompts_count: 13، server_version: 3.1
knowledge/es_changelog.json      رکورد نسخهٔ 3.1 اضافه شد
knowledge/brand_facts_extra.json بخش mcp: server_version 3.1، tools_count 41
```

**تست‌ها و راستی‌آزمایی:**

- `tests/test_v31.py` جدید: **۳۸ چک** (همهٔ ابزارها/منابع/پرامپت‌های v3.1 + annotations + سازگاری TOOL_ARG_HELP با کاتالوگ + حریم خصوصی usage).
- `tests/test_smoke.py` به‌روز شد: **۲۲۴ چک** (تعدادها به ۴۱/۱۹/۱۳ و نسخهٔ ۳.۱).
- `tests/verify_live_v31.py` جدید: تأیید زندهٔ ۲۱ چکی endpoint عمومی — خروجی: «live total: 21 passed, 0 failed».

**نکتهٔ عملی:** تست‌های زنده باید با فاصلهٔ ≥۲ ثانیه بین فراخوانی اجرا شوند (سقف nginx: 30r/m، burst 10)؛ verify_live_v31.py خودش ۲.۲ ثانیه مکث دارد.

**بکاپ v3.0:** `/opt/eight/mcp/.bak-v3.0-2026-12-14/`

**توصیف یونیت:** «EightServer MCP knowledge server (es-mcp, read-only v3.1 — 41 tools)»

**هماهنگی با چت‌های دیگر:** فقط `/opt/eight/mcp/*` و یونیت es-mcp تغییر کرد؛ nginx دست‌نخورده؛ هیچ کانتینر یا دیتابیس دیگری لمس نشد. وضعیت sitemap.xml (200، ۱۱۸۹ آدرس با همهٔ صفحات mcp/docs/tutorials) و سلامت منوی ام‌سی‌پی/مستندات در صفحهٔ اصلی در همین تاریخ راستی‌آزمایی شد.
