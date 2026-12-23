#!/bin/bash
# Install the probe, open it with the copy of the script and without; print what it logged.
adb install -r probe.apk
adb shell dumpsys webviewupdate | grep -i "current webview"
for mode in "copy true" "real true" "copy false"; do
  adb logcat -c; adb shell am force-stop probe.twa
  adb shell am start -n probe.twa/.Main --ez $mode
  for i in $(seq 1 40); do sleep 3; adb logcat -d -s twaprobe | grep -q DONE && break; done
  echo "== $mode"; adb logcat -d -s twaprobe
  adb logcat -d | grep -A6 "FATAL EXCEPTION" | head -20
done
exit 0
