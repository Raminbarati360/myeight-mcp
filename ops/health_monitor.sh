#!/usr/bin/env bash
# health_monitor.sh — پایش دوره‌ای سلامت es-mcp + هشدار تلگرام.
# نصب از طریق پلن دیپلوی موج ۳؛ اجرا هر ۵ دقیقه از crontab کاربر ubuntu.
# حالت تست: HEALTH_MONITOR_DRY_RUN=1 ./health_monitor.sh  (بررسی‌ها اجرا می‌شود، هشدار فقط چاپ می‌شود)
set -u
STATE_DIR="/opt/eight/mcp/ops"
FAILS_FILE="$STATE_DIR/.health-fails"
ALERT_FILE="$STATE_DIR/.health-alert-open"
THRESHOLD=2   # تعداد دورهای ناموفق پیاپی تا هشدار (با cron ۵ دقیقه‌ای ≈ ۱۰ دقیقه قطعی)
HOST_LABEL="78.41.62.243 / es-mcp"
OPS_DIR="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$STATE_DIR"
exec 9>"$STATE_DIR/.monitor-lock"
flock -n 9 || exit 0   # اجرای هم‌زمان بعدی صرف‌نظر می‌شود

# shellcheck source=/dev/null
source "$OPS_DIR/tg_alert.sh"

INIT_BODY='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"health-monitor","version":"1.0"}}}'
MCP_URL="https://mcp.eightserver.com/mcp"

c_health_json() {
  curl -fsS -m 10 https://mcp.eightserver.com/health 2>/dev/null | \
    python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("status")=="ok" else 1)'
}

c_mcp_initialize() {
  local hdr="/tmp/es-mcp-mon-hdr.$$" code sid
  code=$(curl -s -m 15 -o /dev/null -w '%{http_code}' -D "$hdr" -X POST "$MCP_URL" \
    -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
    -d "$INIT_BODY" 2>/dev/null)
  if [ "$code" != "200" ]; then rm -f "$hdr"; return 1; fi
  # بهداشت سشن: initialized + بستن سشن تا انباشت session رخ ندهد
  sid=$(grep -i '^mcp-session-id:' "$hdr" 2>/dev/null | tr -d '\r' | awk '{print $2}')
  rm -f "$hdr"
  if [ -n "${sid:-}" ]; then
    curl -s -m 10 -o /dev/null -X POST "$MCP_URL" \
      -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
      -H "mcp-session-id: $sid" -d '{"jsonrpc":"2.0","method":"notifications/initialized"}' >/dev/null 2>&1
    curl -s -m 10 -o /dev/null -X DELETE "$MCP_URL" -H "mcp-session-id: $sid" >/dev/null 2>&1
  fi
  return 0
}

c_site() { [ "$(curl -s -m 15 -o /dev/null -w '%{http_code}' https://eightserver.com/ 2>/dev/null)" = "200" ]; }
c_sitemap() { [ "$(curl -s -m 15 -o /dev/null -w '%{http_code}' https://eightserver.com/sitemap.xml 2>/dev/null)" = "200" ]; }

fails=""
run_check() {
  if "$2"; then echo "OK   $1"; else echo "FAIL $1"; fails="$fails | $1"; fi
}

run_check "mcp/health json"   c_health_json
run_check "mcp initialize"    c_mcp_initialize
run_check "site 200"          c_site
run_check "sitemap 200"       c_sitemap

ts=$(date -Is)
if [ -n "$fails" ]; then
  n=$(( $(cat "$FAILS_FILE" 2>/dev/null || echo 0) + 1 ))
  echo "$n" > "$FAILS_FILE"
  echo "$ts FAIL:$fails (streak=$n)"
  if [ "$n" -ge "$THRESHOLD" ] && [ ! -f "$ALERT_FILE" ]; then
    if HEALTH_MONITOR_DRY_RUN="${HEALTH_MONITOR_DRY_RUN:-0}" send_tg "[هشدار] سلامت es-mcp: $n دور پیاپی ناموفق:$fails — $ts — $HOST_LABEL"; then
      touch "$ALERT_FILE"; echo "$ts alert sent (one per incident)"
    fi
  fi
else
  echo "$ts OK (all checks green)"
  if [ -f "$ALERT_FILE" ]; then
    if send_tg "[بازیابی] سلامت es-mcp: همهٔ بررسی‌ها سبز شد — $ts — $HOST_LABEL"; then
      rm -f "$ALERT_FILE" "$FAILS_FILE"; echo "$ts recovery sent"
    fi
  fi
  echo 0 > "$FAILS_FILE"
fi
