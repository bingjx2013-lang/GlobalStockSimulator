# Android client v0.6.0

This is a native Android WebView shell for the responsive first-party web client. It lets a tester enter the API/web server address (for a phone on the same LAN, use the server's LAN IP and port; Android emulator commonly uses `10.0.2.2`). The actual business UI and authentication are served by the same-origin web app, avoiding divergent API implementations.

## Build
- Android Studio Iguana or newer
- JDK 17
- Android SDK 34
- Gradle plugin 8.2.2 (resolved by Android Studio/Gradle)

Open this `android/` folder in Android Studio, sync Gradle, then Build > Build APK(s). The output APK is produced by the local Android build environment; this repository does not include a prebuilt APK. For production, use HTTPS and remove cleartext traffic allowance from the manifest.

## v0.6.0 CI debug build
The project is built in CI with JDK 17, Android SDK 34 and Gradle 8.2.1. Run `gradle --no-daemon -p android assembleDebug` from the repository root (or open the `android/` folder in Android Studio). The debug APK is produced at `android/app/build/outputs/apk/debug/app-debug.apk`. It is an unsigned/debug test package, not a signed production release.
