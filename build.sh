#!/bin/bash
set -e
B=$(ls -d $ANDROID_HOME/build-tools/* | sort -V | tail -1); J=$(ls -d $ANDROID_HOME/platforms/android-3[56]/android.jar | tail -1); mkdir -p out/lib
curl -fsSL -o out/webkit.aar https://dl.google.com/android/maven2/androidx/webkit/webkit/1.14.0/webkit-1.14.0.aar
curl -fsSL -o out/lib/annotation.jar https://dl.google.com/android/maven2/androidx/annotation/annotation-jvm/1.8.1/annotation-jvm-1.8.1.jar
unzip -qo out/webkit.aar classes.jar -d out/lib
$B/aapt2 link -o out/u.apk -I $J --manifest AndroidManifest.xml
javac --release 11 -cp $J:out/lib/classes.jar:out/lib/annotation.jar -d out src/Main.java
$B/d8 --lib $J --min-api 24 --output out $(find out/probe -name '*.class') out/lib/classes.jar out/lib/annotation.jar
(cd out; zip -qj u.apk classes*.dex); $B/zipalign -f 4 out/u.apk out/a.apk
keytool -genkeypair -keystore out/k.jks -storepass probe1 -alias p -dname CN=probe -keyalg RSA -validity 30
$B/apksigner sign --ks out/k.jks --ks-pass pass:probe1 --out probe.apk out/a.apk
