# Windows and Android clients

Get the installer or Android testing APK from [Downloads](../README.md#downloads). Both clients use the same student account when they point to the same Mimo server.

## Windows

Run the x64 installer and launch **Mimo** from the Start menu. If using the portable `Mimo-Windows` artifact, extract the whole ZIP into one folder and open `Mimo.exe` next to its bundled libraries. The app opens the dashboard and runs a tray tracker. During a scheduled study block, the tracker can close a distracting process after its configured time limit.

The client defaults to the hosted Mimo service. To use your own deployment, set the server origin before launching the executable.

```powershell
$env:MIMO_CLOUD_URL = "https://mimo.example.com"
.\Mimo.exe
```

Use `$env:MIMO_CLOUD_URL = "local"` to launch the bundled service on the same computer. The local mode can run with camera and voice disabled. The tray provides a **Quit** action for a full shutdown.

### Build from source on Windows

From the repository root, use Python 3.11 and a virtual environment.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements_desktop.txt
.\.venv\Scripts\python.exe desktop/build.py
.\.venv\Scripts\python.exe scripts/check_desktop_bundle.py dist/Mimo/Mimo.exe
```

Distribute the complete `dist/Mimo/` directory. To run the desktop app from the checkout, use `python run_desktop.py` in the same environment. The [Windows workflow](../.github/workflows/desktop.yml) builds the bundle on a Windows runner and checks its local server and pages.

## Android

The native app supports Android 8.0 and later. Open the Android test APK from Downloads on the phone. If using an Actions artifact, extract the ZIP first. To use your own backend, choose **Change server** on the sign-in screen and enter an HTTPS origin.

Usage Access enables app-usage tracking. Notification permission enables study reminders on Android versions that request it. Students can continue into the app without granting either permission. A parent account opens the parent view and uses a student invite code to link the accounts.

### Build from source

Use JDK 17 and Android SDK Platform 34. Open the [android/](../android/) directory in Android Studio or use its checked-in Gradle wrapper.

```bash
cd android
./gradlew assembleDebug testDebugUnitTest lintDebug
```

On Windows, use `gradlew.bat`. The debug APK is at `android/app/build/outputs/apk/debug/app-debug.apk`.

### Signed Android release

The [Android workflow](../.github/workflows/android.yml) can build a signed APK when the repository has the existing release keystore and credentials configured in Actions secrets. It reads `ANDROID_KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS` and `KEY_PASSWORD`. Run the workflow manually on `main` with **Build a signed release APK** selected. The workflow verifies the signature and uploads `Mimo-Android-release`. Updates to an installed release must use its original signing identity.

For an existing published version, run **Publish Android downloads from a release** on `main`. Enter the stable tag and the successful Android App Build run ID for that exact commit. Choose **testing** to publish the original debug APK and an offline signing kit, or **production** to attach an owner-signed APK to the stable release using the same secrets. This workflow builds the tagged source even after development has moved on. [Offline signing instructions](android-signing.md)


## Focus on Windows and Android

The desktop installer includes shortcuts for Mimo, a separate local account, and the optional browser extension. Android includes the Focus interface in the APK and connects it to the selected HTTPS server. Both clients require the updated backend for shared sessions, rooms and planning. [Focus setup and supported controls](focus.md)

The **Publish verified Mimo downloads** workflow accepts successful Windows, Android and backend run IDs for the same commit on `main`. It publishes the installer, browser extension and checksums. Select the signed Android option only with a successful signed Android run. The normal development APK is available in Actions as `Mimo-Android-debug`.
