# EIGHT MCP Servers — Web Design & SEO (Persian)

Two production, hosted **remote MCP servers** by **EIGHT (myeight.digital)** — a Persian
web-design & SEO studio. Both servers are **stdlib-only Python**, speak the official
**MCP Streamable HTTP** transport (JSON-RPC 2.0), and are **publicly accessible with no
API key required** (fair-use rate limit applies).

| Server | Endpoint | Info | Tools |
|---|---|---|---|
| **EIGHT Design MCP** | `https://myeight.digital/mcp/design/mcp` | [`/info`](https://myeight.digital/mcp/design/info) | 15 |
| **EIGHT SEO MCP** | `https://myeight.digital/mcp/seo/mcp` | [`/info`](https://myeight.digital/mcp/seo/info) | 17 |

The two servers are **interconnected**: design tools can call SEO tools and vice versa
(`seo_meta_for_page`, `seo_page_audit`, `landing_seo_pack`, `design_guideline`,
`design_review_brief`) — one agent, one workflow, two specialists.

---

## Connect in 30 seconds

### Claude Desktop / Cursor (via `mcp-remote`)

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

### Raw JSON-RPC (any HTTP client)

```bash
# Initialize
curl -X POST https://myeight.digital/mcp/seo/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}'

# List tools
curl -X POST https://myeight.digital/mcp/seo/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# Call a tool
curl -X POST https://myeight.digital/mcp/seo/mcp \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"serp_preview","arguments":{"title":"قیمت طراحی سایت","description":"راهنمای هزینه طراحی سایت با جدول تعرفه شفاف"}}}'
```

> The `Accept` header **must** include both `application/json` and `text/event-stream`
> (Streamable HTTP requirement). `GET /mcp` returns `405` by design — the servers are
> stateless and do not open SSE streams.

Full step-by-step guide (Persian): [`docs/CONNECT.md`](docs/CONNECT.md).

---

## Design server — 15 tools

| Tool | What it does |
|---|---|
| `quote_estimator` | Preliminary price/time estimate based on EIGHT's published tariffs |
| `stack_recommender` | Tech-stack recommendation from a project brief + budget level |
| `design_tokens` | EIGHT brand tokens (colors, fonts, spacing) as JSON |
| `component_guidelines` | Persian RTL, mobile & a11y rules for building site components |
| `accessibility_checklist` | Simplified WCAG checklist in Persian, page by page |
| `ui_pattern` | Structural patterns for landing / product / shop / dashboard / article pages |
| `project_brief` | First-meeting questionnaire that feeds `quote_estimator` |
| `contrast_checker` | Real WCAG 2.1 contrast-ratio math with AA/AAA verdicts |
| `type_scale` | Modular typography scale with h1→body mapping |
| `palette_builder` | 60-30-10 palette from one base color + text contrast checks |
| `spacing_tokens` | Spacing / radius / shadow tokens from a fixed base |
| `rtl_checklist` | Deep Persian RTL checklist: mirroring, digits, icons, direction |
| `seo_meta_for_page` | **Bridge → SEO server**: standard Persian meta title/description |
| `seo_page_audit` | **Bridge → SEO server**: full technical audit for the design team |
| `landing_seo_pack` | **Bridge → SEO server**: Persian meta + `Service` schema in one call |

## SEO server — 17 tools

| Tool | What it does |
|---|---|
| `audit_page` | Live technical SEO audit of any URL, Persian output, score + action list |
| `ai_crawler_check` | Checks `robots.txt` permissions for AI crawlers + `llms.txt` presence (GEO) |
| `generate_meta` | 3 titles + 2 descriptions within the 60 / 120–155 char limits (Persian) |
| `content_brief` | Persian content brief: H2 structure, FAQs, internal-link suggestions |
| `schema_jsonld` | Ready-to-paste JSON-LD (Organization, LocalBusiness, Article, FAQPage, Service…) |
| `keyword_cluster` | Keyword clustering into topic groups mapped to content pillars |
| `serp_preview` | Google SERP preview with truncation warnings |
| `fetch_as_text` | Clean text extraction of any page for competitor analysis |
| `design_guideline` | **Bridge → Design server**: component build rules |
| `heading_outline` | H1/H2/H3 outline extraction with structural issues |
| `link_report` | Internal/external/nofollow link report with anchor texts |
| `image_alt_audit` | Per-image `alt` audit — lists every missing alt |
| `readability_score` | Persian readability: sentence length, long-word density, 0–100 score |
| `sitemap_check` | `sitemap.xml` health: URL counts, index maps, `llms.txt` status |
| `schema_validate` | JSON-LD validation with per-type required fields |
| `redirect_check` | Full redirect-chain trace with per-hop status codes |
| `design_review_brief` | **Bridge → Design server**: component rules for SEO/content reports |

All tool outputs are in **Persian (فارسی)** and designed to be actionable.

---

## Self-hosting

Both servers are dependency-free (Python 3.10+ standard library only):

```bash
git clone https://github.com/Raminbarati360/myeight-mcp.git
cd myeight-mcp/src
python3 design_server.py   # serves http://127.0.0.1:8801/mcp
python3 seo_server.py      # serves http://127.0.0.1:8802/mcp
```

Built-in hardening: per-IP rate limiting (120 req/min), private-network fetch guard,
response size caps, and 30s timeouts on outbound fetches. `GET /info` on either server
returns a human-readable JSON catalog.

## About EIGHT

EIGHT (ایت) designs Persian-first websites and runs SEO/GEO programs for Iranian
businesses. Web: [myeight.digital](https://myeight.digital) · Telegram:
[@raminbarati](https://t.me/raminbarati) · Phone/WhatsApp: +98 912 465 4968.

## License

[MIT](LICENSE) © EIGHT / myeight.digital
