"use strict";
document.getElementById("reason").textContent =
  decodeURIComponent(location.hash.slice(1)) ||
  "Review your limits in Mimo Focus.";
document.getElementById("settings").onclick = () =>
  chrome.runtime.openOptionsPage();
