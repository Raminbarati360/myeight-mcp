#!/usr/bin/env bash
# backup_mcp.sh — بکاپ روزانهٔ کامل es-mcp: کد سرور، کورپوس دانش، رجیستری، گزارش‌ها و پیش‌نویس‌ها.
# venv و __pycache__ حذف می‌شود (کورپوس واقعی حدود ۲-۳ مگابایت است)؛ نگهداری ۱۴ نسخهٔ آخر.
# اجرا از crontab (پیشنهاد: 03:50 روزانه) — نصب طبق پلن دیپلوی موج ۳.
# تست دستی: TG_ALERT_DRY_RUN=1 ./backup_mcp.sh
set -u
SRC="/opt/eight"
DST="/opt/eight/backups/mcp"
KEEP=14
OPS_DIR="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$DST"
ts=$(date +%Y%m%d-%H%M)
out="$DST/mcp-$ts.tar.gz"

if tar -czf "$out" \
     --exclude='mcp/venv' \
     --exclude='__pycache__' \
     --exclude='mcp/ops/.monitor-lock' \
     --exclude='mcp/ops/.tg-chatid' \
     -C "$SRC" mcp 2>/dev/null; then
  sha256sum "$out" > "$out.sha256"
  # چرخش: نگه‌داشتن KEEP نسخهٔ آخر
  ls -1t "$DST"/mcp-*.tar.gz 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r f; do
    rm -f "$f" "$f.sha256"
  done
  echo "$(date -Is) OK $out size=$(du -h "$out" | cut -f1) kept=$KEEP"
else
  echo "$(date -Is) FAIL tar for $out"
  # shellcheck source=/dev/null
  source "$OPS_DIR/tg_alert.sh"
  TG_ALERT_DRY_RUN="${TG_ALERT_DRY_RUN:-0}" send_tg \
    "[هشدار] بکاپ روزانهٔ es-mcp ناموفق بود — $(date -Is) — 78.41.62.243" || true
  exit 1
fi
