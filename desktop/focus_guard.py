"""Apply the signed-in student's chosen foreground app limits on Windows."""

import base64
import hashlib
import json
import os
import time
from datetime import date
from pathlib import Path

import httpx

ESSENTIAL = {
    "mimo",
    "explorer",
    "systemsettings",
    "taskmgr",
    "winlogon",
    "logonui",
    "consent",
    "lockapp",
    "msedgewebview2",
    "credentialuibroker",
    "applicationframehost",
    "startmenuexperiencehost",
    "shellexperiencehost",
    "securityhealthsystray",
}


def account_file(server, token, folder):
    try:
        payload = token.split(".")[1]
        subject = int(json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["sub"])
    except (ValueError, TypeError, KeyError, IndexError):
        return None
    namespace = hashlib.sha256(f"{server}|{subject}".encode()).hexdigest()
    return folder / (namespace + ".json")


def minimize_foreground(app):
    import psutil
    import win32con
    import win32gui
    import win32process

    hwnd = win32gui.GetForegroundWindow()
    if not hwnd or app in ESSENTIAL:
        return
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    if (
        psutil.Process(pid).name().lower().removesuffix(".exe") == app
        and hwnd == win32gui.GetForegroundWindow()
    ):
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)


def minimize_visible_apps(blocked, still_current):
    """Minimize normal, visible top-level windows owned by the selected applications."""
    import psutil
    import pywintypes
    import win32con
    import win32gui
    import win32process

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            name = psutil.Process(pid).name().lower().removesuffix(".exe")
            if name in blocked and still_current() and win32process.GetWindowThreadProcessId(hwnd)[1] == pid:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWMINNOACTIVE)
        except (psutil.Error, pywintypes.error):
            pass
        return True

    win32gui.EnumWindows(visit, None)


class ForegroundLimits:
    def __init__(self, folder=None):
        self.folder = folder or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Mimo" / "focus"
        self.identity = None
        self.path = None
        self.usage = {}
        self.day = None
        self.rules = {}
        self.until = 0
        self.multiwindow = False
        self.next_windows_check = 0
        self.poll = 0
        self.last_save = 0
        self.last_app = ""
        self.last_sample = 0

    def pause(self):
        self.last_app = ""

    def sample(self, server, token, app, still_current):
        now = time.monotonic()
        day = date.today().isoformat()
        if self.identity != (server, token) or self.day != day:
            self.identity = (server, token)
            self.path = account_file(server, token, self.folder)
            self.rules = {}
            self.usage = {}
            self.day = day
            self.poll = self.until = 0
            self.pause()
            if self.path and self.path.exists():
                try:
                    saved = json.loads(self.path.read_text(encoding="utf-8"))
                    if saved["day"] == day:
                        self.usage = {name: float(value) for name, value in saved["usage"].items()}
                except (OSError, KeyError, ValueError, TypeError):
                    pass
        if self.path is None:
            return
        if now >= self.poll:
            self.poll = now + 10
            try:
                response = httpx.get(
                    server + "/focus/policy", headers={"Authorization": "Bearer " + token}, timeout=2
                )
                if response.status_code in {401, 403, 404}:
                    self.rules = {}
                response.raise_for_status()
                data = response.json()
                self.rules = {r["app"].lower().removesuffix(".exe"): r for r in data["policy"]["apps"]}
                self.multiwindow = data["policy"].get("multiwindow", False)
                self.until = now + max(0, data["focus_until"] - data["server_now"])
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                pass
        if not still_current():
            self.pause()
            return
        if self.last_app in self.rules:
            self.usage[self.last_app] = self.usage.get(self.last_app, 0) + min(
                15, max(0, now - self.last_sample)
            )
            if now - self.last_save >= 5 or self.last_app != app:
                self.folder.mkdir(parents=True, exist_ok=True)
                temp = self.path.with_suffix(".tmp")
                temp.write_text(json.dumps({"day": day, "usage": self.usage}), encoding="utf-8")
                temp.replace(self.path)
                self.last_save = now
        self.last_app, self.last_sample = app, now
        if self.multiwindow and now < self.until and now >= self.next_windows_check:
            self.next_windows_check = now + 4
            blocked = {
                name
                for name, rule in self.rules.items()
                if name not in ESSENTIAL
                and (rule["during_focus"] or self.usage.get(name, 0) >= rule["minutes"] * 60)
            }
            if blocked:
                minimize_visible_apps(blocked, still_current)
                return
        rule = self.rules.get(app)
        if (
            rule
            and app not in ESSENTIAL
            and (
                self.usage.get(app, 0) >= rule["minutes"] * 60 or (now < self.until and rule["during_focus"])
            )
        ):
            minimize_foreground(app)
