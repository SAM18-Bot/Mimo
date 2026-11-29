import hashlib
import re
import secrets
import time
from collections import Counter
from datetime import date as CalendarDate, datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from server.api.routes_auth import current_user
from server.db.database import get_db
from server.db.models import (
    ScheduleBlock,
    FocusMember,
    FocusResult,
    FocusRoom,
    FocusState,
    ParentStudentLink,
    User,
)
from server.modules.auth.manager import weekly_student_summary
from server.modules.focus.sessions import clock, control, read_timer, writable_state
from server.modules.schedule.manager import get_active_profile, schedule_zone

router = APIRouter(prefix="/focus", tags=["focus"])


def student(user: User = Depends(current_user)):
    if user.role != "student":
        raise HTTPException(403, "A student account is required.")
    return user


class TimerCommand(BaseModel):
    action: Literal["start", "pause", "resume", "finish"]
    revision: int = Field(ge=0)
    mode: Literal["countdown", "pomodoro", "stopwatch"] = "countdown"
    minutes: int = Field(25, ge=1, le=360)
    rounds: int = Field(4, ge=1, le=12)
    short_break: int = Field(5, ge=1, le=60)
    long_break: int = Field(15, ge=1, le=120)
    tag: str = Field("Study", max_length=80)
    strict: bool = False
    room_id: str | None = Field(None, max_length=36)


@router.get("/timer")
def timer(user=Depends(student), db=Depends(get_db)):
    return read_timer(db, user.id)


@router.post("/timer")
def change_timer(command: TimerCommand, user=Depends(student), db=Depends(get_db)):
    return control(db, user.id, command)


class AppRule(BaseModel):
    app: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,160}$")
    minutes: int = Field(ge=0, le=1440)
    during_focus: bool = False


class Policy(BaseModel):
    apps: list[AppRule] = Field(default_factory=list, max_length=100)
    blocked_sites: list[str] = Field(default_factory=list, max_length=150)
    study_sites: list[str] = Field(default_factory=list, max_length=150)
    study_channels: list[str] = Field(default_factory=list, max_length=100)
    browser_study: bool = False
    youtube_study: bool = False
    short_feeds: bool = False
    adult_filter: bool = False
    multiwindow: bool = False

    @field_validator("blocked_sites", "study_sites")
    @classmethod
    def sites(cls, values):
        domains = [v.strip().lower().rstrip(".") for v in values]
        label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        if any(len(d) > 253 or not re.fullmatch(rf"{label}(?:\.{label})+", d) for d in domains):
            raise ValueError("Enter hostnames such as example.org.")
        return list(dict.fromkeys(domains))

    @field_validator("study_channels")
    @classmethod
    def channels(cls, values):
        channels = [v.strip() for v in values]
        if any(not re.fullmatch(r"@[\w.-]{1,60}|UC[\w-]{22}", c) for c in channels):
            raise ValueError("Enter a YouTube @handle or channel ID.")
        return list(dict.fromkeys(channels))


class PolicyChange(Policy):
    revision: int = Field(ge=0)
    lock_minutes: int = Field(0, ge=0, le=1440)


def scheduled_focus_end(db, uid, now):
    profile = get_active_profile(db, uid)
    if not profile:
        return 0
    utc = datetime.fromtimestamp(now, timezone.utc).date()
    rows = (
        db.query(ScheduleBlock)
        .filter_by(profile_id=profile.id, source="manual", status="planned")
        .filter(
            ScheduleBlock.block_date.is_(None)
            | ScheduleBlock.block_date.between(utc - timedelta(days=1), utc + timedelta(days=1))
        )
        .all()
    )
    until = 0
    for row in rows:
        zone = ZoneInfo(row.focus_zone) if row.focus_zone else schedule_zone(profile) or timezone.utc
        local = datetime.fromtimestamp(now, zone)
        if (
            row.day_of_week != local.weekday()
            or row.block_date not in (None, local.date())
            or (row.starts_on and row.starts_on > local.date())
            or not row.start_time <= local.strftime("%H:%M") < row.end_time
        ):
            continue
        hour, minute = map(int, row.end_time.split(":"))
        until = max(until, int(local.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()))
    return until


