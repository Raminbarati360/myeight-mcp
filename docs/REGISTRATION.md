# ثبت سرورهای ام‌سی‌پی ایت در دایرکتوری‌های عمومی

> **وضعیت: تکمیل‌شده در ۲۰۲۶-۱۲-۱۰** — ریپوی عمومی ساخته شد و هر دو سرور در
> ریجستری رسمی MCP پابلیش شدند. سینک Glama و PulseMCP خودکار است.

## وضعیت گام‌ها

| گام | وضعیت | توضیح |
|---|---|---|
| ۰. ریپوی عمومی GitHub | ✅ انجام شد | https://github.com/Raminbarati360/myeight-mcp (public) |
| ۱. ریجستری رسمی MCP | ✅ انجام شد | پابلیش با `mcp-publisher` در GitHub Actions (OIDC) |
| ۲. Glama | ⏳ سینک خودکار | هر ساعت از ریجستری رسمی سینک می‌کند؛ `glama.json` هم اضافه شد |
| ۳. PulseMCP | ⏳ سینک خودکار | ثبت دستی فعلاً متوقف است؛ بعد از بازگشت از ریجستری رسمی خودکار می‌گیرد |
| ۴. Smithery | ⏸️ اختیاری | فقط curated است (Arcade)؛ ثبت خودکار ندارد |

## چطور دوباره پابلیش کنیم (نسخه جدید)

هر دو فایل `server-seo.json` و `server-design.json` را ویرایش کنید (`version` را
بالا ببرید) و بعد:

```bash
git add -A && git commit -m "release vX.Y.Z" && git push origin main
git tag vX.Y.Z && git push origin vX.Y.Z     # workflow را خودکار اجرا می‌کند
# یا دستی از تب Actions با workflow_dispatch
```

Workflow: `.github/workflows/publish-mcp.yml` — با مجوز `id-token: write` و
`mcp-publisher login github-oidc` احراز هویت می‌شود؛ **هیچ توکن/secret لازم ندارد**.

## لینک‌های ثبت‌شده

- ریجستری رسمی:
  - `io.github.Raminbarati360/myeight-mcp-seo` → https://myeight.digital/mcp/seo/mcp
  - `io.github.Raminbarati360/myeight-mcp-design` → https://myeight.digital/mcp/design/mcp
- API ریجستری: `https://registry.modelcontextprotocol.io/v0/servers?search=raminbarati360`
- Glama (بعد از سینک): https://glama.ai/mcp/servers/@Raminbarati360/myeight-mcp-seo
- PulseMCP (بعد از بازگشت): https://www.pulsemcp.com/submit

## یادداشت‌های مهم

- namespace ریجستری **case-sensitive** است: `io.github.Raminbarati360/...` (با R بزرگ).
- فیلد `description` در server.json حداکثر **۱۰۰ کاراکتر**.
- نوع ریموت باید `"streamable-http"` باشد (`"url"` قدیمی و نامعتبر است).
- Glama برای ایندکس ریپوی متنباز، فایل `glama.json` با `{"owners": ["Raminbarati360"]}`
  را می‌خواند — به ریشهٔ ریپو اضافه شده است.
- یک هفته بعد: سرچ `myeight mcp` در Glama و PulseMCP — لینک لیست‌ها را برای گزارش ذخیره کنید.
