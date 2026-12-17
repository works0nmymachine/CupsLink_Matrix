#!/bin/bash
set -eu
tmp=$(mktemp -d)
export STATE_DIRECTORY=$tmp DEMO=1
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -keyout "$tmp/key" -out "$tmp/cert" -subj '/CN=localhost' -addext 'subjectAltName=IP:127.0.0.1' 2>/dev/null
python3 -c 'import app;app.password("test-environment-only")'
python3 -m uvicorn app:app --no-proxy-headers --host 127.0.0.1 --port 18631 --ssl-keyfile "$tmp/key" --ssl-certfile "$tmp/cert" &
server=$!
trap 'kill "$server" || true; rm -rf "$tmp"' EXIT
base=https://127.0.0.1:18631
request(){ curl --noproxy '*' -fsS --cacert "$tmp/cert" -H "Origin: $base" -H 'X-CUPSLink: 1' -b "$tmp/cookies" -c "$tmp/cookies" "$@"; }
sleep 2
request -H 'Content-Type: application/json' -d '{"password":"test-environment-only"}' "$base/login"
request -H 'Content-Type: application/octet-stream' -H 'X-Name: Test.txt' --data-binary 'Test' "$base/upload"
request "$base/preview/1/1" > "$tmp/preview.png"
test -s "$tmp/preview.png"
request -H 'Content-Type: application/json' -d '{"a":"send","id":1,"opts":{}}' "$base/action"
request "$base/state" | grep -q '"state":"Wacht"'
echo 'HTTPS OK'
