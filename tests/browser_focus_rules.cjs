const assert = require("node:assert/strict");
const { test } = require("node:test");
const rules = require("../browser/rules.js");
const policy = {
  study_sites: ["school.example"],
  blocked_sites: ["play.example"],
  study_channels: ["@Math", "UCabcdefghijklmnopqrstuv"],
  browser_study: true,
  youtube_study: true,
  short_feeds: true,
};
const check = (url, focus = true) =>
  rules.decision("https://" + url, policy, focus, "https://mimo.example");
test("host and feed limits preserve ordinary navigation", () => {
  for (const url of [
    "m.instagram.com/reel/12",
    "m.youtube.com/shorts/123",
    "www.facebook.com/reel/123",
    "snapchat.com/spotlight",
  ])
    assert.ok(check(url, false).reason);
  for (const url of [
    "www.instagram.com/direct/inbox",
    "notinstagram.com/reels/42",
    "example.org/?q=youtube.com/shorts",
    "youtube.com/watch?v=abcdefghijk",
  ])
    assert.equal(check(url, false).reason, undefined);
  assert.ok(check("sub.play.example", false).reason);
  assert.ok(check("school.example.outside.org").reason);
  assert.equal(check("science.school.example").reason, undefined);
  assert.deepEqual(check("mimo.example/focus"), {});
  assert.equal(rules.publicDomain("my.router.lan"), false);
  assert.equal(rules.publicDomain("10.0.0.1"), false);
});
test("study mode checks the author for videos and compares public channel identifiers", () => {
  assert.equal(check("www.youtube.com/@mAtH/videos").reason, undefined);
  assert.ok(check("www.youtube.com/@MathNotes/videos").reason);
  assert.ok(check("www.youtube.com/watch?v=invalid").reason);
  assert.equal(check("youtu.be/abcdefghijk").video, "abcdefghijk");
  assert.equal(
    check("www.youtube-nocookie.com/embed/abcdefghijk").video,
    "abcdefghijk",
  );
  assert.equal(
    rules.channelMatches("UCabcdefghijklmnopqrstuv", policy.study_channels),
    true,
  );
  assert.equal(
    rules.channelMatches("UCABCDEFGHIJKLMNOPQRSTUV", policy.study_channels),
    false,
  );
});
