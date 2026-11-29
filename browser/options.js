"use strict";
const el = (id) => document.getElementById(id);
chrome.storage.local.get(["origin", "key"]).then((c) => {
  el("origin").value = c.origin || "";
  el("status").textContent = c.key ? "Paired with " + c.origin : "Disconnected";
});
document.querySelector("form").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const url = new URL(el("origin").value.trim()),
      key = el("key").value.trim();
    if (
      url.username ||
      url.password ||
      url.pathname !== "/" ||
      url.search ||
      url.hash ||
      !(
        url.protocol === "https:" ||
        (url.protocol === "http:" &&
          ["localhost", "127.0.0.1"].includes(url.hostname))
      )
    )
      throw Error("Enter a secure Mimo server origin.");
    const origins = [
      url.protocol + "//" + url.hostname + "/*",
      "https://family.cloudflare-dns.com/*",
      "https://www.youtube.com/*",
    ];
    if (!(await chrome.permissions.request({ origins })))
      throw Error("Grant access to connect.");
    const r = await fetch(url.origin + "/focus/browser-policy", {
      headers: { "X-Mimo-Guard": key },
      credentials: "omit",
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (!r.ok) throw Error("Check the server and pairing key.");
    const value = await r.json();
    if (!value.policy || !Array.isArray(value.policy.study_sites))
      throw Error("This server did not return Mimo focus limits.");
    await chrome.storage.local.set({
      origin: url.origin,
      key,
      saved: { value, received: Date.now() },
    });
    el("key").value = "";
    el("status").textContent = "Connected to " + url.origin;
    chrome.runtime.sendMessage("refresh").catch(() => {});
  } catch (err) {
    el("status").textContent = err.message;
  }
};
el("disconnect").onclick = async () => {
  await chrome.storage.local.remove(["origin", "key", "saved"]);
  el("key").value = "";
  el("status").textContent = "Disconnected";
};
