# راهنمای ثبت سرور ام‌سی‌پی ایت‌سرور در رجیستری‌ها

تاریخ آماده‌سازی: ۲۰۲۶-۱۲-۱۵ — همهٔ متن‌ها آمادهٔ کپی هستند.

## وضعیت خلاصه

| رجیستری | وضعیت | روش |
|---|---|---|
| MCP Registry رسمی (modelcontextprotocol) | متریال آماده — `server.json` معتبر | ثبت نیازمند اکانت GitHub (PR یا API) — دستی |
| mcp.so | متن آماده | فرم وب ساده با URL — دستی، ۲ دقیقه |
| glama.ai | متن آماده | لاگین با GitHub + فرم افزودن سرور — دستی |
| PulseMCP | متن آماده | فرم «Add server» در سایت — دستی |
| Smithery | `smithery.yaml` آماده | لاگین GitHub + ثبت URL ریموت — دستی |
| IndexNow | ✅ انجام شد | ۱۱۹۰ URL ثبت شد — HTTP 200 |

## داده‌های ثابت (در همه فرم‌ها یکسان)

- **Endpoint:** `https://mcp.eightserver.com/mcp` (streamable-http)
- **Health:** `https://mcp.eightserver.com/health`
- **Landing:** `https://eightserver.com/mcp` — **Docs:** `https://eightserver.com/docs/mcp`
- **Version:** 4.0 — **Tools:** ۴۴ — **Resources:** ۱۹ — **Prompts:** ۱۳
- **دسترسی:** عمومی، فقط‌خواندنی، بدون کلید — محدودیت ۳۰ درخواست در دقیقه برای هر IP
- **کانفیگ اتصال (برای نمایش در صفحهٔ رجیستری):**
```json
{"mcpServers": {"eight-mcp": {"url": "https://mcp.eightserver.com/mcp"}}}
```

## ۱) MCP Registry رسمی — `server.json`

فایل معتبر طبق اسکیمای رسمی در همین پوشه موجود است (`server.json`).
دو مسیر ثبت:
1. **GitHub PR (پیشنهادی):** در `github.com/modelcontextprotocol/registry` فایل `server.json` را در مسیر servers/ اضافه کنید — متن و فایل همین پوشه کافی است.
2. **API:** با توکن از `registry.modelcontextprotocol.io` متد `POST /v0/servers` با همین JSON.

نکته: namespace پیشنهادی `com.eightserver/eight-mcp` است؛ اگر گیت‌هاب دارید، `io.github.<user>/eight-mcp` هم قابل قبول است.

## ۲) mcp.so

به `mcp.so/submit` بروید، URL سرور را بگذارید: `https://mcp.eightserver.com/mcp`
توضیح کوتاه انگلیسی را از `descriptions.md` (بخش «انگلیسی — کوتاه») کپی کنید. بدون لاگین ثبت می‌شود.

## ۳) glama.ai

در `glama.ai/mcp/servers` با اکانت GitHub لاگین کنید → «Add server» → URL ریموت را بدهید.
Glama خودش tools/list را می‌کشد؛ توضیح را از `descriptions.md` بگذارید.

## ۴) PulseMCP

در `pulsemcp.com` فرم «Add a server» → URL + توضیح کوتاه + دستهٔ «Hosting / Cloud Infrastructure».
ایمیل تأیید می‌فرستد؛ توضیح از `descriptions.md`.

## ۵) Smithery

در `smithery.ai` با GitHub لاگین → «Add server» → نوع Remote → URL:
`https://mcp.eightserver.com/mcp`
`smithery.yaml` این پوشه برای مستندسازی/PR آینده است (این سرور ریموت‌آنلی است و کانتینر stdio ندارد).

## نکات پس از ثبت

- بعد از ثبت در هر رجیستری، لینک پروفایل سرور را به `knowledge` سرور اضافه کنید تا ابزار `get_links` آن را استناد دهد.
- **IndexNow (انجام‌شده):** کلید `bf430deba9fa8f22d99d64e9b09af8cf` (فایل در `/opt/eight/www/geo/`، رکورد در `/opt/eight/indexnow-key.record`) — ارسال ۱۱۹۰ URL با HTTP 200. برای به‌روزرسانی‌های بعدی فقط URLهای تغییرکرده را با همین کلید به `https://api.indexnow.org/indexnow` بفرستید.

