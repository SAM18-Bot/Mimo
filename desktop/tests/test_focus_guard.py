import base64
from types import SimpleNamespace
from unittest.mock import Mock

from desktop import focus_guard


def token(uid):
    value = ('{"sub":"%d"}' % uid).encode()
    return "unused." + base64.urlsafe_b64encode(value).decode().rstrip("=") + ".unused"


def test_only_selected_foreground_app_reaches_daily_limit(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(focus_guard, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    policy = {
        "policy": {
            "apps": [
                {"app": "Game.exe", "minutes": 1, "during_focus": False},
                {"app": "explorer.exe", "minutes": 0, "during_focus": False},
            ]
        },
        "server_now": 100,
        "focus_until": 0,
    }
    monkeypatch.setattr(
        focus_guard.httpx, "get", lambda *args, **kwargs: Mock(status_code=200, json=lambda: policy)
    )
    minimized = []
    monkeypatch.setattr(focus_guard, "minimize_foreground", minimized.append)
    guard = focus_guard.ForegroundLimits(tmp_path)

    def sample(app, user=1):
        guard.sample("https://school.example", token(user), app, lambda: True)

    sample("game")
    for _ in range(4):
        clock[0] += 15
        sample("game")
    assert minimized == ["game"]
    sample("explorer")
    sample("game", 2)
    assert minimized == ["game"]
    guard = focus_guard.ForegroundLimits(tmp_path)
    sample("game", 1)
    assert minimized == ["game", "game"]
    guard.sample("https://school.example", token(1), "game", lambda: False)
    assert minimized == ["game", "game"]


def test_multiwindow_is_opt_in_and_excludes_essential_apps(tmp_path, monkeypatch):
    policy = {
        "policy": {
            "apps": [
                {"app": "game", "minutes": 60, "during_focus": True},
                {"app": "explorer", "minutes": 0, "during_focus": True},
            ],
            "multiwindow": True,
        },
        "server_now": 100,
        "focus_until": 160,
    }
    monkeypatch.setattr(focus_guard.httpx, "get", lambda *a, **k: Mock(status_code=200, json=lambda: policy))
    blocked = []
    monkeypatch.setattr(focus_guard, "minimize_visible_apps", lambda names, current: blocked.append(names))
    guard = focus_guard.ForegroundLimits(tmp_path)
    guard.sample("https://school.example", token(1), "editor", lambda: True)
    assert blocked == [{"game"}]
