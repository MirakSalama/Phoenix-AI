"use strict";
if (window.chrome?.webview) {
  window.addEventListener("error", () => window.chrome.webview.postMessage("phoenix-effects-failed"));
  window.chrome.webview.addEventListener("message", event => {
    if (event.data.type === "pointer") window.PhoenixEffects?.setPointer(event.data.x,event.data.y);
    else window.dispatchEvent(new CustomEvent("phoenix-appearance",{detail:event.data}));
  });
  window.addEventListener("DOMContentLoaded", () => window.chrome.webview.postMessage(
    window.PhoenixEffects ? "phoenix-effects-ready" : "phoenix-effects-failed"));
}