## وضعیت ۲۰۲۶-۱۲-۱۶ (C1 — فاز GEO بیرون سایت)
- ریپو گیت‌هاب Raminbarati360/myeight-mcp اصلاح شد: README جدید (eight-mcp v4.0/۴۴ ابزار + بخش لگاسی myeight)، توضیحات، homepage، topics، و افزودن server.json و smithery.yaml به ریشهٔ ریپو (کامیت c2afc97). بکاپ: /opt/eight/backups/github-myeight-mcp-pre-20261216-0842/
- IndexNow موج ۳-ب: ۳ URL (docs/mcp-tools، /mcp، llms-full.txt) → HTTP 200.
- احراز دامنهٔ رجیستری رسمی: کلید Ed25519 در registry/keys/mcp-reg-auth.key.pem؛ کلید عمومی روی https://eightserver.com/.well-known/mcp-registry-auth (بلاک nginx افزوده شد — بکاپ: /opt/eight/backups/nginx-pre-mcpreg-20261216-0845.conf). مسیر HTTP از سرور ایران مسدود است (GCP↔Iran)؛ مسیر github-at هم توکن gho_ را نمی‌پذیرد → انتشار با device-flow گیت‌هاب انجام می‌شود.
- namespace فعال برای انتشار: io.github.raminbarati360/eight-mcp (نسخهٔ com.eightserver در server.json.com-eightside.bak محفوظ است؛ وقتی ارتباط GCP با دامنه برقرار شد می‌توان با همان منتشر کرد).

## وضعیت ۲۰۲۶-۱۲-۱۷ (C1 — فاز GEO بیرون سایت)
- ✅ **رجیستری رسمی MCP: ثبت کامل و ACTIVE شد** — `io.github.Raminbarati360/eight-mcp@4.0.0`، ریموت `https://mcp.eightserver.com/mcp`، publishedAt `2026-12-16T21:57:45Z`، isLatest=true. وریفای: جستجوی `?search=io.github.Raminbarati360` سه سرور فعال برمی‌گرداند (eight-mcp + design + seo).
- **نکتهٔ مهم namespace:** نام‌ها حساس به حروف هستند — فقط `io.github.Raminbarati360` (با R بزرگ) مجاز به انتشار است. نسخهٔ lowercase رد می‌شود (403).
- `server.json` این پوشه با R بزرگ هم‌گام شد (برابر نسخهٔ منتشرشده؛ فیلدهای `_meta` سفارشی `com.eightserver/*` توسط رجیستری ذخیره/نمایش داده نمی‌شوند و مانع به‌روزرسانی هم‌نسخه هستند — تغییر محتوا یعنی bump نسخه).
- Smithery: `smithery.yaml` آماده است؛ ثبت نهایی نیازمند لاگین GitHub در smithery.ai → Add server → نوع Remote → URL ریموت.
- mcp.so / Glama / PulseMCP: متن‌ها در `descriptions.md` آماده — ثبت فرم‌ها دستی است (mcp.so پشت Cloudflare).
- چک ایمیل‌های وریفیکیشن معلق شد (پلاگین Gmail نیازمند اتصال مجدد).

## وضعیت ۲۰۲۶-۱۲-۱۷ (C1 — ثبت دایرکتوری‌ها، اجرای خودکار با مرورگر)
- ✅ **Glama: هر سه سرور لیست + OWNERSHIP VERIFIED شد** (Claim with GitHub — اکانت متصل @Raminbarati360):
  - `https://glama.ai/mcp/connectors/io.github.Raminbarati360/eight-mcp` — Status: Healthy، Uptime 100٪، ۴۴ ابزار، امتیاز 3.1/5 (پیشنهاد Glama: تفکیک ابزارهای نزدیک‌به‌هم مانند get_pricing / get_price_table / estimate)
  - `https://glama.ai/mcp/connectors/io.github.Raminbarati360/myeight-mcp-seo` ✅
  - `https://glama.ai/mcp/connectors/io.github.Raminbarati360/myeight-mcp-design` ✅
  - نکته: Glama endpointهای رجیستری رسمی را ساعتی ایمپورت می‌کند؛ فرم Add فقط برای لیستینگ سریع‌تر بود و چون از قبل ایمپورت شده بود، مسیر Claim رفتیم.
- ⛔ **Smithery: دیگر پذیرای ثبت نیست** — از ۳۱ اکتبر ۲۰۲۶ Smithery فقط یک دایرکتوری منتخبِ Arcade است (۲۱۵ سرور کیوریت‌شده، بدون هیچ فرم Add/Submit). `smithery.yaml` صرفاً مرجع می‌ماند؛ در صورت تمایل، کیوریشن باید از Arcade (docs.arcade.dev) درخواست شود.
- ⏸️ **PulseMCP: ثبت‌ها موقتاً متوقف است** (اعلام رسمی؛ بدون تاریخ بازگشایی). پس از بازگشایی، سرورهای رجیستری رسمی را خودکار برمی‌دارد — ما در رجیستری رسمی ACTIVE هستیم، پس پوشش خواهیم بود.
- 💰 **mcp.so: ثبت فقط پولی شده** (۶۹ دلار یک‌بار — انتشار فوری + بج تایید + دوفالو). مسیر رایگان حذف شده است. تصمیم پرداخت با مالک.
- 📬 صندوق info@eightserver.com (maildir سرور mail.eightserver.com) چک شد — هیچ ایمیل وریفیکیشن دایرکتوری در انتظار نیست.
- امنیت: اعتبارنامه‌ها فقط از فایل آپلودی در حافظهٔ اسکریپت‌ها خوانده شد؛ در هیچ فایل، لاگ یا خروجی‌ای ذخیره/چاپ نشد. توصیه: پس از این اشتراک‌گذاری، رمز گیت‌هاب و پنل‌ها چرخش شود.
