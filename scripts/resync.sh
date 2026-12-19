#!/bin/bash
# es-mcp weekly resync: refresh knowledge corpus (SOURCE-DOCS protected config),
# rebuild FTS index, run brand-safety audit, refresh health file, check service.
set -euo pipefail

export ES_MCP_SOURCE_CONFIG="${ES_MCP_SOURCE_CONFIG:-/etc/es-mcp/source.json}"
export ES_MCP_HOME="${ES_MCP_HOME:-/opt/eight/mcp}"

MCP="$ES_MCP_HOME"
PY="$MCP/venv/bin/python"
HEALTH="$MCP/health.json"

echo "[$(date '+%F %T')] es-mcp resync start"

"$PY" "$MCP/scripts/resync_build.py"
"$PY" "$MCP/server/build_index.py"

# brand-safety audit: patterns live in the protected file outside the audited path
PATTERNS_FILE="${ES_MCP_AUDIT_PATTERNS:-/etc/es-mcp/audit-patterns.txt}"
AUDIT_OK=1
if grep -rniIE --include='*.jsonl' --include='*.json' --include='*.py' --include='*.md' \
    -f "$PATTERNS_FILE" "$MCP" >/tmp/es-mcp-audit.txt 2>/dev/null; then
  if [ -s /tmp/es-mcp-audit.txt ]; then
    echo "[$(date '+%F %T')] AUDIT FAILED:"; cat /tmp/es-mcp-audit.txt
    AUDIT_OK=0
  fi
fi
if [ "$AUDIT_OK" -ne 1 ]; then
  echo "[$(date '+%F %T')] resync aborted (audit failed); keeping previous index"
  exit 1
fi

# rich health snapshot (server version + corpus counters) via health_build.py
"$PY" "$MCP/scripts/health_build.py"
CORPUS_VERSION="$("$PY" -c "import json;print(json.load(open('$MCP/knowledge/meta.json'))['corpus_version'])")"

if sudo systemctl restart es-mcp && sleep 2 && systemctl is-active --quiet es-mcp; then
  echo "[$(date '+%F %T')] service es-mcp restarted with new corpus; corpus_version=$CORPUS_VERSION"
else
  echo "[$(date '+%F %T')] WARNING: service es-mcp not active after restart"
fi
echo "[$(date '+%F %T')] es-mcp resync done"
