#!/bin/bash
# Each scenario in a fresh process and with fresh data: the proxy password is remembered per process.
adb install -r probe.apk
adb shell dumpsys webviewupdate | grep -i "current webview"
for mode in right wrong cancel dead worker other; do
  adb logcat -c; adb shell pm clear probe.twa >/dev/null
  adb shell am start -n probe.twa/.Main --es mode $mode
  for i in $(seq 1 20); do sleep 2; adb logcat -d -s twaprobe | grep -q DONE && break; done
  echo "== $mode"; adb logcat -d -v raw -s twaprobe
  adb logcat -d | grep -A6 "FATAL EXCEPTION" | head -20
done
exit 0
