#!/usr/bin/env bash
set -Eeuo pipefail

PACKAGE="io.github.loidinfinity.zhigeng"
APK="${1:-android/app/build/outputs/apk/debug/app-debug.apk}"
LOG="${TMPDIR:-/tmp}/zhigeng-android-smoke.log"
HOST_PORT=18765
DEVTOOLS_PORT=9223
BASE_URL="http://127.0.0.1:${HOST_PORT}"

exec 3>&1
exec > >(tee "$LOG") 2>&1

show_diagnostics() {
    echo "=== Android startup error file ==="
    adb shell run-as "$PACKAGE" cat files/android-startup-error.txt 2>&1 || true
    echo "=== Recent logcat ==="
    adb logcat -d -t 400 2>&1 | tail -n 200 || true
    echo "=== Zhigeng service ==="
    adb shell dumpsys activity services "$PACKAGE" 2>&1 | head -n 80 || true
}

emit_failure_annotation() {
    local code=$?
    if [ "$code" -ne 0 ]; then
        trap - EXIT
        python3 - "$LOG" >&3 <<'PY' || true
import pathlib
import sys

text = pathlib.Path(sys.argv[1]).read_text(errors="replace")
tail = "\n".join(text.splitlines()[-80:])
escaped = tail.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
print("::error title=Android emulator smoke test failed::" + escaped)
PY
        show_diagnostics >&3 || true
    fi
    exit "$code"
}
trap emit_failure_annotation EXIT

echo "=== Installing $APK ==="
adb wait-for-device
adb install -r "$APK"

echo "=== Granting notification permission and launching ==="
adb shell pm grant "$PACKAGE" android.permission.POST_NOTIFICATIONS || true
adb shell am force-stop "$PACKAGE" || true
adb shell run-as "$PACKAGE" rm -f files/android-startup-error.txt || true
adb shell am start -W -n "$PACKAGE/.MainActivity"

adb forward tcp:"$HOST_PORT" tcp:8765
server_ready=0
for attempt in $(seq 1 90); do
    if curl -fsS --max-time 2 "$BASE_URL/api/health" -o /tmp/zhigeng-health.json; then
        server_ready=1
        break
    fi
    if ! adb shell pidof "$PACKAGE" >/dev/null 2>&1; then
        echo "App process is not running while waiting for the Python server."
        show_diagnostics
        exit 1
    fi
    sleep 2
done
if [ "$server_ready" -ne 1 ]; then
    echo "Python server did not become ready."
    show_diagnostics
    exit 1
fi
echo "Health response: $(cat /tmp/zhigeng-health.json)"

echo "=== Checking the foreground service ==="
adb shell dumpsys activity services "$PACKAGE" | head -n 80 || true

echo "=== Checking token and built-in templates ==="
TOKEN="$(adb shell run-as "$PACKAGE" cat files/data/access-token.txt | tr -d '\r\n')"
if [ -z "$TOKEN" ]; then
    echo "Access token file is missing or empty."
    show_diagnostics
    exit 1
fi
curl -fsS --max-time 5 -H "Authorization: Bearer $TOKEN" "$BASE_URL/api/state" -o /tmp/zhigeng-state.json
unset TOKEN
python3 - <<'PY'
import json

state = json.loads(open("/tmp/zhigeng-state.json", encoding="utf-8").read())
templates = {item.get("id") for item in state.get("templates", [])}
required = {"codex-reset", "github-status", "openai-status", "stock-close"}
missing = required - templates
if missing:
    raise SystemExit(f"Missing built-in templates: {sorted(missing)}")
print("Built-in templates loaded:", ", ".join(sorted(required)))
PY

echo "=== Checking the authenticated WebView page ==="
SOCKET=""
for attempt in $(seq 1 30); do
    PID="$(adb shell pidof "$PACKAGE" | tr -d '\r' | awk '{print $1}')"
    SOCKET="webview_devtools_remote_${PID}"
    if adb shell cat /proc/net/unix | grep -q "$SOCKET"; then
        break
    fi
    SOCKET="$(adb shell cat /proc/net/unix | grep -o 'webview_devtools_remote_[0-9]*' | head -n1 | tr -d '\r' || true)"
    if [ -n "$SOCKET" ]; then
        break
    fi
    SOCKET=""
    sleep 1
done
if [ -z "$SOCKET" ]; then
    echo "WebView debugging socket was not found."
    show_diagnostics
    exit 1
fi
adb forward tcp:"$DEVTOOLS_PORT" "localabstract:$SOCKET"
PAGE_TITLE=""
for attempt in $(seq 1 30); do
    if curl -fsS --max-time 2 "http://127.0.0.1:${DEVTOOLS_PORT}/json/list" -o /tmp/zhigeng-webview.json; then
        PAGE_TITLE="$(python3 - <<'PY'
import json

pages = json.loads(open("/tmp/zhigeng-webview.json", encoding="utf-8").read())
for page in pages:
    if "127.0.0.1:8765" in page.get("url", ""):
        print(page.get("title", ""))
        break
PY
)"
        if [[ "$PAGE_TITLE" == *"收件箱"* ]]; then
            break
        fi
    fi
    sleep 1
done
echo "WebView title: $PAGE_TITLE"
if [[ "$PAGE_TITLE" != *"收件箱"* ]]; then
    echo "WebView did not reach the authenticated inbox page."
    cat /tmp/zhigeng-webview.json 2>/dev/null || true
    show_diagnostics
    exit 1
fi

adb exec-out screencap -p > android-smoke.png
echo "Captured android-smoke.png"
echo "=== Android emulator smoke test passed ==="
