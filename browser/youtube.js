"use strict";
// Only this YouTube tab can supply the public author metadata for its current video.
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (
    sender.id !== chrome.runtime.id ||
    message?.type !== "study-video-author" ||
    !/^[\w-]{11}$/.test(message.video)
  )
    return;
  const id = message.video;
  const current = () =>
    location.pathname === "/watch" &&
    new URL(location.href).searchParams.get("v") === id;
  const identify = () => {
    if (!current()) return [];
    const authors = new Set();
    const accept = (value) => {
      if (/^(?:@[\p{L}\p{N}_.-]{1,60}|UC[\w-]{22})$/u.test(value || ""))
        authors.add(value);
    };
    const fromLink = (link) => {
      try {
        const url = new URL(link.href);
        if (url.origin !== location.origin) return;
        const parts = decodeURIComponent(url.pathname).split("/");
        accept(parts[1] === "channel" ? parts[2] : parts[1]);
      } catch {}
    };
    for (const meta of document.querySelectorAll('meta[itemprop="videoId"]')) {
      if (meta.content !== id) continue;
      const video = meta.closest('[itemtype$="/VideoObject"]');
      if (video)
        accept(video.querySelector('meta[itemprop="channelId"]')?.content);
    }
    for (const watch of document.querySelectorAll(
      "ytd-watch-flexy[video-id],ytd-watch-metadata[video-id]",
    )) {
      if (watch.getAttribute("video-id") !== id || watch.hidden) continue;
      watch
        .querySelectorAll("#owner a[href],#upload-info #channel-name a[href]")
        .forEach(fromLink);
    }
    return [...authors];
  };
  (async () => {
    const end = performance.now() + 2200;
    do {
      const authors = identify();
      if (authors.length || !current()) return reply(authors);
      await new Promise((resolve) => setTimeout(resolve, 150));
    } while (performance.now() < end);
    reply([]);
  })();
  return true;
});
