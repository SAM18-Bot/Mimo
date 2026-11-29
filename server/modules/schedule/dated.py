"""Preview and persist dated work without modifying the recurring timetable."""

import hashlib
import json
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import recurring_ical_events
from fastapi import HTTPException
from icalendar import Calendar

from server.db.models import Assignment, ScheduleBlock
from server.modules.schedule.manager import get_active_profile, _free_windows, _parse_time, schedule_zone

HORIZON_DAYS = 90


def context(db, uid, fallback_zone):
    profile = get_active_profile(db, uid)
    if not profile:
        raise HTTPException(409, "Set up your weekly schedule first.")
    try:
        zone = schedule_zone(profile) or ZoneInfo(fallback_zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(422, "Choose a valid time zone.")
    return profile, zone


def stamp(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def hhmm(minutes):
    return f"{minutes // 60:02}:{minutes % 60:02}"


def bounds(profile):
    a, b = _parse_time(profile.wake_time), _parse_time(profile.sleep_time)
    return [(a, b)] if a < b else [(0, b), (a, 1440)]


def minute(value):
    return 1440 if value == "24:00" else _parse_time(value)


def assignment_plan(db, uid, aid, cmd, now=None):
    task = db.get(Assignment, aid)
    if not task or task.user_id != uid:
        raise HTTPException(404, "Assignment was not found.")
    if task.status == "done":
        raise HTTPException(409, "This assignment is already complete.")
    profile, zone = context(db, uid, cmd.zone)
    now = (now or datetime.now(timezone.utc)).astimezone(zone)
    today = now.date()
    last = min(task.due_date, today + timedelta(days=HORIZON_DAYS - 1))
    rows = (
        db.query(ScheduleBlock)
        .filter(
            ScheduleBlock.profile_id == profile.id,
            (ScheduleBlock.block_date.is_(None)) | (ScheduleBlock.block_date.between(today, last)),
        )
        .all()
    )
    reserved = sum(
        minute(r.end_time) - minute(r.start_time)
        for r in rows
        if r.assignment_id == aid
        and r.status == "planned"
        and r.block_date
        and (
            r.block_date > today
            or (r.block_date == today and minute(r.end_time) > now.hour * 60 + now.minute)
        )
    )
    remaining = max(0, cmd.minutes - reserved)
    slots = []
    day = today
    while day <= last and remaining:
        busy = [
            (minute(r.start_time), minute(r.end_time))
            for r in rows
            if r.day_of_week == day.weekday()
            and r.block_date in (None, day)
            and (not r.starts_on or day >= r.starts_on)
            and r.status not in {"skipped", "missed", "moved"}
        ]
        earliest = (
            (now.hour * 60 + now.minute + (1 if now.second or now.microsecond else 0)) if day == today else 0
        )
        latest = minute(task.due_time) if day == task.due_date and task.due_time else 1440
        for start, end in bounds(profile):
            for a, b in (
                _free_windows(max(start, earliest), min(end, latest), busy)
                if max(start, earliest) < min(end, latest)
                else []
            ):
                while a < b and remaining:
                    size = min(remaining, cmd.session_minutes, b - a)
                    if size < min(5, remaining):
                        break
                    slots.append({"date": day.isoformat(), "start": hhmm(a), "end": hhmm(a + size)})
                    remaining -= size
                    a += size + (profile.break_minutes or 0)
        day += timedelta(days=1)
    return (
        {
            "slots": slots,
            "reserved": reserved,
            "shortfall": remaining,
            "preview_id": stamp(
                [aid, profile.id, task.due_date.isoformat(), task.due_time, cmd.minutes, reserved, slots]
            ),
        },
        profile,
        task,
    )


def save_plan(db, uid, aid, cmd):
    # Serialize new reservations against other device requests for this account.
    from server.modules.focus.sessions import lock_account

    if cmd.preview_id:
        lock_account(db, uid)
    preview, profile, task = assignment_plan(db, uid, aid, cmd)
    if cmd.preview_id:
        if cmd.preview_id != preview["preview_id"]:
            raise HTTPException(409, "Availability changed. Preview the plan again.")
        for slot in preview["slots"]:
            day = date.fromisoformat(slot["date"])
            db.add(
                ScheduleBlock(
                    profile_id=profile.id,
                    assignment_id=aid,
                    block_date=day,
                    day_of_week=day.weekday(),
                    start_time=slot["start"],
                    end_time=slot["end"],
                    kind="study",
                    title=task.title[:200],
                    subject=task.subject,
                    flexibility="movable",
                    source="assignment",
                    priority=task.priority or "medium",
                    status="planned",
                )
            )
        db.commit()
    return preview


def local_datetime(value, zone):
    if isinstance(value, datetime):
        return value.astimezone(zone) if value.tzinfo else value.replace(tzinfo=zone)
    return datetime.combine(value, time.min, zone)


def occurrences(text, zone, today):
    encoded = text.encode()
    if len(encoded) > 262144 or not text.lstrip("\ufeff\r\n ").upper().startswith("BEGIN:VCALENDAR"):
        raise ValueError("Choose a valid .ics file up to 256 KB.")
    if re.search(r"FREQ=(SECONDLY|MINUTELY|HOURLY)|(?:BYSECOND|BYMINUTE|BYHOUR)=[^;:\r\n]*,", text, re.I):
        raise ValueError("Use a timetable with at most one recurrence per event per day.")
    unfolded = re.sub(r"\r?\n[ \t]", "", text).upper()
    for line in unfolded.splitlines():
        if line.startswith(("RRULE:", "EXRULE:")):
            parts = dict(pair.split("=", 1) for pair in line.split(":", 1)[1].split(";") if "=" in pair)
            if (
                parts.get("FREQ") not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}
                or any("," in parts.get(key, "") for key in ("BYSECOND", "BYMINUTE", "BYHOUR"))
                or int(parts.get("INTERVAL", "1")) < 1
            ):
                raise ValueError("Use daily or less frequent timetable recurrences.")
    cal = Calendar.from_ical(encoded)
    events = cal.walk("VEVENT")
    if len(events) > 250 or any(not e.get("UID") or not e.get("DTSTART") for e in events):
        raise ValueError("Supply at most 250 timetable events with a UID and start time.")
    if not events and "METHOD:CANCEL" not in text.upper():
        # A named empty calendar can be deliberately reimported to clear its entries.
        if cal.name != "VCALENDAR":
            raise ValueError("Invalid calendar.")
    for event in events:
        event_start = local_datetime(event.decoded("DTSTART"), zone)
        if event.get("RRULE") and event_start.date() < today - timedelta(days=3660):
            raise ValueError("For an old recurring timetable, export the current school term.")
        if event.get("DTEND"):
            duration = local_datetime(event.decoded("DTEND"), zone) - event_start
        else:
            duration = event.decoded("DURATION") if event.get("DURATION") else timedelta(0)
        if duration > timedelta(days=366):
            raise ValueError("A timetable event may span up to one year.")
    start = datetime.combine(today, time.min, zone)
    end = start + timedelta(days=HORIZON_DAYS)
    items = {}
    for event in recurring_ical_events.of(cal).between(start, end):
        if (
            str(event.get("STATUS", "")).upper() == "CANCELLED"
            or str(event.get("TRANSP", "")).upper() == "TRANSPARENT"
        ):
            continue
        a = local_datetime(event.decoded("DTSTART"), zone)
        b = (
            local_datetime(event.decoded("DTEND"), zone)
            if event.get("DTEND")
            else a
            + (
                event.decoded("DURATION")
                if event.get("DURATION")
                else timedelta(days=1)
                if not isinstance(event.decoded("DTSTART"), datetime)
                else timedelta(0)
            )
        )
        if b <= a:
            continue
        rec = event.decoded("RECURRENCE-ID") if event.get("RECURRENCE-ID") else event.decoded("DTSTART")
        uid = str(event["UID"])
        identity = local_datetime(rec, zone).astimezone(timezone.utc).isoformat()
        cursor = max(a, start)
        while cursor < min(b, end):
            midnight = datetime.combine(cursor.date() + timedelta(days=1), time.min, zone)
            stop = min(b, end, midnight)
            key = stamp([uid, identity, (cursor.date() - a.date()).days])[:40]
            items[key] = {
                "date": cursor.date().isoformat(),
                "start": hhmm(cursor.hour * 60 + cursor.minute),
                "end": "24:00"
                if stop == midnight
                else hhmm(
                    min(1440, stop.hour * 60 + stop.minute + int(bool(stop.second or stop.microsecond)))
                ),
                "title": str(event.get("SUMMARY") or "Class")[:200],
            }
            if len(items) > 1600:
                raise ValueError("The next 90 days contain more than 1,600 timetable entries.")
            cursor = stop
    return items


def import_calendar(db, uid, cmd):
    from server.modules.focus.sessions import lock_account

    if cmd.preview_id:
        lock_account(db, uid)
    profile, zone = context(db, uid, cmd.zone)
    today = datetime.now(zone).date()
    prefix = "cal:" + stamp(cmd.calendar.strip().casefold())[:24] + ":"
    if not cmd.calendar.strip():
        raise HTTPException(422, "Give this calendar a name to use for future imports.")
    try:
        result = occurrences(cmd.content, zone, today)
    except (ValueError, TypeError, KeyError, OverflowError, IndexError) as exc:
        raise HTTPException(422, f"Cannot import timetable: {str(exc)[:180]}") from exc
    expected = {prefix + k: v for k, v in result.items()}
    rows = (
        db.query(ScheduleBlock)
        .filter(
            ScheduleBlock.profile_id == profile.id,
            (ScheduleBlock.block_date.is_(None))
            | (ScheduleBlock.block_date.between(today, today + timedelta(days=HORIZON_DAYS - 1))),
        )
        .all()
    )
    existing = {r.external_key: r for r in rows if (r.external_key or "").startswith(prefix)}
    others = [r for r in rows if r.external_key not in existing and r.status == "planned"]
    changes = []
    for key, item in sorted(expected.items(), key=lambda p: (p[1]["date"], p[1]["start"], p[0])):
        day = date.fromisoformat(item["date"])
        old = existing.get(key)
        unchanged = old and (old.block_date, old.start_time, old.end_time, old.title) == (
            day,
            item["start"],
            item["end"],
            item["title"],
        )
        conflict = any(
            r.day_of_week == day.weekday()
            and r.block_date in (None, day)
            and (not r.starts_on or day >= r.starts_on)
            and r.start_time < item["end"]
            and r.end_time > item["start"]
            for r in others
        )
        changes.append(
            {**item, "action": "keep" if unchanged else "update" if old else "add", "conflict": conflict}
        )
    removed = sorted(set(existing) - set(expected))
    version = stamp([profile.id, cmd.calendar.strip().casefold(), sorted(expected.items()), changes, removed])
    if cmd.preview_id:
        if cmd.preview_id != version:
            raise HTTPException(409, "The timetable changed. Preview the file again.")
        for key in removed:
            db.delete(existing[key])
        for key, item in expected.items():
            day = date.fromisoformat(item["date"])
            row = existing.get(key) or ScheduleBlock(
                profile_id=profile.id,
                external_key=key,
                kind="fixed",
                flexibility="fixed",
                source="calendar",
                priority="high",
                status="planned",
            )
            row.day_of_week, row.block_date, row.title = day.weekday(), day, item["title"]
            row.start_time, row.end_time = item["start"], item["end"]
            db.add(row)
        db.commit()
    return {"entries": changes, "removed": len(removed), "preview_id": version, "days": HORIZON_DAYS}
