#!/usr/bin/env python3
"""DoD QA test: run the 10 sample Persian questions through MCP tools.

Uses the JSON-RPC endpoint on 127.0.0.1:8377 (as nginx would serve it) and
writes qa_results.json next to this script.
"""
import json
import os
import sys
import urllib.request

URL = os.environ.get("ES_MCP_QA_URL", "http://127.0.0.1:8377/mcp")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qa_results.json")

QUESTIONS = [
    ("پلن‌های سرور ابری ایت‌سرور و قیمت‌ها چیست؟", "get_pricing", {}),
    ("چطور اولین سرورم را راه‌اندازی کنم؟", "get_setup_guide", {"topic": "اولین سرور"}),
    ("چطور کلید SSH اضافه کنم؟", "get_setup_guide", {"topic": "کلید ssh"}),
    ("تفاوت سرور ابری و سرور مجازی چیست؟", "get_faq", {"topic": "تفاوت سرور ابری و سرور مجازی"}),
    ("چطور با rclone به باکت ایت‌سرور متصل شوم؟", "get_setup_guide", {"topic": "rclone"}),
    ("خطای 401 و 403 چه معنایی دارند؟", "get_faq", {"topic": "خطای 401 403"}),
    ("چطور توکن API بسازم؟", "get_setup_guide", {"topic": "توکن API"}),
    ("برای RAG کدام پلن مناسب است؟", "get_faq", {"topic": "RAG پلن"}),
    ("پشتیبانی چطور در دسترس است؟", "get_support_channels", {}),
    ("چطور سند به موتور جست‌وجو بفرستم؟", "get_setup_guide", {"topic": "ارسال سند به جست‌وجوی اسناد"}),
]


def post(payload, session=None, extra_headers=None):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["mcp-session-id"] = session
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(URL, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        sid = resp.headers.get("mcp-session-id")
        body = resp.read().decode("utf-8")
        return sid, body


def parse_sse_or_json(body):
    if body.startswith("event:"):
        for line in body.splitlines():
            if line.startswith("data:"):
                return json.loads(line[5:].strip())
    return json.loads(body)


def main():
    results = []
    sid, body = post({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "qa-test", "version": "1.0"}},
    })
    session = sid
    post({"jsonrpc": "2.0", "method": "notifications/initialized"}, session)

    # sanity: search_docs
    sid2, body2 = post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                        "params": {"name": "search_docs", "arguments": {"query": "ساخت توکن API"}}}, session)
    d = parse_sse_or_json(body2)
    txt = ""
    for c in d["result"]["content"]:
        if c.get("type") == "text":
            txt = c["text"]
    ok = "قطعهٔ مرتبط" in txt
    results.append({"q": "search sanity: ساخت توکن API", "tool": "search_docs", "ok": ok, "answer": txt[:1200]})

    for i, (q, tool, args) in enumerate(QUESTIONS, start=10):
        _sid, body = post({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                           "params": {"name": tool, "arguments": args}}, session)
        d = parse_sse_or_json(body)
        txt = ""
        for c in d.get("result", {}).get("content", []):
            if c.get("type") == "text":
                txt = c["text"]
        ok = bool(txt.strip()) and "شناخته نشد" not in txt[:80] and "یافت نشد" not in txt[:120]
        results.append({"q": q, "tool": tool, "ok": ok, "answer": txt[:1500]})
        print(f"[{i-9}/10] {'OK ' if ok else 'BAD'} {q[:40]}")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    passed = sum(1 for r in results if r["ok"])
    print(f"QA passed {passed}/{len(results)} -> {OUT}")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
