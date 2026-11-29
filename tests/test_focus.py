from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from server.db.models import (
    Assignment,
    FocusResult,
    ParentStudentLink,
    ScheduleBlock,
    ScheduleProfile,
    StudySession,
    User,
)
from server.modules.auth.security import create_access_token
from server.modules.focus import sessions
from server.api import routes_focus
from server.modules.schedule.dated import assignment_plan


def account(db, role="student"):
    user = User(email=f"{role}-two@example.org", role=role)
    db.add(user)
    db.commit()
    return user.id, {"Authorization": "Bearer " + create_access_token(user.id, role)}


def advance_clock(monkeypatch):
    seconds = [int(datetime.now(timezone.utc).timestamp())]
    proxy = SimpleNamespace(time=lambda: seconds[0])
    for module in (sessions, routes_focus):
        monkeypatch.setattr(module, "time", proxy)
    return seconds


def test_timer_clients_retries_strict_phases_and_completion(client, auth_headers, db_session, monkeypatch):
    now = advance_clock(monkeypatch)
    path = "/focus/timer"

    def command(action, revision, **options):
        return client.post(path, json=dict(action=action, revision=revision, **options), headers=auth_headers)

    assert client.get(path).status_code == 401
    started = command(
        "start", 0, mode="pomodoro", minutes=1, rounds=5, short_break=1, long_break=2, tag="Math", strict=True
    ).json()
    assert started["timer"]["remaining"] == 60
    assert command("start", 0).status_code == 409
    assert command("pause", 1).status_code == 423
    assert client.put("/focus/policy", json={"revision": 0}, headers=auth_headers).status_code == 423
    _, other = account(db_session)
    assert client.get(path, headers=other).json()["timer"] is None
    now[0] += 60
    assert client.get(path, headers=auth_headers).json()["timer"]["phase"] == "short break"
    assert not client.get("/focus/policy", headers=auth_headers).json()["focus_active"]
    now[0] += 360
    assert client.get(path, headers=auth_headers).json()["timer"]["phase"] == "long break"
    now[0] += 180
    sessions.settle_due()
    assert client.get(path, headers=auth_headers).json()["timer"] is None
    assert client.get("/focus/progress", headers=auth_headers).json()["tags"] == {"Math": 300}
    assert db_session.query(StudySession).one().duration_s == 300
    assert db_session.query(FocusResult).count() == 1
    assert command("start", 2, mode="stopwatch").status_code == 200
    now[0] += 11
    assert command("pause", 3).json()["timer"]["elapsed"] == 11
    now[0] += 30
    assert command("resume", 4).json()["timer"]["elapsed"] == 11
    now[0] += 5
    assert command("finish", 5).json()["timer"] is None
    assert command("finish", 5).status_code == 409
    assert client.get("/focus/progress", headers=auth_headers).json()["tags"]["Study"] == 16


