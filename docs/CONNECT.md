# راهنمای کامل اتصال به سرورهای ام‌سی‌پی ایت (MCP)

این راهنما همهٔ روش‌های اتصال به دو سرور ام‌سی‌پی ایت را قدم‌به‌قدم توضیح می‌دهد.
هیچ کلید API لازم نیست؛ سرورها عمومی و بدون احراز هویت‌اند (با محدودیت نرخ منصفانه).

## نشانی سرورها

| سرور | Endpoint | کاتالوگ |
|---|---|---|
| طراحی سایت ایت | `https://myeight.digital/mcp/design/mcp` | https://myeight.digital/mcp/design/info |
| سئو ایت | `https://myeight.digital/mcp/seo/mcp` | https://myeight.digital/mcp/seo/info |

ترنسپورت هر دو: **MCP Streamable HTTP (JSON-RPC 2.0)** — بدون نشست و بدون SSE.

---

## ۱) اتصال از Claude Desktop

فایل تنظیمات را باز کنید (در ویندوز `%APPDATA%\Claude\claude_desktop_config.json`
و در مک `~/Library/Application Support/Claude/claude_desktop_config.json`) و این را اضافه کنید:

```json
{
  "mcpServers": {
    "eight-seo": {
      "command": "npx",
      "args": ["-y", "mcp-remote@latest", "https://myeight.digital/mcp/seo/mcp"]
    },
    "eight-design": {
      "command": "npx",
      "args": ["-y", "mcp-remote@latest", "https://myeight.digital/mcp/design/mcp"]
    }
  }
}
```

بعد از ذخیره، Claude Desktop را یک‌بار ببندید و باز کنید. در گفتگو باید ابزارهای
`audit_page`، `generate_meta`، `quote_estimator` و… دیده شوند.

پیش‌نیاز: نسخهٔ به‌روز Node.js (برای اجرای `mcp-remote`).

## ۲) اتصال از Cursor

فایل `~/.cursor/mcp.json` را باز کنید و همان بلوک بالا را داخلش بگذارید:

```json
{
  "mcpServers": {
    "eight-seo": {
      "command": "npx",
      "args": ["-y", "mcp-remote@latest", "https://myeight.digital/mcp/seo/mcp"]
    },
    "eight-design": {
      "command": "npx",
      "args": ["-y", "mcp-remote@latest", "https://myeight.digital/mcp/design/mcp"]
    }
  }
}
```

سپس در Cursor: `Settings → MCP` — دو سرور ایت باید با چراغ سبز ظاهر شوند.

## ۳) اتصال از هر کلاینت MCP دیگر (Cherry Studio، VS Code Copilot و…)

هر کلاینتی که «Remote MCP / URL» دارد، مستقیم این نشانی را می‌پذیرد:

- نوع ترنسپورت: `Streamable HTTP` (در برخی کلاینت‌ها با نام `HTTP` یا `Remote`)
- URL: یکی از دو Endpoint جدول بالا
- هدرهای سفارشی: لازم نیست (بدون کلید)

## ۴) تست با curl (بدون هیچ کلاینتی)

```bash
# مقداردهی اولیه
curl -X POST https://myeight.digital/mcp/seo/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}'

# فهرست ابزارها
curl -X POST https://myeight.digital/mcp/seo/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# فراخوانی یک ابزار (نمونهٔ واقعی)
curl -X POST https://myeight.digital/mcp/seo/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"audit_page","arguments":{"url":"https://myeight.digital/mcp/"}}}'
```

## ۵) اجرای محلی (سلف‌هاست)

هر دو سرور فقط با کتابخانهٔ استاندارد پایتون کار می‌کنند (بدون pip):

```bash
git clone https://github.com/Raminbarati360/myeight-mcp.git
cd myeight-mcp/src
python3 design_server.py   #  http://127.0.0.1:8801/mcp
python3 seo_server.py      #  http://127.0.0.1:8802/mcp
```

و در کلاینت، آدرس محلی را بدهید؛ مثلاً `http://127.0.0.1:8802/mcp`.

---

## نکته‌ها و خطاهای رایج

| نشانه | علت و راه‌حل |
|---|---|
| `405` روی `GET /mcp` | طبیعی است — سرورها بدون نشست‌اند؛ فقط `POST` بزنید. |
| هدر `Accept` رد می‌شود | حتماً `application/json, text/event-stream` با هم ارسال شود. |
| `429` | محدودیت نرخ (۱۲۰ درخواست در دقیقه برای هر IP) — کمی صبر کنید. |
| خروجی فارسی به‌هم‌ریخته | انکودینگ ترمینال را UTF-8 کنید (`export LANG=C.UTF-8`). |
| ابزارهای پل کار نمی‌کنند | ابزارهای پل (`seo_page_audit` و…) سرور خواهر را صدا می‌زنند؛ در سلف‌هاست هر دو سرور را با هم بالا بیاورید. |

## پشتیبانی

مشاورهٔ اولیهٔ ایت رایگان و بدون تعهد است:

- تلگرام: [@raminbarati](https://t.me/raminbarati)
- تلفن/واتساپ: +98 912 465 4968 — ۰۹۱۲ ۴۶۵ ۴۹۶۸
- صفحهٔ تماس: https://myeight.digital/contact/
