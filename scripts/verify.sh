#!/usr/bin/env bash
# Reproducible end-to-end verification of FV1 overlap filters and the ring
# protection rules. Python runs in isolated mode: fixtures are untrusted input,
# so no planted module from the data path may be imported.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
CLI=(python3 -I "$ROOT/scripts/run_cli.py" --db "$WORK/preview.sqlite")
HELPER=(python3 -I "$ROOT/scripts/verify_helper.py")
PORT=23261

step() { printf '\n== %s\n' "$*"; }
reject() {
  local expected=$1
  shift
  if "$@" >"$WORK/out" 2>"$WORK/err"; then
    echo "expected $expected rejection, got success" >&2
    exit 1
  fi
  python3 -I -c '
import json, sys
fault = json.load(open(sys.argv[1]))
assert fault["error"] == sys.argv[2], fault
print("rejected as", fault["error"], "-", fault["detail"])
' "$WORK/err" "$expected"
}

step "1. demo still walks the legacy literal filter to a real pull receipt"
python3 -I "$ROOT/scripts/run_cli.py" demo >"$WORK/demo.json"
python3 -I -c '
import json
demo = json.load(open("'"$WORK"'/demo.json"))
assert demo["receipt"]["hex"] == "06067e"
assert demo["capture"]["trusted"] == 1
print("demo ok")
'

step "2. feed escape-fixture split right after the first 7d, then restart"
"${CLI[@]}" begin '{"capture":"film"}'
CUT=$("${HELPER[@]}" escape-cut)
mapfile -t PARTS < <("${HELPER[@]}" split escape-feed.json "$CUT")
"${CLI[@]}" feed "${PARTS[0]}"
# Reopen the same SQLite file: the half-escape state survives a new process.
"${CLI[@]}" feed "${PARTS[1]}"
"${CLI[@]}" seal '{"capture":"film"}'
"${CLI[@]}" feed-receipt '{"capture":"film","request":"head"}' >/dev/null
ESCAPE_TILE=$("${CLI[@]}" publish '{"capture":"film","start":0}')
"${HELPER[@]}" expect escape-tile "$ESCAPE_TILE"
RAW=$("${CLI[@]}" raw-range '{"capture":"film","start":0,"length":18}')
python3 -I -c '
import json, sys
raw = json.loads(sys.argv[1])
fixture = open("'"$ROOT"'/fixtures/escape-feed.json").read()
assert raw["hex"] == json.loads(fixture)["hex"], raw
print("raw range matches the original wire tape")
' "$RAW"

step "3. repeat-fixture publishes the three-byte overlap filter"
"${CLI[@]}" begin '{"capture":"rep"}'
"${CLI[@]}" feed "$("${HELPER[@]}" body repeat-feed.json capture rep)"
"${CLI[@]}" seal '{"capture":"rep"}'
REPEAT_TILE=$("${CLI[@]}" publish '{"capture":"rep","start":0}')
"${HELPER[@]}" expect repeat-tile "$REPEAT_TILE"
"${CLI[@]}" report '{"capture":"rep","start":0}' >/dev/null

step "4. four-cell tray from fixtures/preview.json (strategy A: shared editor)"
"${CLI[@]}" declare "@$ROOT/fixtures/preview.json"
MOUNT=$("${CLI[@]}" mount '{"tray":"preview","reader":"gpu","capture":"rep","start":0}')
"${HELPER[@]}" expect direct-mount "$MOUNT"
reject cell-busy "${CLI[@]}" edit '{"tray":"preview","request":"gain","value":9}'
MIDDLE=$("${CLI[@]}" pull '{"tray":"preview","reader":"gpu","request":"middle","offset":1,"length":1}')
"${HELPER[@]}" expect one-byte "$MIDDLE"
"${CLI[@]}" edit '{"tray":"preview","request":"gain","value":9}' >/dev/null
"${CLI[@]}" cells '{"tray":"preview"}'
OLDTICKET=$("${CLI[@]}" pull-receipt '{"tray":"preview","request":"middle"}')
"${HELPER[@]}" expect replayed-ticket "$OLDTICKET"
"${CLI[@]}" pull '{"tray":"preview","reader":"gpu","request":"front","offset":0,"length":1}' >/dev/null

