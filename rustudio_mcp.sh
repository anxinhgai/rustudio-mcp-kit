#!/usr/bin/env bash
# language: bash, file: rustudio_mcp.sh, target: any POSIX shell with curl + python3
# Rustudio MCP helper — fixed endpoint, token from env: RUSTUDIO_TOKEN
# usage: RUSTUDIO_TOKEN=<token> ./rustudio_mcp.sh <tool_name> '<json_arguments>'
# Builds JSON bodies with python3 (no manual brace juggling), inits a session, calls the tool, parses result.
set -euo pipefail

# ── fixed endpoint — do not change ─────────────────────────────
URL='https://web.rustudio.org/__mcp/996d9b901936bee7'
TOKEN="${RUSTUDIO_TOKEN:?set RUSTUDIO_TOKEN env var with the token the user gave you}"

TOOL="${1:?tool name required}"
if [ "$#" -ge 2 ]; then ARGS="$2"; else ARGS='{}'; fi

# validate + build bodies in python (single source of truth)
mapfile -t BODIES < <(python3 - "$TOOL" "$ARGS" <<'PY'
import json, sys
tool, args_raw = sys.argv[1], sys.argv[2]
args = json.loads(args_raw)  # fail loud on bad args
init = {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"mcp-kit","version":"1.0"}}}
notif = {"jsonrpc":"2.0","method":"notifications/initialized"}
call = {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":tool,"arguments":args}}
for obj in (init, notif, call):
    print(json.dumps(obj, separators=(",", ":")))
PY
)
INIT_BODY="${BODIES[0]}"
NOTIF_BODY="${BODIES[1]}"
CALL_BODY="${BODIES[2]}"

# 1) init → capture mcp-session-id header
HDR=$(mktemp)
INIT_OUT=$(mktemp)
trap 'rm -f "$HDR" "$INIT_OUT"' EXIT
curl -sS -D "$HDR" -o "$INIT_OUT" -X POST "$URL" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -H "Authorization: Bearer $TOKEN" -d "$INIT_BODY" --max-time 30
SID=$(grep -i '^mcp-session-id:' "$HDR" | tr -d '\r' | awk -F': ' '{print $2}' || true)
if [ -z "$SID" ]; then
  echo "ERROR: no session id — bad/expired token? server said: $(head -c 300 "$INIT_OUT")" >&2
  exit 1
fi

curl -sS -X POST "$URL" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -H "Authorization: Bearer $TOKEN" -H "Mcp-Session-Id: $SID" \
  -d "$NOTIF_BODY" --max-time 15 >/dev/null

# 2) tools/call → retry on empty body (server occasionally returns nothing)
RESPONSE=""
for attempt in 1 2 3; do
  RESPONSE=$(curl -sS -X POST "$URL" \
    -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
    -H "Authorization: Bearer $TOKEN" -H "Mcp-Session-Id: $SID" \
    -d "$CALL_BODY" --max-time 120 || true)
  if [ -n "$RESPONSE" ]; then
    break
  fi
  sleep 1
done

# 3) parse: plain JSON or SSE (data: lines, ignore ": keepalive")
printf '%s' "$RESPONSE" | python3 -c '
import sys, json
raw = sys.stdin.read()
payload = None
for line in raw.splitlines():
    if line.startswith("data:"):
        payload = line[5:].strip()
        break
if payload:
    raw = payload
d = json.loads(raw)
if "error" in d:
    print("ERROR:", json.dumps(d["error"], ensure_ascii=False)); sys.exit(1)
res = d.get("result", {})
if res.get("isError"):
    print("TOOL-ERROR:", file=sys.stderr)
for c in res.get("content", []):
    t = c.get("text", "")
    try:
        print(json.dumps(json.loads(t), ensure_ascii=False, indent=2))
    except Exception:
        print(t)
'
