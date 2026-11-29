"""
main.py — Entry point for the AI Accountability System.

Startup sequence:
  1. Init database (create tables)
  2. Mount static files (dashboard)
  3. Register all API routers (including new voice + study routes)
  4. Start WebSocket drain loop (asyncio)
  5. Start background threads (screen tracker, CV, voice)
  6. Start APScheduler (reminders, EOD report)

Run:
  uvicorn main:app --reload --host 0.0.0.0 --port 8000
  Then open http://localhost:8000 for the live dashboard.
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

# ── logging ───────────────────────────────────────────────────────────────
logging.basicConfig(
    level  = logging.INFO,
    format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger(__name__)

# ── DB init ───────────────────────────────────────────────────────────────
from server.config import WEB_DIR
from server.db.database import init_db
import time
from sqlalchemy.exc import OperationalError

def safe_init_db():
    max_retries = 10
    for i in range(max_retries):
        try:
            init_db()
            log.info("Database initialized successfully.")
            break
        except OperationalError as e:
            if i == max_retries - 1:
                log.error(f"Failed to initialize database: {e}")
                raise e
            log.warning(f"Database not ready, retrying in 2s... ({e})")
            time.sleep(2)

safe_init_db()

# ── WebSocket ──────────────────────────────────────────────────────────────
from server.api.websocket import drain_event_bus, manager, push_event


def _speak(text: str):
    try:
        from server.modules.voice.speaker import speak
        speak(text)
    except Exception:
        print(f"[TTS] {text}")


# ── lifespan ──────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("=" * 60)
    log.info("  AI Accountability System starting...")
    log.info("=" * 60)

    drain_task = asyncio.create_task(drain_event_bus())

    from server.schedulers.background_tasks import start_all
    start_all(speak_fn=_speak, broadcast_fn=push_event)

    from server.schedulers.daily_trigger import start_scheduler
    start_scheduler(speak_fn=_speak, broadcast_fn=push_event)

    log.info("Dashboard  → http://localhost:8000")
    log.info("Settings   → http://localhost:8000/settings")
    log.info("API docs   → http://localhost:8000/docs")
    log.info("File tree  → http://localhost:8000/static/file_tree.html")

    yield

    log.info("Shutting down...")
    drain_task.cancel()

    from server.schedulers.background_tasks import stop_all
    stop_all()

    from server.schedulers.daily_trigger import stop_scheduler
    stop_scheduler()

    log.info("Shutdown complete.")


# ── app ───────────────────────────────────────────────────────────────────
app = FastAPI(
    title       = "Mimo — AI Accountability System",
    description = "Behavior-aware AI productivity coach for students.",
    version     = "2.0.0",
    lifespan    = lifespan,
)

app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

# ── API routers ───────────────────────────────────────────────────────────
from server.api.routes_assignments import router as assignments_router
from server.api.routes_auth import router as auth_router  # NEW
from server.api.routes_cv import router as cv_router
from server.api.routes_monitoring import router as monitoring_router  # NEW
from server.api.routes_onboarding import router as onboarding_router  # NEW
from server.api.routes_reports import router as reports_router
from server.api.routes_schedule import router as schedule_router  # NEW
from server.api.routes_screen import router as screen_router
from server.api.routes_settings import router as settings_router  # NEW
from server.api.routes_sync import router as sync_router  # NEW
from server.api.routes_todo import router as todo_router
from server.api.routes_voice import router as voice_router  # NEW
from server.modules.ai_layer.study_advisor import router as study_router  # NEW

from server.api.routes_focus import router as focus_router

app.include_router(focus_router)
app.include_router(assignments_router)
app.include_router(screen_router)
app.include_router(reports_router)
app.include_router(cv_router)
app.include_router(voice_router)
app.include_router(study_router)
app.include_router(settings_router)
app.include_router(monitoring_router)
app.include_router(schedule_router)
app.include_router(todo_router)
app.include_router(auth_router)
app.include_router(sync_router)
app.include_router(onboarding_router)

# ── WebSocket ─────────────────────────────────────────────────────────────
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    token = None
    authorization = ws.headers.get("Authorization", "")
    scheme, _, bearer = authorization.partition(" ")
    protocols = ws.scope.get("subprotocols", [])
    browser_protocol = "mimo.auth" if len(protocols) == 2 and protocols[0] == "mimo.auth" else None
    if authorization:
        token = bearer.strip() if scheme.lower() == "bearer" else None
    elif browser_protocol:
        token = protocols[1]
    if not token:
        await ws.close(code=1008, reason="Missing token")
        return

    from server.api.routes_auth import user_for_token
    from server.db.database import get_db_ctx
    from server.modules.auth.security import decode_access_token

    try:
        with get_db_ctx() as db:
            user_id = user_for_token(token, db).id
        expires_at = int(decode_access_token(token)["exp"])
    except (HTTPException, KeyError, TypeError, ValueError):
        await ws.close(code=1008, reason="Invalid token")
        return

    await manager.connect(ws, user_id=user_id, subprotocol=browser_protocol, token=token)
    try:
        from server.modules.assignments.manager import get_upcoming
        from server.modules.behavior_engine.aggregator import get_daily_stats

        with get_db_ctx() as db:
            stats = get_daily_stats(db, user_id=user_id)
            tasks = get_upcoming(db, user_id=user_id, days=7)

            task_dicts = [
                {"id": a.id, "title": a.title, "due_date": str(a.due_date), "due_time": a.due_time,
                 "priority": a.priority, "status": a.status, "subject": a.subject}
                for a in tasks
            ]

        await ws.send_json({"type": "stats_update", "stats": stats}, mode="text")
        await ws.send_json({"type": "tasks_list", "tasks": task_dicts})

        while True:
            await asyncio.wait_for(ws.receive_text(), timeout=max(0, expires_at - time.time()))

    except asyncio.TimeoutError:
        manager.disconnect(ws, user_id=user_id)
        await ws.close(code=1008, reason="Session expired")
    except WebSocketDisconnect:
        manager.disconnect(ws, user_id=user_id)
    except Exception as e:
        log.error("WebSocket error: %s", e)
        manager.disconnect(ws, user_id=user_id)
        try:
            await ws.close(code=1011)
        except Exception:
            pass


# ── pages ─────────────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return FileResponse(WEB_DIR / "dashboard.html")


@app.get("/focus", response_class=HTMLResponse)
def focus_page():
    return FileResponse(WEB_DIR / "focus" / "index.html")


@app.get("/schedule", response_class=HTMLResponse)
async def schedule_page():
    return FileResponse(WEB_DIR / "schedule.html")


@app.get("/parents", response_class=HTMLResponse)
async def parent_portal():
    return FileResponse(WEB_DIR / "parent_portal.html")


# ── health ────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    import os

    from server.schedulers.background_tasks import roast_engine, screen_tracker, stream_client
    return {
        "status":          "ok",
        "version":         "2.0.0",
        "screen_tracker":  screen_tracker is not None,
        "esp32_connected": stream_client.connected if stream_client else False,
        "roast_engine":    roast_engine is not None,
        "ws_clients":      manager.client_count,
        "no_hardware":     os.getenv("NO_HARDWARE", "1") == "1",
        "no_voice":        os.getenv("NO_VOICE", "1") == "1",
    }
