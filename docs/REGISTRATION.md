# ثبت سرورهای ام‌سی‌پی ایت در دایرکتوری‌های عمومی

ترتیب پیشنهادی اجرا (هر گام خط بعدی را آسان‌تر می‌کند):

1. ساخت ریپوی عمومی گیت‌هاب (پیش‌نیاز همهٔ گام‌ها)
2. ریجستری رسمی MCP (بقیهٔ دایرکتوری‌ها از آن سینک می‌شوند)
3. Glama — 4. PulseMCP — 5. Smithery

---

## گام ۰ — ساخت ریپوی عمومی (روی سرور آلمان، `gh` از قبل لاگین است: Raminbarati360)

```bash
cd /root/myeight-mcp
git init -b main
git add -A
git commit -m "EIGHT MCP servers — public release v2.0.0 (design + seo)"
gh repo create myeight-mcp --public --source=. --remote=origin --push
```

نتیجه: `https://github.com/Raminbarati360/myeight-mcp` عمومی می‌شود.
(ریپو باید public بماند؛ Glama فقط ریپوی عمومی را ایندکس می‌کند.)

---

## گام ۱ — ریجستری رسمی MCP (مهم‌ترین)

- مخزن رسمی: https://github.com/modelcontextprotocol/registry
- دو فایل آمادهٔ این ریپو را مبنا بگذارید: `server-seo.json` و `server-design.json`
- فرایند فعلی ثبت: فورکِ مخزن ریجستری → افزودن فایل server.json خود → Pull Request.
  قبل از ارسال، فرمت و فیلدها را با آخرین راهنمای همان مخزن (پوشهٔ docs) تطبیق دهید —
  قالب server.json هنوز به‌سرعت تکامل می‌خورد و ممکن است فیلدهای الزامی جدید اضافه شده باشد.
- چرا اول این؟ Glama هر ساعت endpointهای منتشرشده در ریجستری رسمی را سینک می‌کند و
  PulseMCP هم از ریجستری رسمی تغذیه می‌شود؛ یعنی با یک ثبت، دو دایرکتوری دیگر هم پوشش داده می‌شوند.

نکته: چون این سرورها remote/hosted هستند، در server.json از بخش `remotes`
(نه `packages`) استفاده شده است — از قبل آماده است.

## گام ۲ — Glama (دو مسیر ممکن)

**مسیر الف — Connector (سریع‌ترین؛ برای سرور hosted):**
1. https://glama.ai/mcp/connectors → دکمهٔ **Add Server** → تب **Hosted endpoint**
2. نام + توضیح کوتاه + URL (HTTPS با ترنسپورت streamable-http):
   - `https://myeight.digital/mcp/seo/mcp`
   - `https://myeight.digital/mcp/design/mcp`
3. Glama هر ساعت سلامت سرور را با initialize + tools/list چک می‌کند (بدون اجرای tools/call).

**مسیر ب — ایندکس ریپوی متنباز:**
- https://glama.ai/mcp/servers → **Add MCP Server** → آدرس ریپوی گیت‌هاب را بدهید.
  در ایندکس اولیه: تشخیص لایسنس، اسکن امنیتی و تست سلامت انجام می‌شود.
- برای نگهداری لیست، می‌توانید فایل `glama.json` با نام کاربری مالک به ریشهٔ ریپو اضافه کنید:
  `{"owners": ["raminbarati360"]}` (فقط نام کاربرهای مجاز گیت‌هاب).

اگر گام ۱ (ریجستری رسمی) انجام شود، ثبت جداگانه در Glama لازم نیست — خودکار سینک می‌شود.

## گام ۳ — PulseMCP

- فرم ثبت: https://www.pulsemcp.com/submit (ثبت دستی؛ بعد از بازبینی منتشر می‌شود)
- برای هر سرور یک‌بار ثبت کنید. داده‌های پیشنهادی:
  - نام: `EIGHT SEO MCP (Persian)` / `EIGHT Design MCP (Persian)`
  - URL: Endpoint های جدول بالا
  - تعداد ابزار: ۱۷ سئو / ۱۵ طراحی
  - توضیح: از description فایل‌های server-*.json کپی کنید
- PulseMCP همچنین از ریجستری رسمی تغذیه می‌شود؛ اگر گام ۱ انجام شود، منتشر شدن خودکار هم محتمل است.

## گام ۴ — Smithery

- https://smithery.ai (امروز بخشی از Arcade است)
- سرورهای remote از طریق همان سایت ثبت می‌شوند؛ فایل `smithery.yaml` فقط برای سرورهایی لازم است
  که بخواهید Smithery خودش بیلد و هاستشان کند — در حال حاضر ضرورتی ندارد.
- اگر بعداً خواستید Smithery هاستش کند: در smithery.yaml دستور `start` (اجرای python3 src/seo_server.py
  در داکر) تعریف می‌شود؛ ساختار دقیق را از مستندات آن روز smithery بگیرید.

---

## چک‌لیست نهایی پس از ثبت

- [ ] ریپوی عمومی ساخته و پوش شد (`/root/myeight-mcp`)
- [ ] server-seo.json و server-design.json در PR ریجستری رسمی
- [ ] Glama connector برای هر دو endpoint ثبت و بعد از اولین health-check سبز شد
- [ ] PulseMCP برای هر دو سرور ثبت شد
- [ ] (اختیاری) Smithery
- [ ] یک هفته بعد: سرچ `myeight mcp` در هر دایرکتوری — لینک لیست را برای گزارش ذخیره کنید

## پیوست — محتوای پیشنهادی برای فیلد توضیح (کپی مستقیم)

**SEO:** Production remote SEO MCP server by EIGHT (myeight.digital): live technical
audits, Persian meta generation, JSON-LD schema, keyword clustering, AI-crawler &
llms.txt (GEO) checks, sitemap, redirect and readability diagnostics. 17 tools,
Streamable HTTP, no API key. Endpoint: https://myeight.digital/mcp/seo/mcp

**Design:** Production remote web-design MCP server by EIGHT (myeight.digital):
tariff-based estimates, stack recommendations, brand tokens, Persian RTL & WCAG
checklists, real contrast math, type scale, palette and spacing tools. 15 tools,
Streamable HTTP, no API key. Endpoint: https://myeight.digital/mcp/design/mcp