def test_group_membership_privacy_leaderboard_and_parent_revocation(
    client, auth_headers, db_session, monkeypatch
):
    now = advance_clock(monkeypatch)
    _, other = account(db_session)
    for h, alias in ((auth_headers, "Nova"), (other, "River")):
        assert client.put("/focus/community/profile", headers=h, json={"alias": alias}).is_success
    room = client.post("/focus/rooms", headers=auth_headers, json={"name": "Exam prep"}).json()
    detail = "/focus/rooms/" + room["id"]
    assert client.get(detail, headers=other).status_code == 404
    assert client.get("/focus/community", headers=other).json()["public_rooms"] == []
    assert client.post("/focus/rooms/join", headers=other, json={"code": room["id"]}).status_code == 404
    assert client.post("/focus/rooms/join", headers=other, json={"code": room["invite"]}).is_success
    assert client.post(
        "/focus/timer", headers=auth_headers, json={"revision": 0, "action": "start", "room_id": room["id"]}
    ).is_success
    assert {"name": "Nova", "phase": "focus"} in client.get(detail, headers=other).json()["members"]
    now[0] += 125
    assert client.post(
        "/focus/timer", headers=auth_headers, json={"revision": 1, "action": "finish"}
    ).is_success
    assert client.get(detail, headers=other).json()["ranking"] == [{"name": "Nova", "seconds": 125}]
    assert client.get("/focus/community", headers=other).json()["global"] == []
    assert client.put(
        "/focus/community/profile", headers=auth_headers, json={"alias": "Nova", "share_rank": True}
    ).is_success
    assert client.get("/focus/community", headers=other).json()["global"][0]["seconds"] == 125
    assert client.delete(detail + "/membership", headers=auth_headers).status_code == 204
    assert client.get(detail, headers=auth_headers).status_code == 404
    assert client.delete(detail + "/membership", headers=other).status_code == 204
    assert client.post("/focus/rooms/join", headers=other, json={"code": room["invite"]}).status_code == 404
    parent, headers = account(db_session, "parent")
    db_session.add(ParentStudentLink(parent_id=parent, student_id=1))
    db_session.commit()
    shared = client.get("/focus/sharing", headers=auth_headers).json()
    assert shared["parents"][0]["id"] == parent
    assert shared["preview"] == client.get("/parent/summary/1", headers=headers).json()
    assert client.get("/focus/progress", headers=headers).status_code == 403
    assert client.delete(f"/focus/sharing/{parent}", headers=auth_headers).status_code == 204
    assert client.get("/parent/summary/1", headers=headers).status_code in {403, 404}


def test_guard_pair_rotation_and_timed_lock(client, auth_headers, monkeypatch):
    now = advance_clock(monkeypatch)

    def pair():
        key = client.post("/focus/browser-key", headers=auth_headers).json()["key"]
        return {"X-Mimo-Guard": key}

    first = pair()
    saved = client.put(
        "/focus/policy",
        headers=auth_headers,
        json={"revision": 0, "lock_minutes": 1, "blocked_sites": ["Maps.Example.org"]},
    ).json()
    assert saved["policy"]["blocked_sites"] == ["maps.example.org"]
    browser_policy = client.get("/focus/browser-policy", headers=first).json()["policy"]
    assert browser_policy["blocked_sites"] == saved["policy"]["blocked_sites"]
    assert "apps" not in browser_policy and "multiwindow" not in browser_policy
    assert client.get("/focus/sharing", headers=first).status_code == 401
    assert client.put("/focus/policy", headers=auth_headers, json={"revision": 1}).status_code == 423
    now[0] += 61
    assert client.put("/focus/policy", headers=auth_headers, json={"revision": 1}).is_success
    second = pair()
    assert client.get("/focus/browser-policy", headers=first).status_code == 401
    assert client.delete("/focus/browser-key", headers=auth_headers).status_code == 204
    assert client.get("/focus/browser-policy", headers=second).status_code == 401


def profile_task(db, day, deadline="10:00"):
    p = ScheduleProfile(user_id=1, timezone="UTC", wake_time="08:00", sleep_time="23:00", break_minutes=0)
    db.add(p)
    task = Assignment(user_id=1, title="Read chapter", subject="Math", due_date=day, due_time=deadline)
    db.add(task)
    db.commit()
    return p, task


def test_deadline_shortfall_and_future_busy_blocks(db_session):
    day = date(2027, 1, 4)
    p, task = profile_task(db_session, day)
    db_session.add(
        ScheduleBlock(
            profile_id=p.id,
            day_of_week=day.weekday(),
            start_time="15:00",
            end_time="16:00",
            kind="fixed",
            title="Lab",
        )
    )
    db_session.commit()
    cmd = SimpleNamespace(zone="UTC", minutes=100, session_minutes=30)
    result, _, _ = assignment_plan(
        db_session, 1, task.id, cmd, datetime(2027, 1, 4, 9, 15, tzinfo=timezone.utc)
    )
    assert result["slots"] == [
        {"date": "2027-01-04", "start": "09:15", "end": "09:45"},
        {"date": "2027-01-04", "start": "09:45", "end": "10:00"},
    ]
    assert result["shortfall"] == 55


