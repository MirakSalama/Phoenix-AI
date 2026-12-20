"use strict";

// Background recipes adapted from Magic UI (MIT), with Aceternity and 21st.dev
// as visual references. The host owns preferences on desktop and LAN clients.
(() => {
  let lastAppearance = "";
  const palettes = fetch("/themes.json", { cache: "no-cache" }).then(reply => {
    if (!reply.ok) throw new Error("Theme palettes unavailable");
    return reply.json();
  });
  const allowedEffects = new Set(["none", "aurora", "mesh", "blobs", "grain", "dots", "waves", "boxes", "beams", "retro", "matrix"]);
  const root = document.documentElement;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  root.dataset.paused = String(document.hidden);
  window.addEventListener("phoenix-appearance", async ({ detail }) => {
    const signature = JSON.stringify([detail.theme, detail.backgroundEffect, detail.appearanceMotion, detail.backgroundStrength]);
    if (signature === lastAppearance) return;
    lastAppearance = signature;
    try {
      const themes = await palettes;
      if (signature !== lastAppearance) return;
      const name = Object.hasOwn(themes, detail.theme) ? detail.theme : "dark";
      const theme = themes[name];
      root.dataset.theme = name;
      root.dataset.light = String(theme.light);
      root.dataset.effect = allowedEffects.has(detail.backgroundEffect) ? detail.backgroundEffect : "aurora";
      root.dataset.motion = detail.appearanceMotion === false ? "off" : "on";
      const strength = Number.isFinite(detail.backgroundStrength) ? Math.min(1, Math.max(0.15, detail.backgroundStrength)) : 0.75;
      root.style.setProperty("--ambient-strength", strength);
      const ambient = document.getElementById("ambient");
      if (root.dataset.effect === "matrix" && !ambient.querySelector(".matrix-rain")) {
        const rain = document.createElement("div");
        rain.className = "matrix-rain";
        const alphabet = "010123456789ABCDEFアイウエオカキクケコ";
        for (let index = 0; index < 32; index++) {
          const column = document.createElement("span");
          column.textContent = Array.from({ length: 24 }, (_, row) => alphabet[(index * 7 + row * 13) % alphabet.length]).join("\n");
          column.style.left = `${index * 100 / 32}%`;
          column.style.animationDelay = `${-index * 0.7}s`;
          column.style.animationDuration = `${9 + index % 9}s`;
          rain.append(column);
        }
        ambient.append(rain);
      }
      root.style.colorScheme = theme.light ? "light" : "dark";
      const variables = { bg: theme.background, panel: theme.panel, inset: theme.inset, control: theme.control,
        hover: theme.hover, line: theme.line, text: theme.text, muted: theme.muted, mint: theme.accent,
        ember: theme.secondary, bubble: theme.bubble, glow: theme.glow, focus: theme.accent };
      for (const [key, value] of Object.entries(variables)) root.style.setProperty(`--${key}`, value);
      root.style.fontFamily = `${JSON.stringify(theme.font)}, ${name === "terminal" ? "monospace" : "system-ui, sans-serif"}`;
      document.getElementById("welcome").textContent = theme.motto;
      const headers = {retro:["#0a246a","#8ab5e1","#ffffff"],xp:["#1255c8","#2571d5","#ffffff"],vista:["#edfaff","#9ec6dc",theme.text]};
      const header = headers[name] || [theme.panel,theme.panel,theme.text];
      for (const [index, key] of ["header-start","header-end","header-text"].entries()) root.style.setProperty(`--${key}`,header[index]);
      document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme.background);
      window.dispatchEvent(new Event("phoenix-effects-updated"));
    } catch {
      lastAppearance = "";
    }
  });
  document.addEventListener("visibilitychange", () => {
    root.dataset.paused = String(document.hidden);
    window.dispatchEvent(new Event("phoenix-effects-updated"));
  });
  let frame = 0;
  window.addEventListener("pointermove", event => {
    if (root.dataset.effect !== "dots" || root.dataset.motion === "off" || reducedMotion.matches || frame) return;
    frame = requestAnimationFrame(() => {
      root.style.setProperty("--pointer-x", `${event.clientX}px`);
      root.style.setProperty("--pointer-y", `${event.clientY}px`);
      frame = 0;
    });
  }, { passive: true });
})();
