#!/usr/bin/env bash
# tg_alert.sh — ارسال پیام تلگرام به چت کارفرما از طریق گیت‌وی tg-bridge (همان مسیر bridge.js).
# Usage:   ./tg_alert.sh "متن پیام"
# OR:      source tg_alert.sh && send_tg "متن"
# Dry-run: TG_ALERT_DRY_RUN=1 ./tg_alert.sh "..."  (فقط چاپ، بدون ارسال)
# توکن‌ها از unit فایل tg-bridge خوانده می‌شود؛ chat_id از AppSetting دیتابیس یا کش محلی.
set -u
UNIT="/etc/systemd/system/tg-bridge.service"
STATE_DIR="/opt/eight/mcp/ops"
CHAT_CACHE="$STATE_DIR/.tg-chatid"

tg_chat_id() {
  local cid="${ES_MCP_TG_CHAT_ID:-}"
  if [ -z "$cid" ] && [ -f "$CHAT_CACHE" ]; then cid=$(tr -d '[:space:]' < "$CHAT_CACHE"); fi
  if [ -z "$cid" ]; then
    cid=$(docker exec site-eightserver-postgres-1 psql -U eight_eightserver -d eight_eightserver -t -A -c "SELECT value FROM \"AppSetting\" WHERE key='telegram_chat_id'" 2>/dev/null | head -1 | tr -d '[:space:]')
    if [ -n "$cid" ]; then mkdir -p "$STATE_DIR"; printf '%s' "$cid" > "$CHAT_CACHE"; chmod 600 "$CHAT_CACHE"; fi
  fi
  printf '%s' "$cid"
}

send_tg() {
  local text="$1"
  if [ "${TG_ALERT_DRY_RUN:-0}" = "1" ]; then echo "[DRY-RUN alert] $text"; return 0; fi
  local token proxy secret
  token=$(grep -oP 'TG_BOT_TOKEN=\K\S+' "$UNIT" 2>/dev/null | head -1)
  proxy=$(grep -oP 'TG_PROXY_BASE=\K\S+' "$UNIT" 2>/dev/null | head -1)
  secret=$(grep -oP 'TG_PROXY_SECRET=\K\S+' "$UNIT" 2>/dev/null | head -1)
  if [ -z "$token" ] || [ -z "$proxy" ] || [ -z "$secret" ]; then
    echo "tg_alert: TG env missing in $UNIT" >&2; return 1
  fi
  local cid; cid=$(tg_chat_id)
  if [ -z "$cid" ]; then echo "tg_alert: chat_id unknown" >&2; return 1; fi
  local payload
  payload=$(python3 -c 'import json,sys; print(json.dumps({"chat_id": int(sys.argv[1]) if sys.argv[1].isdigit() else sys.argv[1], "text": sys.argv[2]}))' "$cid" "$text")
  curl -fsS -m 75 -X POST "$proxy/bot$token/sendMessage" \
    -H 'content-type: application/json' -H "x-gw-secret: $secret" \
    -d "$payload" >/dev/null
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  [ $# -ge 1 ] || { echo "usage: tg_alert.sh <text>"; exit 2; }
  send_tg "$*"
fi
