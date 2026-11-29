"""Exercise native minimization against a disposable, uniquely named Windows app."""

import os
import subprocess
import tempfile
import time
from pathlib import Path

import win32gui
import win32process

from desktop.focus_guard import minimize_visible_apps


def check_window():
    source = """
using System;
using System.Windows.Forms;
class MimoLimitFixture {
    [STAThread] static void Main() {
        Application.Run(new Form { Text = "Mimo limit verification" });
    }
}
"""
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        program = folder / "MimoLimitFixture.exe"
        fixture = folder / "fixture.cs"
        fixture.write_text(source, encoding="utf-8")
        subprocess.run(
            [
                str(compiler),
                "/nologo",
                "/target:winexe",
                "/reference:System.Windows.Forms.dll",
                "/reference:System.Drawing.dll",
                "/out:" + str(program),
                str(fixture),
            ],
            check=True,
        )
        process = subprocess.Popen([str(program)])
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                window = win32gui.FindWindow(None, "Mimo limit verification")
                if (
                    window
                    and win32gui.IsWindowVisible(window)
                    and win32process.GetWindowThreadProcessId(window)[1] == process.pid
                ):
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("The test window did not appear.")
            minimize_visible_apps({"another-fixture"}, lambda: True)
            assert not win32gui.IsIconic(window)
            minimize_visible_apps({"mimolimitfixture"}, lambda: False)
            assert not win32gui.IsIconic(window)
            minimize_visible_apps({"mimolimitfixture"}, lambda: True)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and not win32gui.IsIconic(window):
                time.sleep(0.05)
            assert win32gui.IsIconic(window), "The selected app should be minimized."
            print("Windows left an allowed app visible and minimized the selected test app.")
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    check_window()
