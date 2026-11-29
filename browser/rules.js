"use strict";
const MimoRules = (() => {
  const domain = (host, rule) => host === rule || host.endsWith("." + rule);
  const channelMatches = (id, list) =>
    list.some((entry) =>
      id.startsWith("@")
        ? entry.toLowerCase() === id.toLowerCase()
        : entry === id,
    );
  function youtubeChannel(path) {
    let part;
    try {
      part = decodeURIComponent(path.split("/")[1] || "");
    } catch {
      return "";
    }
    if (part.startsWith("@")) return part;
    return part === "channel" ? path.split("/")[2] || "" : "";
  }
  const shortFeed = (host, path) =>
    (domain(host, "youtube.com") && /^\/shorts(?:\/|$)/i.test(path)) ||
    (domain(host, "instagram.com") && /^\/reels?(?:\/|$)/i.test(path)) ||
    (domain(host, "facebook.com") &&
      /^\/(?:reels?|watch\/reels?)(?:\/|$)/i.test(path)) ||
    (domain(host, "snapchat.com") && /^\/spotlight(?:\/|$)/i.test(path));
  function decision(raw, policy, focus, origin) {
    let url;
    try {
      url = new URL(raw);
    } catch {
      return {};
    }
    if (!["http:", "https:"].includes(url.protocol) || url.origin === origin)
      return {};
    const host = url.hostname.toLowerCase().replace(/\.$/, ""),
      path = url.pathname;
    const yt = ["youtube.com", "youtu.be", "youtube-nocookie.com"].some((d) =>
      domain(host, d),
    );
    if (policy.blocked_sites.some((d) => domain(host, d)))
      return { reason: "This website is on your block list." };
    if (
      (policy.short_feeds || (focus && policy.youtube_study && yt)) &&
      shortFeed(host, path)
    )
      return { reason: "Short feeds are restricted." };
    if (
      focus &&
      policy.browser_study &&
      !(yt && policy.youtube_study) &&
      !policy.study_sites.some((d) => domain(host, d))
    )
      return { reason: "This website is outside your study list." };
    const result = { host };
    if (focus && policy.youtube_study && yt) {
      const id =
        host === "youtu.be"
          ? path.slice(1)
          : path === "/watch"
            ? url.searchParams.get("v")
            : /^\/(?:embed|live)\//.test(path)
              ? path.split("/")[2]
              : "";
      if (id && /^[\w-]{11}$/.test(id)) result.video = id;
      else if (!channelMatches(youtubeChannel(path), policy.study_channels))
        result.reason = "Open a video or channel on your YouTube study list.";
    }
    return result;
  }
  function publicDomain(host) {
    return (
      /^(?:[a-z\d-]+\.)+[a-z]{2,63}$/i.test(host) &&
      ![
        "local",
        "localhost",
        "internal",
        "lan",
        "test",
        "invalid",
        "example",
        "home.arpa",
        "onion",
      ].some((d) => domain(host, d))
    );
  }
  return { decision, channelMatches, youtubeChannel, publicDomain };
})();
if (typeof module !== "undefined") module.exports = MimoRules;
