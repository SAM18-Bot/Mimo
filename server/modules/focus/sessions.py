"""Account-scoped focus clocks. Only the server clock contributes recorded time."""

import time
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from server.db.models import FocusMember, FocusResult, FocusState, StudySession, User


def lock_account(db: Session, user_id: int):
    # A real write serializes clients on SQLite as well as PostgreSQL.
    db.execute(
        update(User).where(User.id == user_id).values(id=User.id),
        execution_options={"synchronize_session": False},
    )


def writable_state(db, user_id):
    lock_account(db, user_id)
    state = db.get(FocusState, user_id, populate_existing=True)
    if state is None:
        state = FocusState(user_id=user_id)
        db.add(state)
        db.flush()
    return state


def phases(timer):
    work = timer["minutes"] * 60
    if timer["mode"] == "stopwatch":
        return [("focus", 12 * 3600)]
    if timer["mode"] == "countdown":
        return [("focus", work)]
    steps = []
    for n in range(1, timer["rounds"] + 1):
        steps.append(("focus", work))
        if n < timer["rounds"]:
            long = n % 4 == 0
            steps.append(
                (
                    "long break" if long else "short break",
                    60 * (timer["long_break"] if long else timer["short_break"]),
                )
            )
    return steps


def clock(timer, now):
    steps = phases(timer)
    total = sum(length for _, length in steps)
    elapsed = min(
        total, timer["banked"] + (max(0, now - timer["since"]) if timer["since"] is not None else 0)
    )
    left = elapsed
    worked = 0
    for index, (phase, length) in enumerate(steps):
        used = min(left, length)
        if phase == "focus":
            worked += used
        if left < length:
            return dict(
                phase=phase,
                phase_index=index,
                remaining=length - left,
                elapsed=elapsed,
                worked=worked,
                total=total,
                finished=False,
            )
        left -= length
    return dict(
        phase="complete",
        phase_index=len(steps),
        remaining=0,
        elapsed=elapsed,
        worked=worked,
        total=total,
        finished=True,
    )


def finish(db, state, now):
    timer = state.timer
    reading = clock(timer, now)
    if reading["worked"]:
        end = now
        if reading["finished"] and timer["since"] is not None:
            end = timer["since"] + reading["total"] - timer["banked"]
        db.add(
            FocusResult(
                id=timer["id"],
                user_id=state.user_id,
                room_id=timer["room_id"],
                tag=timer["tag"],
                ended=end,
                seconds=reading["worked"],
            )
        )
        db.add(
            StudySession(
                user_id=state.user_id,
                subject=timer["tag"],
                duration_s=reading["worked"],
                source="focus",
                started_at=datetime.fromtimestamp(timer["started"], timezone.utc).replace(tzinfo=None),
                ended_at=datetime.fromtimestamp(end, timezone.utc).replace(tzinfo=None),
            )
        )
    state.due_at = None
    state.timer = None
    state.revision += 1


def present(state, now):
    timer = state.timer if state else None
    return {
        "server_now": now,
        "revision": state.revision if state else 0,
        "timer": {**timer, **clock(timer, now)} if timer else None,
    }


def read_timer(db, uid):
    now = int(time.time())
    state = db.get(FocusState, uid)
    if state and state.due_at is not None and state.due_at <= now:
        state = writable_state(db, uid)
        message = None
        if state.timer and state.due_at is not None and state.due_at <= now:
            reading = clock(state.timer, now)
            if reading["finished"]:
                finish(db, state, now)
                message = "Focus session complete. Your study time has been saved."
            else:
                state.due_at = now + reading["remaining"]
                message = (
                    "Your next focus round has started."
                    if reading["phase"] == "focus"
                    else f"Time for your {reading['phase']}."
                )
        db.commit()
        if message:
            from server.api.websocket import push_event

            push_event({"type": "focus_phase", "user_id": uid, "message": message})
    return present(state, now)


def control(db, uid, command):
    now = int(time.time())
    state = writable_state(db, uid)
    if state.timer and clock(state.timer, now)["finished"]:
        finish(db, state, now)
        db.commit()
        raise HTTPException(409, "The session has finished. Refresh the timer.")
    if state.revision != command.revision:
        raise HTTPException(409, "The timer changed on another device. Refresh the timer.")
    timer = dict(state.timer or {})
    if command.action == "start":
        if timer:
            raise HTTPException(409, "Finish your current session first.")
        if command.room_id and not db.get(FocusMember, (command.room_id, uid)):
            raise HTTPException(403, "Join this room first.")
        timer = {
            k: getattr(command, k)
            for k in ("mode", "minutes", "rounds", "short_break", "long_break", "room_id", "strict")
        }
        if sum(length for _, length in phases(timer)) > 12 * 3600:
            raise HTTPException(422, "A session can span up to twelve hours.")
        timer.update(id=str(uuid4()), tag=command.tag.strip() or "Study", since=now, started=now, banked=0)
        timer["strict_until"] = (
            now + (command.minutes * 60 if command.mode == "stopwatch" else sum(n for _, n in phases(timer)))
            if command.strict
            else 0
        )
    else:
        if not timer:
            raise HTTPException(409, "There is no active session.")
        if command.action in {"pause", "finish"} and now < timer["strict_until"]:
            raise HTTPException(423, "This strict session stays active until its commitment ends.")
        if command.action == "finish":
            finish(db, state, now)
            db.commit()
            return present(state, now)
        if command.action == "pause" and timer["since"] is not None:
            timer.update(banked=clock(timer, now)["elapsed"], since=None)
        elif command.action == "resume" and timer["since"] is None:
            timer["since"] = now
        else:
            raise HTTPException(409, "The timer is already in that state.")
    state.due_at = now + clock(timer, now)["remaining"] if timer["since"] is not None else None
    state.timer = timer
    state.revision += 1
    db.commit()
    return present(state, now)


def settle_due():
    from server.db.database import get_db_ctx

    with get_db_ctx() as db:
        ids = (
            db.query(FocusState.user_id)
            .filter(FocusState.due_at <= int(time.time()))
            .order_by(FocusState.due_at)
            .limit(500)
            .all()
        )
    for (uid,) in ids:
        with get_db_ctx() as db:
            read_timer(db, uid)
