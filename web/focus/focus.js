"use strict";
(() => {
  const el = (id) => document.getElementById(id);
  const tabs = ["session", "plan", "rooms", "guard", "progress", "sharing"];
  let token = null,
    started = false,
    tab = "session",
    policy = null,
    plan = null,
    imported = null;
  let chosenRoom = "",
    joined = [],
    activeAudio = null,
    lastPhase = "",
    lastCompletion = "",
    immersive = false;
  let nativeCalendar = null;
  let readInProgress = false,
    phaseRefresh = false;
  const live = new MimoClock(request);
  function message(value) {
    el("message").textContent = value;
    el("message").hidden = !value;
  }
  function act(fn) {
    return async (event) => {
      event?.preventDefault();
      try {
        await fn(event);
      } catch (e) {
        message(e.message);
      }
    };
  }
  async function request(path, method = "GET", body) {
    const key = token || localStorage.getItem("mimo_token");
    if (!key) throw Error("Sign in to your Mimo student account to use Focus.");
    const r = await fetch(path, {
      method,
      redirect: "error",
      cache: "no-store",
      headers: {
        Authorization: "Bearer " + key,
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!r.ok) {
      const problem = await r.json().catch(() => ({}));
      const detail = Array.isArray(problem.detail)
        ? problem.detail.map((d) => d.msg).join(" · ")
        : problem.detail;
      if (r.status === 404 && path === "/focus/timer")
        throw Error(
          "This server needs the Mimo Focus update. Your existing Mimo tools are available from the dashboard.",
        );
      throw Error(
        typeof detail === "string"
          ? detail
          : "Request failed (" + r.status + ").",
      );
    }
    return r.status === 204 ? null : r.json();
  }
  function node(tag, value) {
    const n = document.createElement(tag);
    if (value !== undefined) n.textContent = value;
    return n;
  }
  function option(value, label) {
    const o = node("option", label);
    o.value = value;
    return o;
  }
  function row(list, label) {
    const r = node("div", label);
    list.append(r);
    return r;
  }
  function button(container, label, fn) {
    const b = node("button", label);
    b.type = "button";
    b.onclick = act(fn);
    container.append(b);
    return b;
  }
  function list(id, values, empty) {
    const n = el(id);
    n.replaceChildren();
    for (const value of values) row(n, value);
    if (!values.length) row(n, empty);
  }
  const number = (id) => Number(el(id).value);
  const zone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  const dateValue = (d) =>
    [
      d.getFullYear(),
      String(d.getMonth() + 1).padStart(2, "0"),
      String(d.getDate()).padStart(2, "0"),
    ].join("-");
  const duration = (seconds) => {
    const m = Math.floor(seconds / 60);
    return m >= 60 ? Math.floor(m / 60) + "h " + (m % 60) + "m" : m + " min";
  };
  const digits = (s) =>
    Math.floor(s / 60)
      .toString()
      .padStart(2, "0") +
    ":" +
    Math.floor(s % 60)
      .toString()
      .padStart(2, "0");
  const lines = (id) =>
    el(id)
      .value.split(/[\n,]+/)
      .map((v) => v.trim())
      .filter(Boolean);
  function modeFields() {
    document
      .querySelectorAll(".cycle")
      .forEach((n) => (n.hidden = el("mode").value !== "pomodoro"));
  }
  function alertPhase(text) {
    message(text);
    if (
      window.pywebview?.api &&
      localStorage.getItem("mimo_focus_alerts") === "yes"
    )
      window.pywebview.api.show_notification("Mimo Focus", text);
    else if (
      "Notification" in window &&
      Notification.permission === "granted"
    ) {
      try {
        new Notification("Mimo Focus", { body: text, tag: "mimo-focus" });
      } catch {}
    }
    if (activeAudio) {
      const osc = activeAudio.createOscillator(),
        gain = activeAudio.createGain();
      gain.gain.setValueAtTime(0.1, activeAudio.currentTime);
      gain.gain.exponentialRampToValueAtTime(
        0.001,
        activeAudio.currentTime + 0.35,
      );
      osc.connect(gain).connect(activeAudio.destination);
      osc.frequency.value = 660;
      osc.start();
      osc.stop(activeAudio.currentTime + 0.36);
    }
  }
  async function sound() {
    if (activeAudio) {
      await activeAudio.close();
      activeAudio = null;
    }
    const type = el("sound").value;
    if (type === "off") return;
    const ctx = new AudioContext();
    activeAudio = ctx;
    await ctx.resume();
    const master = ctx.createGain();
    master.gain.value = 0.12;
    master.connect(ctx.destination);
    if (type === "chords") {
      [130.81, 196, 246.94, 329.63].forEach((freq, i) => {
        const o = ctx.createOscillator(),
          g = ctx.createGain();
        o.type = "sine";
        o.frequency.value = freq;
        g.gain.value = 0.16;
        o.connect(g).connect(master);
        o.start(ctx.currentTime + 0.1 * i);
      });
    } else {
      const buffer = ctx.createBuffer(1, ctx.sampleRate * 4, ctx.sampleRate),
        data = buffer.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
      const source = ctx.createBufferSource(),
        filter = ctx.createBiquadFilter();
      source.buffer = buffer;
      source.loop = true;
      filter.type = "lowpass";
      filter.frequency.value = type === "rain" ? 4200 : 850;
      source.connect(filter).connect(master);
      source.start();
      if (type === "waves") {
        const lfo = ctx.createOscillator(),
          g = ctx.createGain();
        lfo.frequency.value = 0.11;
        g.gain.value = 0.06;
        lfo.connect(g).connect(master.gain);
        lfo.start();
      }
    }
  }
  function drawClock() {
    const t = live.snapshot(),
      paused = t?.since === null;
    el("digits").textContent = digits(
      t
        ? t.mode === "stopwatch"
          ? t.elapsed
          : t.remaining
        : el("mode").value === "stopwatch"
          ? 0
          : number("minutes") * 60,
    );
    el("phase").textContent = t
      ? paused
        ? "Paused"
        : t.phase === "focus"
          ? "Focus"
          : t.phase
      : "Ready to focus";
    el("clock-progress").value = t ? t.elapsed / t.total : 0;
    el("clock-detail").textContent = t
      ? t.tag +
        " · " +
        (t.mode === "pomodoro"
          ? "Round " + (Math.floor(t.phase_index / 2) + 1) + " of " + t.rounds
          : t.mode) +
        (t.strict ? " · Strict" : "")
      : "";
    el("run").textContent = t ? (paused ? "Resume" : "Pause") : "Start session";
    const locked =
      t &&
      t.strict_until >
        live.state.server_now + (performance.now() - live.received) / 1000;
    el("run").disabled = Boolean(locked);
    el("finish").hidden = !t;
    el("finish").disabled = Boolean(locked);
    el("session-form")
      .querySelectorAll("input,select")
      .forEach((n) => (n.disabled = Boolean(t)));
    if (t && t.remaining === 0 && !paused && !phaseRefresh) {
      phaseRefresh = true;
      refreshTimer()
        .catch(() => {})
        .finally(() => setTimeout(() => (phaseRefresh = false), 1500));
    }
  }
  async function refreshTimer() {
    if (readInProgress) return;
    readInProgress = true;
    try {
      const before = live.state?.timer;
      await live.read();
      const t = live.state.timer;
      const phase = t ? t.id + "-" + t.phase_index : "";
      if (t && before && t.id === before.id && lastPhase && phase !== lastPhase)
        alertPhase(
          t.phase === "focus"
            ? "Your next focus round has started."
            : "Time for your " + t.phase + ".",
        );
      if (before && !t && lastCompletion !== before.id) {
        lastCompletion = before.id;
        alertPhase("Session finished. Your focus time is in Progress.");
      }
      lastPhase = phase;
      if (t) {
        el("tag").value = t.tag;
        el("mode").value = t.mode;
        el("minutes").value = t.minutes;
        el("rounds").value = t.rounds;
        el("short").value = t.short_break;
        el("long").value = t.long_break;
        el("strict").checked = t.strict;
        modeFields();
      }
      drawClock();
    } finally {
      readInProgress = false;
    }
  }
  async function setImmersive(on) {
    immersive = on;
    document.body.classList.toggle("minimal", on);
    el("immersive").textContent = on
      ? "Show controls"
      : "Distraction-free view";
    if (token) {
      location.href = "mimo-focus://" + (on ? "immersive" : "controls");
      return;
    }
    if (on && document.fullscreenEnabled)
      await document.documentElement.requestFullscreen().catch(() => {});
    else if (document.fullscreenElement) await document.exitFullscreen();
  }
  window.mimoShowControls = () => setImmersive(false);
  async function changeTimer(action) {
    try {
      await live.change(
        action,
        action === "start"
          ? {
              mode: el("mode").value,
              minutes: number("minutes"),
              rounds: number("rounds"),
              short_break: number("short"),
              long_break: number("long"),
              tag: el("tag").value,
              strict: el("strict").checked,
              room_id: el("timer-room").value || null,
            }
          : {},
      );
      lastPhase = live.state.timer
        ? live.state.timer.id + "-" + live.state.timer.phase_index
        : "";
      if (action === "start" && live.state.timer?.strict)
        await setImmersive(true);
      if (action === "finish" && immersive) await setImmersive(false);
      drawClock();
      message(action === "finish" ? "Session saved." : "");
    } catch (e) {
      await refreshTimer().catch(() => {});
      throw e;
    }
  }
  async function rooms(render = true) {
    const c = await request("/focus/community");
    joined = c.rooms;
    const selected = el("timer-room").value;
    el("timer-room").replaceChildren(
      option("", "Solo"),
      ...joined.map((r) => option(r.id, r.name)),
    );
    el("timer-room").value = live.state?.timer?.room_id || selected || "";
    if (!render) return;
    el("nickname").value = c.alias || "";
    el("rank-opt").checked = c.share_rank;
    const own = el("memberships"),
      pub = el("public-rooms");
    own.replaceChildren();
    pub.replaceChildren();
    if (!joined.length) row(own, "No rooms joined yet.");
    for (const r of joined) {
      const d = row(own, r.name + " · Invite " + r.invite + " ");
      button(d, "View", async () => {
        chosenRoom = r.id;
        await roomDetail();
      });
      button(d, "Focus here", async () => {
        await open("session");
        el("timer-room").value = r.id;
      });
      button(d, "Leave", async () => {
        await request("/focus/rooms/" + r.id + "/membership", "DELETE");
        if (chosenRoom === r.id) chosenRoom = "";
        await rooms();
      });
    }
    if (!c.public_rooms.length) row(pub, "No public rooms available.");
    for (const r of c.public_rooms)
      button(row(pub, r.name + " "), "Join", async () => {
        await request("/focus/rooms/join", "POST", { code: r.id });
        chosenRoom = r.id;
        await rooms();
      });
    list(
      "global",
      c.global.map(
        (r, i) => i + 1 + ". " + r.name + " · " + duration(r.seconds),
      ),
      "Completed sessions from students who opt in appear here.",
    );
    await roomDetail();
  }
  async function roomDetail() {
    const room = joined.find((r) => r.id === chosenRoom);
    el("room-label").textContent = room?.name || "Room activity";
    if (!room) {
      el("room-detail").textContent = "Select a room to see who is studying.";
      return;
    }
    const d = await request("/focus/rooms/" + room.id);
    list(
      "room-detail",
      [
        ...d.members.map((m) => m.name + " · " + m.phase),
        ...d.ranking.map(
          (m, i) =>
            i + 1 + ". " + m.name + " · " + duration(m.seconds) + " this week",
        ),
      ],
      "No members.",
    );
  }
  async function week() {
    const blocks = await request(
      "/schedule/weekly?week=" + encodeURIComponent(el("week").value),
    );
    const names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
    list(
      "week-list",
      blocks.map(
        (b) =>
          (b.block_date || names[b.day_of_week]) +
          " · " +
          b.start_time +
          "–" +
          b.end_time +
          " · " +
          b.title,
      ),
      "Set up your weekly schedule to add sessions.",
    );
  }
  async function planner() {
    const tasks = await request("/assignments");
    el("task").replaceChildren(
      ...tasks
        .filter((t) => t.status !== "done")
        .map((t) => option(t.id, t.title + " · " + t.due_date)),
    );
    if (!el("task").options.length)
      el("task").append(
        option("", "Add an assignment in your dashboard first."),
      );
    await week();
  }
  async function previewPlan(save) {
    if (!el("task").value) throw Error("Add an assignment first.");
    const body = {
      minutes: number("estimate"),
      session_minutes: number("chunk"),
      zone: zone(),
      preview_id: save ? plan?.preview_id : null,
    };
    if (save && !body.preview_id)
      throw Error("Preview the available slots first.");
    const d = await request(
      "/focus/assignments/" + el("task").value + "/plan",
      "POST",
      body,
    );
    plan = d;
    list(
      "slots",
      [
        d.reserved +
          " min already scheduled · " +
          d.shortfall +
          " min still need a slot",
        ...d.slots.map((s) => s.date + " · " + s.start + "–" + s.end),
      ],
      "No slots",
    );
    el("save-plan").hidden = save || !d.slots.length;
    if (save) {
      message("Study sessions saved.");
      await week();
    }
  }
  async function timetable(save) {
    const f = el("file").files[0];
    if (!nativeCalendar && (!f || f.size > 262144))
      throw Error("Choose an .ics file up to 256 KB.");
    const body = {
      content: nativeCalendar ?? (await f.text()),
      calendar: el("calendar-name").value,
      zone: zone(),
      preview_id: save ? imported?.preview_id : null,
    };
    if (save && !body.preview_id) throw Error("Preview the timetable first.");
    const d = await request("/focus/timetable", "POST", body);
    imported = d;
    list(
      "import-preview",
      [
        d.entries.length +
          " entries · " +
          d.removed +
          " removed from this calendar",
        ...d.entries.map(
          (e) =>
            e.action +
            " · " +
            e.date +
            " " +
            e.start +
            "–" +
            e.end +
            " · " +
            e.title +
            (e.conflict ? " (overlaps an existing block)" : ""),
        ),
      ],
      "No entries.",
    );
    el("import-preview").classList.add("scroll");
    el("save-import").hidden = save;
    if (save) {
      message("Timetable updated.");
      await week();
    }
  }
  function addRule(rule = {}) {
    const box = node("div");
    box.className = "rule";
    function field(label, type, value) {
      const l = node("label", label),
        i = node("input");
      i.type = type;
      if (type === "checkbox") {
        l.className = "check";
        i.checked = Boolean(value);
      } else {
        i.value = value;
        i.required = true;
      }
      l.append(i);
      box.append(l);
      return i;
    }
    const app = field("App identifier", "text", rule.app || "");
    app.maxLength = 160;
    app.setAttribute("list", "app-suggestions");
    const minutes = field("Daily minutes", "number", rule.minutes ?? 15);
    minutes.min = 0;
    minutes.max = 1440;
    button(box, "Remove", () => box.remove());
    field("Block during focus", "checkbox", rule.during_focus);
    el("app-rules").append(box);
  }
  function suggestApps(entries) {
    const suggestions = el("app-suggestions");
    suggestions.replaceChildren(
      ...entries.map(([value, label]) => option(value, label)),
    );
  }
  async function guards() {
    if (!token)
      request("/screen/breakdown")
        .then((data) => {
          const apps = [
            ...new Set(
              [...data.top_distracting, ...data.top_productive].map(
                (entry) => entry.app,
              ),
            ),
          ];
          suggestApps(
            apps
              .filter((a) => /^[a-z0-9_.-]{1,160}$/i.test(a))
              .map((a) => [a, a]),
          );
        })
        .catch(() => {});
    policy = await request("/focus/policy");
    const p = policy.policy;
    el("app-rules").replaceChildren();
    p.apps.forEach(addRule);
    for (const [id, key] of [
      ["allowed", "study_sites"],
      ["blocked", "blocked_sites"],
      ["channels", "study_channels"],
    ])
      el(id).value = p[key].join("\n");
    for (const [id, key] of [
      ["browser-study", "browser_study"],
      ["youtube-study", "youtube_study"],
      ["adult", "adult_filter"],
      ["feeds", "short_feeds"],
      ["windows", "multiwindow"],
    ])
      el(id).checked = p[key];
    const locked = policy.locked_until > policy.server_now;
    el("guard-fields").disabled = locked;
    el("lock-status").textContent = locked
      ? "Locked until " + new Date(policy.locked_until * 1000).toLocaleString()
      : "Limits are editable.";
    el("server-address").textContent = location.origin;
  }
  async function saveGuard() {
    const apps = [...el("app-rules").children].map((d) => {
      const [a, m, f] = d.querySelectorAll("input");
      return {
        app: a.value.trim(),
        minutes: Number(m.value),
        during_focus: f.checked,
      };
    });
    await request("/focus/policy", "PUT", {
      revision: policy.revision,
      apps,
      study_sites: lines("allowed"),
      blocked_sites: lines("blocked"),
      study_channels: lines("channels"),
      browser_study: el("browser-study").checked,
      youtube_study: el("youtube-study").checked,
      adult_filter: el("adult").checked,
      short_feeds: el("feeds").checked,
      multiwindow: el("windows").checked,
      lock_minutes: number("lock"),
    });
    el("lock").value = 0;
    await guards();
    message("Limits saved.");
  }
  async function progress() {
    const d = await request("/focus/progress");
    el("week-time").textContent = duration(d.week_seconds);
    el("streak").textContent = d.streak + "-day study streak";
    list(
      "tags",
      Object.entries(d.tags).map(([tag, s]) => tag + " · " + duration(s)),
      "Finish a session to see time by tag.",
    );
    list(
      "history",
      d.recent.map(
        (r) =>
          new Date(r.ended * 1000).toLocaleString() +
          " · " +
          r.tag +
          " · " +
          duration(r.seconds),
      ),
      "No completed sessions yet.",
    );
    el("companion").textContent = d.streak
      ? "You have studied " +
        d.streak +
        " day" +
        (d.streak === 1 ? "" : "s") +
        " in a row."
      : "Choose one assignment for your next session.";
  }
  async function sharing() {
    const d = await request("/focus/sharing"),
      parents = el("parents");
    parents.replaceChildren();
    if (!d.parents.length) row(parents, "No parent currently has access.");
    for (const p of d.parents) {
      const r = row(parents, p.name + " ");
      button(r, "Stop sharing", async () => {
        await request("/focus/sharing/" + p.id, "DELETE");
        await sharing();
        message("Parent access removed.");
      });
    }
    const s = d.preview;
    list(
      "summary",
      [
        "Average focus score · " + s.avg_focus_score,
        ...s.summaries.map(
          (r) =>
            r.date +
            " · score " +
            r.focus_score +
            " · productive " +
            r.productive_min +
            "m · distracted " +
            r.distracting_min +
            "m · assignments " +
            r.assignments_done +
            " done / " +
            r.assignments_due +
            " due",
        ),
      ],
      "No shared summary yet.",
    );
  }
  let navigation = 0;
  async function open(name) {
    const current = ++navigation;
    const selected = tabs.includes(name) ? name : "session";
    tab = selected;
    const section = el(selected);
    section.inert = true;
    section.setAttribute("aria-busy", "true");
    tabs.forEach((t) => (el(t).hidden = t !== tab));
    document
      .querySelectorAll("[data-tab]")
      .forEach((b) =>
        b.setAttribute(
          "aria-current",
          b.dataset.tab === tab ? "page" : "false",
        ),
      );
    message("");
    try {
      switch (selected) {
        case "session":
          await refreshTimer();
          await rooms(false);
          break;
        case "rooms":
          await rooms();
          break;
        case "plan":
          await planner();
          break;
        case "guard":
          await guards();
          break;
        case "progress":
          await progress();
          break;
        case "sharing":
          await sharing();
          break;
      }
    } finally {
      if (current === navigation) {
        section.inert = false;
        section.setAttribute("aria-busy", "false");
      }
    }
  }
  async function boot(nativeToken) {
    if (nativeToken) {
      token = nativeToken;
      el("home").hidden = true;
    }
    if (started) {
      await open(tab);
      return;
    }
    started = true;
    el("week").value = el("manual-date").value = dateValue(new Date());
    document.querySelectorAll("[data-tab]").forEach(
      (b) =>
        (b.onclick = act(() => {
          location.hash = b.dataset.tab;
          return open(b.dataset.tab);
        })),
    );
    window.addEventListener(
      "hashchange",
      act(() => {
        const t = location.hash.slice(1);
        if (t !== tab) return open(t);
      }),
    );
    el("run").onclick = act(async () => {
      if (!el("session-form").reportValidity()) return;
      await changeTimer(
        live.state?.timer
          ? live.state.timer.since === null
            ? "resume"
            : "pause"
          : "start",
      );
    });
    el("finish").onclick = act(() => changeTimer("finish"));
    el("mode").onchange = () => {
      modeFields();
      drawClock();
    };
    el("minutes").oninput = drawClock;
    el("theme").value = localStorage.getItem("mimo_focus_theme") || "grove";
    document.body.dataset.theme = el("theme").value;
    el("theme").onchange = () => {
      document.body.dataset.theme = el("theme").value;
      localStorage.setItem("mimo_focus_theme", el("theme").value);
    };
    el("sound").onchange = act(sound);
    el("immersive").onclick = act(() => setImmersive(!immersive));
    el("notify").onclick = act(async () => {
      if (token) {
        location.href = "mimo-focus://alerts";
        return;
      }
      if (window.pywebview?.api) {
        localStorage.setItem("mimo_focus_alerts", "yes");
        message("Windows session alerts enabled.");
        return;
      }
      if (!("Notification" in window)) {
        message("Session changes appear on the timer.");
        return;
      }
      const permission = await Notification.requestPermission();
      localStorage.setItem(
        "mimo_focus_alerts",
        permission === "granted" ? "yes" : "no",
      );
      message("Session alerts: " + permission);
    });
    el("task-form").onsubmit = act(() => previewPlan(false));
    el("save-plan").onclick = act(() => previewPlan(true));
    el("task-form").oninput = () => {
      plan = null;
      el("save-plan").hidden = true;
    };
    el("calendar-form").onsubmit = act(() => timetable(false));
    el("save-import").onclick = act(() => timetable(true));
    el("calendar-form").oninput = () => {
      imported = null;
      el("save-import").hidden = true;
    };
    el("manual-form").onsubmit = act(async () => {
      await request("/focus/schedule", "POST", {
        title: el("manual-title").value,
        date: el("manual-date").value,
        start: el("manual-start").value,
        end: el("manual-end").value,
        weekly: el("weekly").checked,
        zone: zone(),
      });
      el("week").value = el("manual-date").value;
      await week();
      message("Focus session scheduled.");
    });
    el("week").onchange = act(week);
    el("profile-form").onsubmit = act(async () => {
      await request("/focus/community/profile", "PUT", {
        alias: el("nickname").value,
        share_rank: el("rank-opt").checked,
      });
      await rooms();
      message("Study profile saved.");
    });
    el("room-form").onsubmit = act(async () => {
      const r = await request("/focus/rooms", "POST", {
        name: el("room-name").value,
        public: el("public").checked,
      });
      chosenRoom = r.id;
      await rooms();
    });
    el("join-form").onsubmit = act(async () => {
      const r = await request("/focus/rooms/join", "POST", {
        code: el("invite").value.trim(),
      });
      chosenRoom = r.id;
      await rooms();
    });
    el("guard-form").onsubmit = act(saveGuard);
    el("add-rule").onclick = () => addRule();
    el("pair").onclick = act(async () => {
      const r = await request("/focus/browser-key", "POST");
      el("pair-output").textContent = r.key;
    });
    el("unpair").onclick = act(async () => {
      await request("/focus/browser-key", "DELETE");
      el("pair-output").textContent = "Disconnected.";
    });
    setInterval(drawClock, 500);
    const sync = () => {
      if (
        document.hidden &&
        localStorage.getItem("mimo_focus_alerts") !== "yes"
      )
        return;
      if (tab === "session") refreshTimer().catch((e) => message(e.message));
      else if (tab === "rooms" && chosenRoom)
        roomDetail().catch((e) => message(e.message));
    };
    setInterval(sync, 5000);
    document.addEventListener("visibilitychange", sync);
    await open(location.hash.slice(1));
  }
  window.mimoCalendarPicked = (content) => {
    nativeCalendar = content;
    imported = null;
    el("save-import").hidden = true;
    el("import-preview").textContent = content
      ? "Timetable selected. Preview before saving."
      : "Select a readable .ics file up to 256 KB.";
  };
  window.mimoMobileStart = (key, apps = []) => {
    suggestApps(apps);
    return boot(key).catch((e) => message(e.message));
  };
  if (!navigator.userAgent.includes("MimoFocusAndroid/"))
    boot(null).catch((e) => message(e.message));
})();