def policy_view(state, now, db=None):
    timer = state.timer if state else None
    reading = clock(timer, now) if timer else None
    active = bool(timer and timer["since"] is not None and reading["phase"] == "focus")
    policy = state.policy if state and state.policy else Policy().model_dump()
    until = now + reading["remaining"] if active else 0
    if (
        db is not None
        and state
        and (not timer or reading["finished"])
        and (
            policy["browser_study"]
            or policy["youtube_study"]
            or policy["multiwindow"]
            or any(a["during_focus"] for a in policy["apps"])
        )
    ):
        until = scheduled_focus_end(db, state.user_id, now)
    return {
        "policy": policy,
        "revision": state.policy_revision if state else 0,
        "server_now": now,
        "locked_until": max(state.locked_until if state else 0, timer["strict_until"] if timer else 0),
        "focus_active": until > now,
        "focus_until": until,
    }


@router.get("/policy")
def get_policy(user=Depends(student), db=Depends(get_db)):
    return policy_view(db.get(FocusState, user.id), int(time.time()), db)


@router.put("/policy")
def save_policy(command: PolicyChange, user=Depends(student), db=Depends(get_db)):
    state = writable_state(db, user.id)
    now = int(time.time())
    if policy_view(state, now)["locked_until"] > now:
        raise HTTPException(423, "Your guard settings are locked until the commitment ends.")
    if state.policy_revision != command.revision:
        raise HTTPException(409, "Guard settings changed on another device. Refresh and retry.")
    normalized = command.model_dump(exclude={"revision", "lock_minutes"})
    if len({a["app"].lower() for a in normalized["apps"]}) != len(normalized["apps"]):
        raise HTTPException(422, "Specify each app once.")
    state.policy = normalized
    state.policy_revision += 1
    state.locked_until = now + command.lock_minutes * 60 if command.lock_minutes else 0
    db.commit()
    return policy_view(state, now, db)


@router.post("/browser-key")
def browser_key(user=Depends(student), db=Depends(get_db)):
    state = writable_state(db, user.id)
    key = secrets.token_urlsafe(32)
    state.guard_hash = hashlib.sha256(key.encode()).hexdigest()
    db.commit()
    return {"key": key}


@router.delete("/browser-key", status_code=204)
def revoke_key(user=Depends(student), db=Depends(get_db)):
    state = writable_state(db, user.id)
    state.guard_hash = None
    db.commit()


@router.get("/browser-policy")
def browser_policy(key: str = Header(..., alias="X-Mimo-Guard", max_length=100), db=Depends(get_db)):
    state = db.query(FocusState).filter_by(guard_hash=hashlib.sha256(key.encode()).hexdigest()).first()
    if not state:
        raise HTTPException(401, "Pair this browser with Mimo.")
    view = policy_view(state, int(time.time()), db)
    browser_fields = {
        "study_sites",
        "blocked_sites",
        "study_channels",
        "browser_study",
        "youtube_study",
        "short_feeds",
        "adult_filter",
    }
    return {
        "server_now": view["server_now"],
        "focus_until": view["focus_until"],
        "policy": {name: value for name, value in view["policy"].items() if name in browser_fields},
    }


class GroupProfile(BaseModel):
    alias: str = Field(min_length=1, max_length=32, pattern=r"^[\w -]+$")
    share_rank: bool = False


@router.put("/community/profile")
def group_profile(command: GroupProfile, user=Depends(student), db=Depends(get_db)):
    if not command.alias.strip():
        raise HTTPException(422, "Enter a study nickname.")
    state = writable_state(db, user.id)
    state.alias, state.share_rank = command.alias.strip(), command.share_rank
    db.commit()
    return {"alias": state.alias, "share_rank": state.share_rank}


