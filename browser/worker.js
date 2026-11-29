"use strict";
importScripts("rules.js");
chrome.storage.local.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });
const family = "https://family.cloudflare-dns.com";
const youtube = "https://www.youtube.com";
const memo = new Map();
let inFlight;
async function response(url, headers = {}) {
  return fetch(url, {
    headers,
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(5000),
  });
}
async function snapshot() {
  const { origin, key, saved } = await chrome.storage.local.get([
    "origin",
    "key",
    "saved",
  ]);
  if (!origin || !key) return null;
  if (saved && Date.now() - saved.received < 10000)
    return { origin, key, ...saved };
  if (inFlight?.key === key && inFlight.origin === origin)
    return inFlight.promise;
  const promise = (async () => {
    try {
      const r = await response(origin + "/focus/browser-policy", {
        "X-Mimo-Guard": key,
      });
      const current = await chrome.storage.local.get(["key", "origin"]);
      if (key !== current.key || origin !== current.origin) return null;
      if (r.status === 401) {
        await chrome.storage.local.remove(["key", "saved"]);
        return null;
      }
      if (!r.ok) throw Error("Unavailable");
      const data = { value: await r.json(), received: Date.now() };
      await chrome.storage.local.set({ saved: data });
      return { origin, key, ...data };
    } catch {
      return saved ? { origin, key, ...saved } : null;
    }
  })();
  inFlight = { key, origin, promise };
  try {
    return await promise;
  } finally {
    if (inFlight?.promise === promise) inFlight = null;
  }
}
async function cached(key, lookup) {
  const hit = memo.get(key);
  if (hit && hit.until > Date.now()) return hit.value;
  const value = await lookup();
  if (memo.size >= 500) memo.delete(memo.keys().next().value);
  memo.set(key, { value, until: Date.now() + 300000 });
  return value;
}
async function videoAuthors(id, needId) {
  const channel = await cached("v:" + id, async () => {
    const url = new URL("/oembed", youtube);
    url.searchParams.set("url", youtube + "/watch?v=" + id);
    url.searchParams.set("format", "json");
    const r = await response(url);
    if (!r.ok) throw Error("Channel unavailable");
    const author = new URL((await r.json()).author_url);
    return author.origin === youtube
      ? MimoRules.youtubeChannel(author.pathname)
      : "";
  });
  if (!needId || !/^@[\p{L}\p{N}_.-]{1,60}$/u.test(channel)) return [channel];
  const canonical = await cached("c:" + channel, async () => {
    const r = await response(youtube + "/" + encodeURIComponent(channel));
    if (!r.ok || !r.body) throw Error("Channel unavailable");
    const reader = r.body.getReader(),
      decoder = new TextDecoder();
    let html = "";
    try {
      while (html.length < 524288) {
        const { value, done } = await reader.read();
        if (done) break;
        html += decoder.decode(value, { stream: true });
        const match =
          html.match(
            /itemprop=["']channelId["'][^>]*content=["'](UC[\w-]{22})["']/i,
          ) || html.match(/"externalId"\s*:\s*"(UC[\w-]{22})"/);
        if (match) return match[1];
      }
      return "";
    } finally {
      await reader.cancel().catch(() => {});
    }
  }).catch(() => "");
  return [channel, canonical];
}
async function adult(host) {
  return cached("d:" + host, async () => {
    const r = await response(
      family + "/dns-query?type=A&name=" + encodeURIComponent(host),
      { Accept: "application/dns-json" },
    );
    if (!r.ok) throw Error("Domain service unavailable");
    const dns = await r.json();
    return (dns.Answer || []).some(
      (a) => a.data === "0.0.0.0" || a.data === "::",
    );
  });
}
async function inspect(tabId, url) {
  if (!/^https?:\/\//i.test(url)) return;
  const cfg = await snapshot();
  if (!cfg) return;
  const value = cfg.value,
    p = value.policy;
  const active =
    value.focus_until > value.server_now + (Date.now() - cfg.received) / 1000;
  const result = MimoRules.decision(url, p, active, cfg.origin);
  let reason = result.reason;
  if (!reason && result.video) {
    let authors = await chrome.tabs
      .sendMessage(
        tabId,
        { type: "study-video-author", video: result.video },
        { frameId: 0 },
      )
      .catch(() => []);
    if (!Array.isArray(authors)) authors = [];
    let matched = authors.some((c) =>
      MimoRules.channelMatches(c, p.study_channels),
    );
    if (!matched) {
      const verified = await videoAuthors(
        result.video,
        p.study_channels.some((c) => c.startsWith("UC")),
      ).catch(() => []);
      matched = verified.some((c) =>
        MimoRules.channelMatches(c, p.study_channels),
      );
    }
    if (!matched)
      reason = "This video’s channel could not be matched to your study list.";
  }
  if (
    !reason &&
    p.adult_filter &&
    result.host &&
    MimoRules.publicDomain(result.host) &&
    (await adult(result.host).catch(() => false))
  )
    reason = "Your adult-content filter restricted this domain.";
  if (!reason) return;
  const tab = await chrome.tabs.get(tabId).catch(() => null);
  if (tab?.url !== url || (tab.pendingUrl && tab.pendingUrl !== url)) return;
  const current = await chrome.storage.local.get(["origin", "key"]);
  if (current.origin === cfg.origin && current.key === cfg.key)
    await chrome.tabs.update(tabId, {
      url:
        chrome.runtime.getURL("blocked.html") +
        "#" +
        encodeURIComponent(reason),
    });
}
function event(details) {
  if (details.frameId === 0)
    inspect(details.tabId, details.url).catch(() => {});
}
chrome.webNavigation.onCommitted.addListener(event);
chrome.webNavigation.onHistoryStateUpdated.addListener(event);
async function rescan() {
  for (const tab of await chrome.tabs.query({ active: true }))
    if (tab.url) inspect(tab.id, tab.url).catch(() => {});
}
chrome.tabs.onActivated.addListener(({ tabId }) =>
  chrome.tabs
    .get(tabId)
    .then((t) => t.url && inspect(tabId, t.url))
    .catch(() => {}),
);
chrome.alarms.create("limits", { periodInMinutes: 1 });
chrome.alarms.onAlarm.addListener(rescan);
chrome.action.onClicked.addListener(() => chrome.runtime.openOptionsPage());
chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (sender.url !== chrome.runtime.getURL("options.html") || m !== "refresh")
    return;
  memo.clear();
  rescan().then(() => reply(true));
  return true;
});
