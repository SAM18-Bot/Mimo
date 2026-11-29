<p align="center"><img src="android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png" width="76" alt="Mimo app icon"></p>

# Mimo

Mimo helps students fit study sessions around classes, keep track of deadlines and see where their screen time goes. The Windows app and Android companion share an account with the web dashboard. Students can invite a parent to view a weekly summary.

[![Backend CI](https://github.com/SAM18-Bot/Mimo/actions/workflows/backend.yml/badge.svg?branch=main)](https://github.com/SAM18-Bot/Mimo/actions/workflows/backend.yml)
[![Windows build](https://github.com/SAM18-Bot/Mimo/actions/workflows/desktop.yml/badge.svg?branch=main)](https://github.com/SAM18-Bot/Mimo/actions/workflows/desktop.yml)
[![Android build](https://github.com/SAM18-Bot/Mimo/actions/workflows/android.yml/badge.svg?branch=main)](https://github.com/SAM18-Bot/Mimo/actions/workflows/android.yml)

## Downloads

The Windows installer and Android test APK are public GitHub downloads. Open the link for your device.

| Get | GitHub download | What to open |
| --- | --- | --- |
| Windows 64-bit | [Download the Windows installer](https://github.com/SAM18-Bot/Mimo/releases/download/v1.1.0/Mimo-1.1.0-Windows-x64.exe) | Run the installer, then open Mimo from the Start menu. |
| Android 8.0+ | [Download the Android test APK](https://github.com/SAM18-Bot/Mimo/releases/download/android-test-v1.1.0/Mimo-1.1.0-Android-debug.apk) | Open the APK on a test phone. It uses the verified development build’s debug signature. |
| Promotional videos | [Download the promo kit](https://github.com/SAM18-Bot/Mimo/actions/runs/45913240450/artifacts/15160998421) | Extract the vertical and widescreen MP4s and the English captions. GitHub applies its artifact retention period. |

Shared Focus features require both devices to use the same HTTPS server running Mimo 1.1.0 or later. The Windows Start menu also offers **Mimo (local account)** for a single-computer account. [Client setup](docs/clients.md)

## What Mimo does

| During the study week | In Mimo |
| --- | --- |
| Plan around existing commitments | Enter school hours, fixed activities and a study goal to generate a weekly schedule. Import a recurring timetable, preview study slots before assignment deadlines and keep to-dos with reminders. |
| Start a focused session | Start a shared countdown, stopwatch or Pomodoro, choose ambient sound and study in a room with friends. Set app, website and short-video limits. |
| Review a day | Compare productive and distracting app use, focus scores and weekly patterns. An optional ESP32-CAM can add desk-presence events. |
| Get help and share progress | Ask the coach what is due, complete a check-in or review the daily report. Connect Gemini for model-generated advice. A linked parent can see study time and focus trends in their own portal. |

Open **Focus** on either client for setup, study rooms, planning and sharing controls. [Focus guide and platform support](docs/focus.md)

![Mimo student dashboard showing a focus score, weekly activity, assignments and a focus timer with fictional student data](docs/images/student-dashboard.webp)

## Run the dashboard locally

Use Python 3.11 from the repository root. These commands start a local SQLite-backed server on macOS or Linux. Windows PowerShell commands are in the [contributor guide](CONTRIBUTING.md#local-development).

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements_server.txt
NO_HARDWARE=1 NO_VOICE=1 python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Open the [student dashboard](http://127.0.0.1:8000/), [parent portal](http://127.0.0.1:8000/parents) or [API reference](http://127.0.0.1:8000/docs). On first startup, Mimo applies its database migrations. Email registration works with the local configuration.

## Repository guide

| Directory | What lives there |
| --- | --- |
| [server/](server/) | FastAPI application, configuration, [API and WebSocket routes](server/api/), [database models and migrations](server/db/), [study and tracking logic](server/modules/) and [scheduled jobs](server/schedulers/). |
| [web/](web/) | Student dashboard, planner, settings and parent portal. The server serves these pages and their bundled assets. |
| [desktop/](desktop/) | Windows launcher, tray and tracking code, app assets, PyInstaller packaging and desktop tests. |
| [browser/](browser/) | Optional Chrome and Edge extension for website, short-feed and YouTube study controls. |
| [android/](android/) | Kotlin and Jetpack Compose app, Gradle wrapper, unit tests and instrumented device tests. |
| [firmware/](firmware/) | Optional ESP32-CAM [Arduino sketch](firmware/cam_stream/cam_stream.ino). |
| [tests/](tests/) and [scripts/](scripts/) | Python integration tests, browser and device checks, packaging checks and web asset tooling. |
| [.github/workflows/](.github/workflows/) | Backend and container checks, Windows packaging and Android builds and device tests. |

## Build, deploy or contribute

- Build a Windows bundle or Android APK and connect it to your server. [Client guide](docs/clients.md)
- Run PostgreSQL with Docker Compose or deploy the service on Render. [Deployment guide](docs/deployment.md)
- Set up a development environment, run tests and contribute a change. [Contributing](CONTRIBUTING.md)

Earlier project plans and setup notes are kept in the [documentation archive](docs/archive/).

## License

Mimo is licensed under the MIT License. The bundled dashboard libraries and optional face-landmark model have their own notices. [Web library notices](web/vendor/) · [Model license](server/modules/cv_pipeline/models/LICENSE.txt)
