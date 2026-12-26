#!/usr/bin/env bash
# Builds DroidDeskHelper.apk (needs JDK, aapt, dx, zipalign, apksigner, Android platform jar)
set -e
cd "$(dirname "$0")"
JAR=${ANDROID_JAR:-/usr/lib/android-sdk/platforms/android-23/android.jar}
T=$(mktemp -d)
javac --release 8 -cp "$JAR" -d "$T/classes" Main.java
dalvik-exchange --dex --output="$T/classes.dex" "$T/classes"
aapt package -f -M AndroidManifest.xml -I "$JAR" -F "$T/u.apk"
(cd "$T" && zip -q u.apk classes.dex)
zipalign -f 4 "$T/u.apk" "$T/a.apk"
[ -f ~/.droiddesk.keystore ] || keytool -genkeypair -keystore ~/.droiddesk.keystore -alias dd \
  -keyalg RSA -validity 10000 -storepass android -keypass android -dname CN=DroidDesk
apksigner sign --ks ~/.droiddesk.keystore --ks-pass pass:android --out ../DroidDeskHelper.apk "$T/a.apk"
rm -rf "$T"