def test_planner_recurrence_updates_and_ownership(client, auth_headers, db_session):
    day = datetime.now(timezone.utc).date() + timedelta(days=8)
    p, task = profile_task(db_session, day)
    _, other = account(db_session)
    path = f"/focus/assignments/{task.id}/plan"
    request = {"minutes": 30, "session_minutes": 15}
    assert client.post(path, headers=other, json=request).status_code == 404
    plan = client.post(path, headers=auth_headers, json=request).json()
    assert len(plan["slots"]) >= 2 and plan["shortfall"] == 0
    assert client.post(
        path, headers=auth_headers, json={**request, "preview_id": plan["preview_id"]}
    ).is_success
    assert client.post(path, headers=auth_headers, json=request).json()["reserved"] == 30
    manual = {"title": "Dance", "date": day.isoformat(), "start": "17:00", "end": "18:00", "weekly": True}
    assert client.post("/focus/schedule", headers=auth_headers, json=manual).status_code == 201

    def week(d):
        return client.get("/schedule/weekly", params={"week": d.isoformat()}, headers=auth_headers).json()

    assert not any(r["title"] == "Dance" for r in week(day - timedelta(days=7)))
    assert any(r["title"] == "Dance" for r in week(day + timedelta(days=7)))
    start = day.strftime("%Y%m%d")
    skip = (day + timedelta(days=7)).strftime("%Y%m%d")
    content = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Mimo Tests//EN",
            "BEGIN:VEVENT",
            "UID:lab-1",
            "DTSTART:" + start + "T173000Z",
            "DTEND:" + start + "T183000Z",
            "RRULE:FREQ=WEEKLY;COUNT=3",
            "EXDATE:" + skip + "T173000Z",
            "SUMMARY:Lab",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )

    def preview(text, key=None):
        return client.post(
            "/focus/timetable",
            headers=auth_headers,
            json={"calendar": "School", "content": text, "preview_id": key},
        )

    first = preview(content).json()
    assert len(first["entries"]) == 2 and all(e["conflict"] for e in first["entries"])
    assert preview(content, first["preview_id"]).is_success
    assert all(e["action"] == "keep" for e in preview(content).json()["entries"])
    changed = content.replace("SUMMARY:Lab", "SUMMARY:Chemistry")
    assert preview(changed, first["preview_id"]).status_code == 409
    update = preview(changed).json()
    assert all(e["action"] == "update" for e in update["entries"])
    assert preview(changed, update["preview_id"]).is_success
    assert any(r["title"] == "Chemistry" for r in week(day))
    assert db_session.query(ScheduleBlock).filter_by(assignment_id=task.id).count() >= 2


def test_scheduled_limits_use_chosen_time_zone(client, auth_headers, db_session, monkeypatch):
    from zoneinfo import ZoneInfo

    now = advance_clock(monkeypatch)
    day = datetime.now(timezone.utc).date() + timedelta(days=8)
    p, _ = profile_task(db_session, day)
    p.timezone = "local"
    db_session.commit()
    saved = client.post(
        "/focus/schedule",
        headers=auth_headers,
        json={
            "title": "Evening revision",
            "date": day.isoformat(),
            "start": "17:00",
            "end": "17:30",
            "zone": "Asia/Kolkata",
            "weekly": True,
        },
    )
    assert saved.status_code == 201
    client.put("/focus/policy", headers=auth_headers, json={"revision": 0, "browser_study": True})
    now[0] = int(
        datetime.combine(day, datetime.min.time(), ZoneInfo("Asia/Kolkata"))
        .replace(hour=17, minute=10)
        .timestamp()
    )
    policy = client.get("/focus/policy", headers=auth_headers).json()
    assert policy["focus_active"] and policy["focus_until"] - now[0] == 1200
    now[0] += 1200
    assert not client.get("/focus/policy", headers=auth_headers).json()["focus_active"]