step "5. strategy B: calibrate first, preview reads two gathered bursts"
"${CLI[@]}" declare '{"tray":"bypass","cells":"00060000","editor":1,"gather":true}'
"${CLI[@]}" edit '{"tray":"bypass","request":"gain","value":9}' >/dev/null
WRAP=$("${CLI[@]}" mount '{"tray":"bypass","reader":"gpu","capture":"rep","start":0}')
"${HELPER[@]}" expect wrapped-mount "$WRAP"
"${CLI[@]}" pull '{"tray":"bypass","reader":"gpu","request":"all","offset":0,"length":3}'

step "6. direct-only device still accepts a legal direct layout"
"${CLI[@]}" declare '{"tray":"direct","cells":"00060000","editor":1,"gather":false}'
"${CLI[@]}" mount '{"tray":"direct","reader":"gpu","capture":"rep","start":0}' >/dev/null
"${CLI[@]}" declare '{"tray":"nogather","cells":"00090000","editor":1,"gather":false}'
reject no-layout "${CLI[@]}" mount '{"tray":"nogather","reader":"gpu","capture":"rep","start":0}'

step "7. two readers share one filter; the cell frees once both release it"
"${CLI[@]}" declare '{"tray":"solo","cells":"00060000","editor":1,"gather":false}'
"${CLI[@]}" mount '{"tray":"solo","reader":"alpha","capture":"rep","start":0}' >/dev/null
"${CLI[@]}" mount '{"tray":"solo","reader":"beta","capture":"rep","start":0}' >/dev/null
"${CLI[@]}" pull '{"tray":"solo","reader":"alpha","request":"a-mid","offset":1,"length":1}' >/dev/null
reject cell-busy "${CLI[@]}" edit '{"tray":"solo","request":"gain","value":9}'
"${CLI[@]}" pull '{"tray":"solo","reader":"beta","request":"b-mid","offset":1,"length":1}' >/dev/null
"${CLI[@]}" edit '{"tray":"solo","request":"gain","value":9}'
"${CLI[@]}" occupancy '{"tray":"solo","offset":0,"length":4}' >/dev/null
"${CLI[@]}" pull '{"tray":"solo","reader":"alpha","request":"a-front","offset":0,"length":1}' >/dev/null
"${CLI[@]}" pull '{"tray":"solo","reader":"beta","request":"b-back","offset":2,"length":1}' >/dev/null

step "8. bad frame is never signed; the following good frame still supplies"
"${CLI[@]}" begin '{"capture":"bad"}'
"${CLI[@]}" feed "$("${HELPER[@]}" body bad-feed.json capture bad)"
reject bad-frame "${CLI[@]}" publish '{"capture":"bad","start":0}'
"${CLI[@]}" frame-summary '{"capture":"bad"}' >/dev/null

step "9. HTTP path: same JSON bodies through POST /actions/<action>"
python3 -I "$ROOT/scripts/run_cli.py" --db "$WORK/http.sqlite" serve --port "$PORT" &
SERVER=$!
trap 'kill "$SERVER" 2>/dev/null || true; rm -rf "$WORK"' EXIT
for _ in $(seq 1 50); do
  if curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1; then break; fi
  sleep 0.1
done
post() { curl -fs -X POST "http://127.0.0.1:$PORT/actions/$1" -d "$2"; }
post begin '{"capture":"web"}'
post feed "$("${HELPER[@]}" body repeat-feed.json capture web)"
post seal '{"capture":"web"}'
post publish '{"capture":"web","start":0}'
post declare '{"tray":"preview","cells":"00060000","editor":1,"gather":true}'
post mount '{"tray":"preview","reader":"web","capture":"web","start":0}'
# Deliver the two edge bytes; the editor cell (logical middle) stays pending.
post pull '{"tray":"preview","reader":"web","request":"front","offset":0,"length":1}' >/dev/null
post pull '{"tray":"preview","reader":"web","request":"back","offset":2,"length":1}' >/dev/null
HTTP_CODE=$(curl -s -o "$WORK/http-err" -w '%{http_code}' -X POST \
  "http://127.0.0.1:$PORT/actions/edit" \
  -d '{"tray":"preview","request":"x","value":9}')
test "$HTTP_CODE" = "409"
python3 -I -c '
import json
fault = json.load(open("'"$WORK"'/http-err"))
assert fault["error"] == "cell-busy", fault
print("HTTP business rejection ok:", fault)
'
HTTP_TICKET=$(post pull '{"tray":"preview","reader":"web","request":"mid","offset":1,"length":1}')
"${HELPER[@]}" expect http-ticket "$HTTP_TICKET"
curl -fs "http://127.0.0.1:$PORT/routes" >/dev/null
kill "$SERVER"
wait "$SERVER" 2>/dev/null || true

printf '\nAll verification steps passed.\n'
