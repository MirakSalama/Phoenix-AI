// Flowing-wave and aurora recipes adapted from Inspira UI (MIT).
// Aceternity's dotted glow and projected boxes are visual references for the
// application-specific canvas fields below. No React runtime is required.
import { createNoise3D } from "./simplex-noise.js";

const ambient = document.getElementById("ambient");
const root = document.documentElement;
ambient.classList.add("rich-effects");
ambient.insertAdjacentHTML("beforeend", `<svg class="effect-definitions" aria-hidden="true"><defs>
  <filter id="phoenix-liquid-blur"><feGaussianBlur in="SourceGraphic" stdDeviation="10" result="blur"/>
  <feColorMatrix in="blur" type="matrix" values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 18 -8" result="goo"/>
  <feBlend in="SourceGraphic" in2="goo"/></filter></defs></svg>
  <div class="aurora-ribbons"></div><div class="liquid-field"><b></b><b></b><b></b><b></b><b></b></div>
  <canvas class="effects-canvas" aria-hidden="true"></canvas>`);
const canvas = ambient.querySelector(".effects-canvas");
const ctx = canvas.getContext("2d", { alpha: true });
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const noise = createNoise3D();
const pointer = { x: innerWidth / 2, y: innerHeight / 2 };
let width = 1, height = 1, dpr = 1, dots = [], colors = {}, glow;
let effect = "none", frame = 0, lastFrame = 0, elapsed = 0;
const canvasEffects = new Set(["dots", "waves", "boxes"]);

function rgba(color, alpha) {
  const values = [1, 3, 5].map(index => parseInt(color.slice(index,index + 2),16));
  return `rgba(${values.join(",")},${alpha})`;
}

function resize() {
  const rect = ambient.getBoundingClientRect();
  width = Math.max(1, rect.width); height = Math.max(1, rect.height);
  dpr = Math.min(devicePixelRatio || 1, 1.25);
  canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const gap = Math.max(18, Math.sqrt(width * height / 1400));
  dots = [];
  for (let row = -1; row <= height / gap + 1; row++) {
    for (let col = -1; col <= width / gap + 1; col++) {
      const index = dots.length;
      dots.push({ x: col * gap + (row % 2 ? gap / 2 : 0), y: row * gap,
        phase: index * 2.39996, speed: 0.6 + (index * 17 % 13) / 10 });
    }
  }
  configure();
}

function configure() {
  const css = getComputedStyle(root);
  colors = Object.fromEntries(["mint", "glow", "ember", "muted", "line", "bg"].map(name => [name, css.getPropertyValue(`--${name}`).trim()]));
  effect = root.dataset.effect || "none";
  glow = document.createElement("canvas"); glow.width = glow.height = 40;
  const brush = glow.getContext("2d");
  const gradient = brush.createRadialGradient(20, 20, 0, 20, 20, 20);
  gradient.addColorStop(0,rgba(colors.mint,0.8)); gradient.addColorStop(0.2,rgba(colors.mint,0.4));
  gradient.addColorStop(1,rgba(colors.mint,0)); brush.fillStyle = gradient; brush.fillRect(0,0,40,40);
  cancelAnimationFrame(frame); frame = 0; lastFrame = 0;
  ctx.clearRect(0,0,width,height);
  draw(elapsed);
  if (canAnimate()) frame = requestAnimationFrame(tick);
}

function canAnimate() {
  return canvasEffects.has(effect) && root.dataset.motion !== "off" && root.dataset.paused !== "true" && !document.hidden && !reduced.matches;
}

function tick(now) {
  frame = 0;
  if (!canAnimate()) return;
  if (!lastFrame || now - lastFrame >= 32) {
    elapsed += lastFrame ? Math.min(now - lastFrame, 100) / 1000 : 0;
    lastFrame = now; draw(elapsed);
  }
  frame = requestAnimationFrame(tick);
}

function draw(time) {
  ctx.clearRect(0,0,width,height);
  if (effect === "dots") {
    for (const dot of dots) {
      const pulse = (Math.sin(time * dot.speed + dot.phase) + 1) / 2;
      const distance = Math.hypot(dot.x - pointer.x, dot.y - pointer.y);
      const hover = Math.max(0,1 - distance / 170);
      ctx.fillStyle = rgba(colors.muted,0.16 + pulse * 0.4 + hover * 0.3);
      ctx.beginPath(); ctx.arc(dot.x,dot.y,0.8 + pulse * 0.5 + hover,0,Math.PI * 2); ctx.fill();
      if (pulse > 0.86 || hover > 0.2) {
        ctx.globalAlpha = Math.max((pulse - 0.86) * 5,hover * 0.6);
        ctx.drawImage(glow,dot.x - 20,dot.y - 20); ctx.globalAlpha = 1;
      }
    }
  } else if (effect === "waves") {
    // Same noise sampling and five flowing ribbons as the licensed Vue port.
    const palette = [colors.glow, "#818cf8", colors.mint, "#c084fc", colors.ember];
    ctx.lineWidth = Math.max(30, Math.min(65,height / 10)); ctx.globalAlpha = 0.55;
    for (let wave = 0; wave < 5; wave++) {
      ctx.beginPath(); ctx.strokeStyle = palette[wave];
      for (let x = -10; x < width + 10; x += 5) {
        const y = noise(x / 800,0.3 * wave,time * 0.055) * Math.min(140,height * 0.25);
        ctx.lineTo(x,y + height * 0.5);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  } else if (effect === "boxes") {
    ctx.save(); ctx.translate(width * 0.5,height * 0.45);
    ctx.transform(1,0.25,-1.11,1,0,0); ctx.scale(0.8,0.8);
    const point = new DOMPoint(pointer.x * dpr,pointer.y * dpr).matrixTransform(ctx.getTransform().inverse());
    const palette = [colors.glow,colors.mint,colors.ember];
    for (let row = -14; row < 15; row++) {
      for (let col = -19; col < 20; col++) {
        const x = col * 80, y = row * 48;
        const distance = Math.hypot((x + 40 - point.x) / 80,(y + 24 - point.y) / 48);
        const hover = Math.max(0,1 - distance / 2.5);
        const shimmer = Math.max(0,Math.sin(time * 0.7 + col * 17 + row * 11) - 0.95) * 0.6;
        ctx.fillStyle = rgba(palette[Math.abs(col + row) % 3],hover * 0.5 + shimmer);
        ctx.fillRect(x,y,80,48);
        ctx.strokeStyle = rgba(colors.line,0.65); ctx.lineWidth = 0.8; ctx.strokeRect(x,y,80,48);
        if (col % 3 === 0 && row % 3 === 0) {
          ctx.strokeStyle = rgba(colors.muted,0.45); ctx.beginPath();
          ctx.moveTo(x - 4,y); ctx.lineTo(x + 4,y); ctx.moveTo(x,y - 4); ctx.lineTo(x,y + 4); ctx.stroke();
        }
      }
    }
    ctx.restore();
  }
}

function setPointer(x,y) { pointer.x = x; pointer.y = y; }
window.addEventListener("pointermove", event => setPointer(event.clientX,event.clientY), {passive:true});
window.addEventListener("phoenix-effects-updated", configure);
document.addEventListener("visibilitychange", configure);
reduced.addEventListener("change", configure);
new ResizeObserver(resize).observe(ambient);
resize();
window.PhoenixEffects = { setPointer };
