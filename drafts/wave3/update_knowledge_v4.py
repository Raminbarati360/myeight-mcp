#!/usr/bin/env python3
"""Wave-3 knowledge updater (es-mcp v4.0) — RUN ONLY AT DEPLOY TIME.

Idempotent: safe to run twice; each step skips if already applied.
Steps:
  1) mcp_self.json  : server_version 3.1 → 4.0, tools 41 → 44 (3 new tools appended)
  2) es_changelog.json : append v4.0 entry
  3) health.json    : one-shot rebuild via existing scripts/health_build.py
Backups: writes <file>.bak-wave3 next to each file before first modification.
"""
import datetime
import json
import os
import subprocess
import sys

MCP = os.environ.get("ES_MCP_HOME", "/opt/eight/mcp")
KN = os.path.join(MCP, "knowledge")

NEW_TOOLS = [
    {"name": "get_price_table", "desc": "جدول فشردهٔ قیمت همهٔ پلن‌ها با پاسخ قابل‌نقل یک‌خطی"},
    {"name": "get_upgrade_path", "desc": "اختلاف مشخصات و قیمت بین دو پلن برای تصمیم ارتقا"},
    {"name": "get_service_status", "desc": "کارت وضعیت سرویس‌ها با سلامت زنده و تعهدات رسمی"},
]

CHANGELOG_ENTRY = {
    "version": "4.0",
    "date": datetime.date.today().isoformat(),
    "tools": 44,
    "resources": 19,
    "prompts": 13,
    "changes": [
        "۳ ابزار جدید: get_price_table (جدول قیمت قابل‌نقل)، get_upgrade_path (اختلاف مشخصات و قیمت ارتقا)، get_service_status (کارت وضعیت سرویس‌ها)",
        "نخ پس‌زمینهٔ تازه‌سازی زندهٔ health.json هر ۶۰ ثانیه — صفحهٔ /health عمومی دادهٔ زنده دارد (uptime_seconds، live، pid)",
        "متغیر محیطی ES_MCP_PORT برای اجرای تستی روی پورت دلخواه (پیش‌فرض 8377 بدون تغییر)",
        "راهنمای فراخوانی ۳ ابزار جدید در get_tool_help اضافه شد",
    ],
}


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_atomic(path, obj, backup_tag=".bak-wave3"):
    bak = path + backup_tag
    if not os.path.exists(bak):
        with open(bak, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def main():
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    changed = []

    # --- 1) mcp_self.json ---
    p = os.path.join(KN, "mcp_self.json")
    selfc = load(p, {})
    if selfc.get("server_version") == "4.0":
        print("SKIP mcp_self.json (already v4.0)")
    elif selfc:
        have = {t.get("name") for t in selfc.get("tools", [])}
        added = [t for t in NEW_TOOLS if t["name"] not in have]
        selfc["tools"].extend(added)
        selfc["tools_count"] = len(selfc["tools"])
        selfc["server_version"] = "4.0"
        selfc["updated"] = now
        save_atomic(p, selfc)
        changed.append(f"mcp_self.json: +{len(added)} tools → tools_count={selfc['tools_count']}")
    else:
        print("ERROR: mcp_self.json missing/invalid — abort")
        sys.exit(1)

    # --- 2) es_changelog.json ---
    p = os.path.join(KN, "es_changelog.json")
    ch = load(p, {"versions": []})
    if any(v.get("version") == "4.0" for v in ch.get("versions", [])):
        print("SKIP es_changelog.json (v4.0 entry exists)")
    else:
        ch.setdefault("versions", []).append(CHANGELOG_ENTRY)
        save_atomic(p, ch)
        changed.append("es_changelog.json: +v4.0 entry")

    # --- 3) health.json one-shot rebuild (existing builder keeps schema) ---
    hb = os.path.join(MCP, "scripts", "health_build.py")
    if os.path.exists(hb):
        env = dict(os.environ, ES_MCP_HOME=MCP)
        r = subprocess.run([sys.executable, hb], env=env, capture_output=True, text=True)
        if r.returncode == 0:
            changed.append("health.json: rebuilt via scripts/health_build.py")
        else:
            print("WARN health_build.py failed:", (r.stderr or "")[-300:])
    else:
        print("WARN health_build.py not found — health.json left for server thread")

    print("== update_knowledge_v4 done ==")
    for c in changed:
        print(" -", c)


if __name__ == "__main__":
    main()