class NewRoom(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    public: bool = False


class JoinRoom(BaseModel):
    code: str = Field(min_length=1, max_length=48)


def joinable(db, uid):
    state = writable_state(db, uid)
    if not state.alias:
        raise HTTPException(422, "Choose a study nickname first.")
    if db.query(FocusMember).filter_by(user_id=uid).count() >= 20:
        raise HTTPException(409, "Leave a room before joining another.")


@router.post("/rooms", status_code=201)
def create_room(command: NewRoom, user=Depends(student), db=Depends(get_db)):
    joinable(db, user.id)
    if not command.name.strip():
        raise HTTPException(422, "Enter a room name.")
    if db.query(FocusRoom).filter_by(owner_id=user.id).count() >= 20:
        raise HTTPException(409, "You can own up to 20 active rooms.")
    room = FocusRoom(
        id=str(uuid4()),
        invite=secrets.token_urlsafe(12),
        name=command.name.strip(),
        public=command.public,
        owner_id=user.id,
    )
    db.add(room)
    db.flush()
    db.add(FocusMember(room_id=room.id, user_id=user.id))
    db.commit()
    return {"id": room.id, "invite": room.invite}


@router.post("/rooms/join")
def join_room(command: JoinRoom, user=Depends(student), db=Depends(get_db)):
    from sqlalchemy import or_, and_

    room = (
        db.query(FocusRoom)
        .filter(
            or_(
                FocusRoom.invite == command.code,
                and_(FocusRoom.public.is_(True), FocusRoom.id == command.code),
            )
        )
        .first()
    )
    if not room:
        raise HTTPException(404, "Room was not found.")
    if db.get(FocusMember, (room.id, user.id)):
        return {"id": room.id}
    joinable(db, user.id)
    room = db.query(FocusRoom).filter_by(id=room.id).with_for_update().first()
    if not room:
        raise HTTPException(404, "Room was not found.")
    if db.query(FocusMember).filter_by(room_id=room.id).count() >= 200:
        raise HTTPException(409, "This room is full.")
    if not db.get(FocusMember, (room.id, user.id)):
        db.add(FocusMember(room_id=room.id, user_id=user.id))
    db.commit()
    return {"id": room.id}


@router.delete("/rooms/{room_id}/membership", status_code=204)
def leave_room(room_id: str, user=Depends(student), db=Depends(get_db)):
    state = writable_state(db, user.id)
    member = db.get(FocusMember, (room_id, user.id))
    if member:
        room = db.query(FocusRoom).filter_by(id=room_id).with_for_update().one()
        db.delete(member)
        db.flush()
        successor = db.query(FocusMember).filter_by(room_id=room_id).order_by(FocusMember.user_id).first()
        if successor is None:
            db.query(FocusResult).filter_by(room_id=room_id).update({FocusResult.room_id: None})
            db.delete(room)
        elif room.owner_id == user.id:
            room.owner_id = successor.user_id
    if state.timer and state.timer["room_id"] == room_id:
        state.timer = {**state.timer, "room_id": None}
        state.revision += 1
    db.commit()


def ranks(db, room_id=None):
    score = func.sum(FocusResult.seconds)
    q = db.query(FocusState.alias, score).join(FocusResult, FocusResult.user_id == FocusState.user_id)
    if room_id:
        q = q.join(
            FocusMember, (FocusMember.user_id == FocusState.user_id) & (FocusMember.room_id == room_id)
        )
        q = q.filter(FocusResult.room_id == room_id)
    else:
        q = q.filter(FocusState.share_rank.is_(True))
    return [
        {"name": name, "seconds": seconds}
        for name, seconds in q.filter(FocusResult.ended >= int(time.time()) - 7 * 86400)
        .group_by(FocusState.user_id, FocusState.alias)
        .order_by(score.desc(), FocusState.user_id)
        .limit(50)
    ]


@router.get("/community")
def community(user=Depends(student), db=Depends(get_db)):
    state = db.get(FocusState, user.id)
    membership = (
        db.query(FocusRoom)
        .join(FocusMember, FocusRoom.id == FocusMember.room_id)
        .filter(FocusMember.user_id == user.id)
        .all()
    )
    rooms = [{"id": r.id, "name": r.name, "invite": r.invite, "public": r.public} for r in membership]
    public = (
        db.query(FocusRoom)
        .filter(FocusRoom.public.is_(True), FocusRoom.id.notin_([r.id for r in membership]))
        .order_by(FocusRoom.name, FocusRoom.id)
        .limit(50)
    )
    return {
        "alias": state.alias if state else "",
        "share_rank": bool(state and state.share_rank),
        "rooms": rooms,
        "public_rooms": [{"id": r.id, "name": r.name} for r in public],
        "global": ranks(db),
    }


@router.get("/rooms/{room_id}")
def room_detail(room_id: str, user=Depends(student), db=Depends(get_db)):
    if not db.get(FocusMember, (room_id, user.id)):
        raise HTTPException(404, "Room was not found.")
    now = int(time.time())
    members = (
        db.query(FocusState)
        .join(FocusMember, FocusState.user_id == FocusMember.user_id)
        .filter(FocusMember.room_id == room_id)
        .order_by(FocusState.alias)
        .limit(200)
    )
    return {
        "members": [
            {
                "name": s.alias,
                "phase": clock(s.timer, now)["phase"]
                if s.timer
                and s.timer["room_id"] == room_id
                and s.timer["since"] is not None
                and not clock(s.timer, now)["finished"]
                else "away",
            }
            for s in members
        ],
        "ranking": ranks(db, room_id),
    }


@router.get("/progress")
def progress(user=Depends(student), db=Depends(get_db)):
    read_timer(db, user.id)
    now = int(time.time())
    zone = schedule_zone(get_active_profile(db, user.id)) or timezone.utc
    today = datetime.fromtimestamp(now, zone).date()
    rows = (
        db.query(FocusResult).filter(FocusResult.user_id == user.id).order_by(FocusResult.ended.desc()).all()
    )
    days, tags = set(), Counter()
    week = 0
    for row in rows:
        day = datetime.fromtimestamp(row.ended, zone).date()
        days.add(day)
        if 0 <= (today - day).days < 7:
            tags[row.tag] += row.seconds
            week += row.seconds
    cursor = today if today in days else today - timedelta(days=1)
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return {
        "streak": streak,
        "week_seconds": week,
        "tags": dict(tags),
        "recent": [{"tag": r.tag, "ended": r.ended, "seconds": r.seconds} for r in rows[:20]],
    }


@router.get("/sharing")
def shares(user=Depends(student), db=Depends(get_db)):
    parents = (
        db.query(User)
        .join(ParentStudentLink, User.id == ParentStudentLink.parent_id)
        .filter(ParentStudentLink.student_id == user.id)
        .distinct()
        .all()
    )
    return {
        "parents": [{"id": p.id, "name": p.display_name or p.email} for p in parents],
        "preview": weekly_student_summary(db, student_id=user.id),
    }


@router.delete("/sharing/{parent_id}", status_code=204)
def stop_sharing(parent_id: int, user=Depends(student), db=Depends(get_db)):
    db.query(ParentStudentLink).filter_by(student_id=user.id, parent_id=parent_id).delete()
    db.commit()


class PlanInput(BaseModel):
    minutes: int = Field(ge=1, le=7200)
    session_minutes: int = Field(30, ge=5, le=180)
    zone: str = Field("UTC", max_length=80)
    preview_id: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")


@router.post("/assignments/{assignment_id}/plan")
def plan(assignment_id: int, cmd: PlanInput, user=Depends(student), db=Depends(get_db)):
    from server.modules.schedule.dated import save_plan

    return save_plan(db, user.id, assignment_id, cmd)


class CalendarInput(BaseModel):
    calendar: str = Field(min_length=1, max_length=64)
    content: str = Field(max_length=262144)
    zone: str = Field("UTC", max_length=80)
    preview_id: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")


@router.post("/timetable")
def timetable(cmd: CalendarInput, user=Depends(student), db=Depends(get_db)):
    from server.modules.schedule.dated import import_calendar

    return import_calendar(db, user.id, cmd)


class ManualSession(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    date: CalendarDate
    start: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    end: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    weekly: bool = False
    zone: str = Field("UTC", max_length=80)


@router.post("/schedule", status_code=201)
def manual_session(cmd: ManualSession, user=Depends(student), db=Depends(get_db)):
    from server.modules.focus.sessions import lock_account
    from server.modules.schedule.dated import context

    lock_account(db, user.id)
    profile, zone = context(db, user.id, cmd.zone)
    if not cmd.title.strip() or cmd.start >= cmd.end or cmd.date < datetime.now(zone).date():
        raise HTTPException(422, "Choose a future date and a valid start and end.")
    rows = db.query(ScheduleBlock).filter(
        ScheduleBlock.profile_id == profile.id,
        ScheduleBlock.day_of_week == cmd.date.weekday(),
        ScheduleBlock.start_time < cmd.end,
        ScheduleBlock.end_time > cmd.start,
        ScheduleBlock.status == "planned",
    )
    if not cmd.weekly:
        rows = rows.filter(ScheduleBlock.starts_on.is_(None) | (ScheduleBlock.starts_on <= cmd.date))
        rows = rows.filter(ScheduleBlock.block_date.is_(None) | (ScheduleBlock.block_date == cmd.date))
    else:
        rows = rows.filter(ScheduleBlock.block_date.is_(None) | (ScheduleBlock.block_date >= cmd.date))
    if rows.first():
        raise HTTPException(409, "This time overlaps an existing block.")
    block = ScheduleBlock(
        profile_id=profile.id,
        day_of_week=cmd.date.weekday(),
        focus_zone=zone.key,
        starts_on=cmd.date if cmd.weekly else None,
        block_date=None if cmd.weekly else cmd.date,
        start_time=cmd.start,
        end_time=cmd.end,
        kind="study",
        title=cmd.title.strip(),
        subject=cmd.title.strip(),
        source="manual",
        flexibility="movable",
        priority="medium",
        status="planned",
    )
    db.add(block)
    db.commit()
    return {"id": block.id}
