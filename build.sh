#!/bin/bash
set -e
B=$(ls -d $ANDROID_HOME/build-tools/* | sort -V | tail -1); J=$(ls -d $ANDROID_HOME/platforms/android-3[56]/android.jar | tail -1); mkdir -p out
$B/aapt2 link -o out/u.apk -I $J --manifest AndroidManifest.xml -A assets
javac --release 11 -cp $J -d out src/Main.java
$B/d8 --lib $J --min-api 24 --output out $(find out/probe -name '*.class')
(cd out; zip -qj u.apk classes.dex); $B/zipalign -f 4 out/u.apk out/a.apk
keytool -genkeypair -keystore out/k.jks -storepass probe1 -alias p -dname CN=probe -keyalg RSA -validity 30
$B/apksigner sign --ks out/k.jks --ks-pass pass:probe1 --out probe.apk out/a.apk
