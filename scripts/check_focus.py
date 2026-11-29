"""Exercise the shared focus flows in independent browser clients at phone and desktop sizes."""

import os
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright


def check_focus(browser, origin, width):
    context = browser.new_context(viewport={"width": width, "height": 860}, reduced_motion="reduce")
    try:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        account = context.request.post(
            origin + "/auth/register",
            data={
                "email": f"focus-{secrets.token_hex(8)}@example.org",
                "password": secrets.token_urlsafe(24),
            },
        )
        assert account.ok, account.status
        token = account.json()["access_token"]
        headers = {"Authorization": "Bearer " + token}

        def post(path, data):
            response = context.request.post(origin + path, headers=headers, data=data)
            assert response.ok, (path, response.status)
            return response.json()

        post(
            "/schedule/onboarding",
            {"timezone": "UTC", "school_days": [], "study_goal_minutes": 25, "session_minutes": 25},
        )
        tomorrow = date.today() + timedelta(days=2)
        post(
            "/assignments",
            {"title": "Physics review", "due_date": tomorrow.isoformat(), "priority": "medium"},
        )
        page.goto(origin)
        page.evaluate("token=>localStorage.setItem('mimo_token',token)", token)
        page.reload()
        page.locator("#timer-start-btn").click()
        expect(page.locator("#timer-start-btn")).to_have_text("Pause Focus")
        companion = context.new_page()
        companion.goto(origin + "/focus")
        expect(companion.locator("#run")).to_have_text("Pause")
        companion.locator("#run").click()
        expect(page.locator("#timer-start-btn")).to_have_text("Resume Focus", timeout=12000)
        companion.locator("#finish").click()
        expect(companion.locator("#finish")).to_be_hidden()

        def go(name):
            companion.locator(f'[data-tab="{name}"]').click()
            expect(companion.locator("#" + name)).to_have_attribute("aria-busy", "false")
            assert companion.evaluate("document.documentElement.scrollWidth") <= width + 1

        go("rooms")
        companion.locator("#nickname").fill("Mimo student")
        companion.locator("#profile-form button").click()
        expect(companion.locator("#message")).to_have_text("Study profile saved.")
        companion.locator("#room-name").fill("Physics club")
        companion.locator("#room-form button").click()
        expect(companion.locator("#memberships")).to_contain_text("Physics club")
        go("plan")
        companion.locator("#task-form button").first.click()
        expect(companion.locator("#slots")).to_contain_text("0 min still need a slot")
        companion.locator("#save-plan").click()
        expect(companion.locator("#message")).to_have_text("Study sessions saved.")
        day = tomorrow.strftime("%Y%m%d")
        ics = "\r\n".join(
            [
                "BEGIN:VCALENDAR",
                "VERSION:2.0",
                "PRODID:-//Mimo QA//EN",
                "BEGIN:VEVENT",
                "UID:ui-lecture",
                "DTSTART:" + day + "T130000Z",
                "DTEND:" + day + "T140000Z",
                "SUMMARY:Physics lecture",
                "END:VEVENT",
                "END:VCALENDAR",
            ]
        )
        companion.locator("#file").set_input_files(
            {"name": "school.ics", "mimeType": "text/calendar", "buffer": ics.encode()}
        )
        companion.locator("#calendar-form button").first.click()
        expect(companion.locator("#import-preview")).to_contain_text("Physics lecture")
        companion.locator("#save-import").click()
        expect(companion.locator("#message")).to_have_text("Timetable updated.")
        go("guard")
        companion.locator("#blocked").fill("games.example")
        companion.get_by_role("button", name="Save limits").click()
        expect(companion.locator("#message")).to_have_text("Limits saved.")
        companion.locator("#pair").click()
        expect(companion.locator("#pair-output")).not_to_be_empty()
        go("sharing")
        expect(companion.locator("#parents")).to_contain_text("No parent")
        go("progress")
        expect(companion.locator("#streak")).to_contain_text("study streak")
        assert not errors, errors
        print(f"Shared timer, rooms, planner, import, limits, progress and sharing passed at {width}px")
    finally:
        context.close()


def check_extension(pw, origin):
    extension = Path(__file__).resolve().parents[1] / "browser"
    with TemporaryDirectory() as folder:
        context = pw.chromium.launch_persistent_context(
            folder,
            channel="chromium",
            executable_path=os.getenv("MIMO_CHROME_EXECUTABLE"),
            ignore_default_args=["--disable-extensions"],
            args=["--enable-unsafe-extension-debugging"],
        )
        try:
            session = context.browser.new_browser_cdp_session()
            loaded = session.send("Extensions.loadUnpacked", {"path": str(extension)})
            options = context.new_page()
            options.goto("chrome-extension://" + loaded["id"] + "/options.html")
            worker = next(iter(context.service_workers), None) or context.wait_for_event("serviceworker")
            credentials = context.request.post(
                origin + "/auth/register",
                data={
                    "email": f"ext-{secrets.token_hex(8)}@example.org",
                    "password": secrets.token_urlsafe(24),
                },
            ).json()
            headers = {"Authorization": "Bearer " + credentials["access_token"]}
            key = context.request.post(origin + "/focus/browser-key", headers=headers).json()["key"]
            configured = context.request.put(
                origin + "/focus/policy",
                headers=headers,
                data={
                    "revision": 0,
                    "blocked_sites": ["distraction.example"],
                    "youtube_study": True,
                    "study_channels": ["@math"],
                },
            ).json()
            assert configured["revision"] == 1
            started = context.request.post(
                origin + "/focus/timer", headers=headers, data={"revision": 0, "action": "start"}
            )
            assert started.ok
            policy = context.request.get(
                origin + "/focus/browser-policy", headers={"X-Mimo-Guard": key}
            ).json()
            worker.evaluate(
                "([origin,key,value])=>chrome.storage.local.set({origin,key,saved:{value,received:Date.now()}})",
                [origin, key, policy],
            )
            context.route(
                "http://*.example/**",
                lambda route: route.fulfill(body="<title>Sample page</title>", content_type="text/html"),
            )
            page = context.new_page()
            page.goto("http://school.example/")
            expect(page).to_have_title("Sample page")
            page.goto("http://distraction.example/")
            expect(page.get_by_role("heading", name="Focus limit reached")).to_be_visible()
            expect(page.locator("#reason")).to_contain_text("block list")
            lecture = "https://www.youtube.com/watch?v=abcdefghijk"
            context.route(
                lecture,
                lambda route: route.fulfill(
                    content_type="text/html",
                    body='<title>Study lecture</title><ytd-watch-flexy video-id="abcdefghijk"><div id="owner"><a href="/@Math">Math</a></div></ytd-watch-flexy>',
                ),
            )
            page.goto(lecture)
            expect(page).to_have_title("Study lecture")
            authors = worker.evaluate(
                """async url=>{
                const [tab]=await chrome.tabs.query({url});
                return chrome.tabs.sendMessage(tab.id,{type:'study-video-author',video:'abcdefghijk'},{frameId:0});
            }""",
                lecture,
            )
            assert "@Math" in authors
            print(
                "Installed Chromium extension allowed a study page, blocked a listed domain and read the fixture lecture's public author."
            )
        finally:
            context.close()


if __name__ == "__main__":
    origin = sys.argv[1].rstrip("/")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MIMO_CHROME_EXECUTABLE"))
        try:
            for width in (360, 1440):
                check_focus(browser, origin, width)
        finally:
            browser.close()
        if "--ui-only" not in sys.argv[2:]:
            check_extension(pw, origin)
