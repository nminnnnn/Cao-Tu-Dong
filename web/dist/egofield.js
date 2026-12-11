"use strict";
// EgoProp shared background: an ego-centric BEV view over the overhead photo.
// Cars drive in their lanes; the ego vehicle drives too and the world is
// compensated by ego-pose, so the cuboids stay locked on the moving cars. A LiDAR sweep
// lights up points, keyframes flash every 8 frames and one box is flagged.
// Phase is derived from the wall clock, so the landing hero and the login
// panel show the same moment and the hand-off between pages is seamless.
(() => {
  const W = 650, H = 432;                 // world units = overhead photo
  const K = 1800 / W;                     // photo pixels per world unit
  const FRAMES = 41, HZ = 2, CYCLE = FRAMES / HZ;   // 41 frames at 2 Hz
  const KEY_EVERY = 8;                    // keyframes 0, 8, 16, 24, 32, 40
  // Generated from the photo: lanes follow the measured lane markings.
  // Lane: [heading deg, direction (+1 up-right, -1 down-left), lateral, from, to, speed units/s]
  const LANES = [[-34.6, -1, 264.96, -221.0, 421.0, 31], [-34.6, -1, 276.96, -229.0, 438.0, 36], [-35.6, -1, 351.87, -286.0, 528.0, 22], [-35.6, -1, 368.46, -263.0, -81.0, 30], [-36.8, 1, 380.05, -57.0, 545.0, 31], [-36.8, 1, 424.18, -147.0, 532.0, 27], [-36.8, 1, 435.11, -176.0, 524.0, 36], [-37.4, 1, 482.81, -116.0, 487.0, 40], [-37.4, 1, 499.6, -94.0, 474.0, 35], [-37.4, 1, 517.47, -70.0, 460.0, 46]];
  // Car: [lane, position along lane, length, width, trackId (0 = context), sprite]
  const CARS = [[0, 173.3, 19, 11, 0, 0], [1, 333.5, 19, 11, 0, 1], [1, 298.8, 18, 10, 0, 2], [2, -206.7, 27, 13, 0, 24], [3, -126.8, 19, 11, 0, 18], [4, 498.8, 17, 9, 0, 21], [5, 296.2, 18, 10, 0, 15], [5, 365.1, 20, 11, 0, 16], [5, 253.7, 19, 11, 4, 3], [5, 188.4, 18, 10, 6, 5], [5, 438.6, 19, 11, 0, 20], [6, -61.2, 18, 10, 0, 17], [6, 444.7, 17, 9, 0, 22], [6, 368.5, 17, 9, 0, 21], [6, 215.8, 22, 12, 5, 4], [6, 159.3, 17, 10, 7, 6], [7, -74.3, 18, 10, 0, 17], [7, 338.9, 18, 10, 0, 13], [8, -43.7, 18, 10, 0, 19], [8, 196.1, 18, 10, 8, 7], [8, 116.0, 19, 11, 2, 10], [8, 76.2, 19, 11, 1, 11], [8, 369.3, 18, 10, 0, 14], [8, 151.7, 18, 10, 3, 9], [8, 261.8, 21, 12, 0, 12], [9, 189.3, 18, 10, 9, 8]];
  // Ego drives an empty lane on the right highway; it covers one stretch per 41-frame cycle.
  const EGO = {deg: -37.4, lat: 466, from: 40, to: 400, sprite: 5};
  // Sprite atlas: [x, y, w, h, centreX, centreY] in photo pixels.
  const ATLAS = [[0, 0, 75, 69, 37.7, 34.5], [77, 0, 76, 70, 37.8, 34.7], [155, 0, 71, 66, 35.5, 32.6], [228, 0, 76, 71, 37.9, 35.6], [306, 0, 84, 78, 42.3, 39.4], [392, 0, 71, 67, 35.4, 33.2], [0, 80, 69, 66, 34.2, 33.2], [71, 80, 72, 67, 36.0, 33.4], [145, 80, 72, 68, 35.9, 34.0], [219, 80, 71, 67, 35.2, 33.2], [292, 80, 75, 71, 37.2, 35.6], [369, 80, 76, 71, 37.9, 35.7], [0, 153, 81, 76, 40.6, 38.1], [83, 153, 71, 67, 35.5, 33.8], [156, 153, 72, 68, 36.2, 34.0], [230, 153, 72, 67, 35.9, 34.0], [304, 153, 77, 73, 38.3, 36.7], [383, 153, 72, 67, 36.1, 33.2], [0, 231, 75, 70, 37.5, 35.0], [77, 231, 72, 66, 36.2, 33.4], [151, 231, 75, 71, 37.3, 35.3], [228, 231, 67, 63, 33.7, 31.5], [297, 231, 68, 63, 33.8, 31.3], [367, 231, 71, 50, 35.7, 33.4], [0, 304, 96, 87, 47.9, 43.4], [98, 304, 67, 47, 33.6, 15.2]];
  const M_PER_UNIT = 0.24;                // car length 19 units ~ 4.5 m
  const FLAG = {id: 7, from: 18, to: 23}; // low-LiDAR warning window
  const C = {kf: "#c7ed60", prop: "#bafcd2", flag: "#f2c14e", ego: "#c7ed60"};
  const FADE = 20;                        // units: fade in/out at lane ends

  const lanes = LANES.map(([deg, dir, lat, lo, hi, v]) => {
    const r = deg * Math.PI / 180, T = [Math.cos(r), Math.sin(r)], Nr = [-T[1], T[0]];
    // Box/heading direction follows travel: down-left lanes face the other way.
    return {T, Nr, lat, lo, len: hi - lo, v: v * dir, yaw: dir > 0 ? r : r + Math.PI};
  });
  const cars = CARS.map(([lane, u0, l, w, id, sprite]) => ({lane: lanes[lane], u0, l, w, id, sprite, x: 0, y: 0, a: 1}));
  const egoLane = (() => { const r = EGO.deg * Math.PI / 180, T = [Math.cos(r), Math.sin(r)]; return {T, Nr: [-T[1], T[0]], lat: EGO.lat, yaw: r}; })();
  const ego = {lane: egoLane, sprite: EGO.sprite, x: 0, y: 0, a: 1};
  function placeEgo(phase) {
    const u = EGO.from + (EGO.to - EGO.from) * phase, L = egoLane;
    ego.x = L.T[0] * u + L.Nr[0] * L.lat; ego.y = L.T[1] * u + L.Nr[1] * L.lat;
  }
  function place(c, t) {
    const L = c.lane;
    const u = L.lo + ((((c.u0 - L.lo) + L.v * t) % L.len) + L.len) % L.len;
    c.x = L.T[0] * u + L.Nr[0] * L.lat; c.y = L.T[1] * u + L.Nr[1] * L.lat;
    c.a = Math.max(0, Math.min(1, (u - L.lo) / FADE, (L.lo + L.len - u) / FADE));
    c.edge = Math.min(u - L.lo, L.lo + L.len - u);
  }

  function rng(seed) { return () => ((seed = (seed * 1664525 + 1013904223) >>> 0) / 4294967296); }
  const rand = rng(42);
  // LiDAR returns on cars (car frame) and ground rings (sensor frame).
  const carPts = [];
  cars.forEach((c, k) => {
    for (let i = 0; i < 46; i++) {
      let a = (rand() - 0.5) * c.l, b = (rand() - 0.5) * c.w;
      if (rand() < 0.65) { if (rand() < 0.5) a = Math.sign(a || 1) * c.l / 2; else b = Math.sign(b || 1) * c.w / 2; }
      carPts.push([k, a, b, rand()]);
    }
  });
  const ringPts = [];
  for (let r = 14; r < 230; r *= 1.16) {
    const n = Math.round(r * 1.1);
    for (let i = 0; i < n; i++) {
      const t = (i / n) * Math.PI * 2 + rand() * 0.02;
      const rr = r + (rand() - 0.5) * 1.6;
      ringPts.push([Math.cos(t) * rr, Math.sin(t) * rr * 0.98, rand()]);
    }
  }

  const photo = new Image();
  photo.decoding = "async";
  photo.src = "/traffic-road.webp";
  const sprites = new Image();
  sprites.decoding = "async";
  sprites.src = "/traffic-cars.webp";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const fields = [];

  function mount(el) {
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-hidden", "true");
    const hud = document.createElement("div");
    hud.className = "egofield-hud";
    hud.setAttribute("aria-hidden", "true");
    hud.innerHTML = '<span class="egofield-live"></span><b>LiDAR · 2 Hz</b><span class="egofield-frame">frame 00/40</span><span class="egofield-ticks"></span><span class="egofield-state">ego-pose</span>';
    const ticks = hud.querySelector(".egofield-ticks");
    for (let i = 0; i < FRAMES; i++) {
      const s = document.createElement("i");
      if (i % KEY_EVERY === 0) s.className = "kf";
      ticks.append(s);
    }
    el.prepend(canvas);
    el.append(hud);
    const [fx, fy] = (el.dataset.focus || "0.5 0.5").split(/\s+/).map(Number);
    const f = {el, canvas, ctx: canvas.getContext("2d"), hud, ticks: [...ticks.children],
      frameText: hud.querySelector(".egofield-frame"), stateText: hud.querySelector(".egofield-state"),
      fx, fy, visible: true, w: 0, h: 0, dpr: 1, lastFrame: -1};
    new ResizeObserver(() => size(f)).observe(el);
    new IntersectionObserver(([e]) => { f.visible = e.isIntersecting; }).observe(el);
    size(f);
    fields.push(f);
  }

  function size(f) {
    const r = f.el.getBoundingClientRect();
    f.dpr = Math.min(devicePixelRatio || 1, 2);
    f.w = Math.max(1, Math.round(r.width)); f.h = Math.max(1, Math.round(r.height));
    f.canvas.width = Math.round(f.w * f.dpr); f.canvas.height = Math.round(f.h * f.dpr);
    const hr = f.hud.getBoundingClientRect();
    f.hudBox = hr.width ? [hr.left - r.left - 8, hr.top - r.top - 8, hr.right - r.left + 8, hr.bottom - r.top + 8] : null;
    draw(f, phaseNow());
  }

  function phaseNow() {
    if (reduce.matches) return 16.25 / FRAMES;      // a still keyframe
    return ((Date.now() / 1000) % CYCLE) / CYCLE;
  }

  function draw(f, phase) {
    const {ctx, w, h, dpr} = f;
    const frame = Math.min(FRAMES - 1, Math.floor(phase * FRAMES));
    const isKF = frame % KEY_EVERY === 0;
    const wall = reduce.matches ? 0 : (Date.now() / 1000) % 86400;
    for (const c of cars) place(c, wall);
    placeEgo(phase);
    const egoP = [ego.x, ego.y];
    const s = Math.max(w / W, h / H) * 1.22;
    // Keep ego at the focus point, clamped so the photo always covers.
    const ox = Math.min(0, Math.max(w - W * s, f.fx * w - egoP[0] * s));
    const oy = Math.min(0, Math.max(h - H * s, f.fy * h - egoP[1] * s));
    const X = (x) => ox + x * s, Y = (y) => oy + y * s;
    const ex = X(egoP[0]), ey = Y(egoP[1]);

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#0c241b";
    ctx.fillRect(0, 0, w, h);
    if (photo.complete && photo.naturalWidth) ctx.drawImage(photo, ox, oy, W * s, H * s);
    if (sprites.complete && sprites.naturalWidth) {
      const k = s / K;
      const blit = (sp, x, y) => { const [ax, ay, aw, ah, cx, cy] = ATLAS[sp]; ctx.drawImage(sprites, ax, ay, aw, ah, X(x) - cx * k, Y(y) - cy * k, aw * k, ah * k); };
      for (const c of [...cars, ego]) { if (c.a <= 0) continue; ctx.globalAlpha = c.a; blit(c.sprite, c.x, c.y); }
      ctx.globalAlpha = 1;
    }
    // Cool the photo so points and boxes read clearly.
    ctx.fillStyle = "rgba(6, 29, 22, 0.38)";
    ctx.fillRect(0, 0, w, h);

    // Range rings at 30 m and 50 m around the sensor.
    ctx.save();
    ctx.setLineDash([3, 6]);
    ctx.lineWidth = 1;
    ctx.font = "600 11px Inter, 'Segoe UI', sans-serif";
    for (const m of [30, 50]) {
      const r = (m / M_PER_UNIT) * s * 0.5;
      ctx.strokeStyle = "rgba(186, 252, 210, 0.22)";
      ctx.beginPath(); ctx.arc(ex, ey, r, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "rgba(220, 255, 232, 0.55)";
      ctx.fillText(`${m} m`, ex - r * 0.82 - 30, ey + r * 0.57 + 4);
    }
    ctx.restore();

    // LiDAR sweep: one turn per 1.5 s, trailing glow.
    const t = reduce.matches ? 1.1 : performance.now() / 1000;
    const sweep = (t / 1.5) * Math.PI * 2;
    const glow = ctx.createConicGradient ? ctx.createConicGradient(sweep - 1.3, ex, ey) : null;
    if (glow) {
      glow.addColorStop(0, "rgba(199, 237, 96, 0)");
      glow.addColorStop(0.2, "rgba(199, 237, 96, 0.10)");
      glow.addColorStop(0.207, "rgba(199, 237, 96, 0)");
      ctx.fillStyle = glow;
      ctx.beginPath(); ctx.arc(ex, ey, Math.hypot(w, h), 0, Math.PI * 2); ctx.fill();
    }
    const lit = (px, py) => {
      let d = (sweep - Math.atan2(py - ey, px - ex)) % (Math.PI * 2);
      if (d < 0) d += Math.PI * 2;
      return Math.exp(-d / 1.1);
    };
    const pt = Math.max(1.4, s * 0.6);
    for (const [dx, dy, j] of ringPts) {
      const px = ex + dx * s * 0.5, py = ey + dy * s * 0.5;
      if (px < -4 || py < -4 || px > w + 4 || py > h + 4) continue;
      ctx.fillStyle = `rgba(186, 252, 210, ${0.08 + lit(px, py) * 0.62 * (0.6 + j * 0.4)})`;
      ctx.fillRect(px, py, pt, pt);
    }
    for (const [k, a, b, j] of carPts) {
      const c = cars[k];
      if (c.a < 0.5) continue;
      const T = c.lane.T, Nr = c.lane.Nr;
      const px = X(c.x + a * T[0] + b * Nr[0]), py = Y(c.y + a * T[1] + b * Nr[1]);
      if (px < -4 || py < -4 || px > w + 4 || py > h + 4) continue;
      ctx.fillStyle = `rgba(220, 255, 160, ${0.3 + lit(px, py) * 0.7 * (0.5 + j * 0.5)})`;
      ctx.fillRect(px, py, pt * 1.15, pt * 1.15);
    }

    // Cuboids (BEV footprints with heading tick), compensated by ego-pose.
    let flagged = false;
    for (const {x, y, l, w: wd, id, lane, a: alpha} of cars) {
      if (alpha <= 0.05) continue;
      const tracked = id > 0;
      const warn = id === FLAG.id && frame >= FLAG.from && frame <= FLAG.to;
      if (warn) flagged = true;
      const color = warn ? C.flag : isKF && tracked ? C.kf : C.prop;
      ctx.save();
      ctx.translate(X(x), Y(y));
      ctx.rotate(lane.yaw);
      const L = l * s, Wd = wd * s;
      ctx.lineWidth = tracked ? 1.6 : 1;
      ctx.strokeStyle = color;
      ctx.globalAlpha = (tracked ? 0.95 : 0.4) * alpha;
      ctx.setLineDash(tracked && !isKF && !warn ? [5, 3] : []);
      if (tracked) { ctx.fillStyle = color + (isKF ? "33" : "1a"); ctx.fillRect(-L / 2, -Wd / 2, L, Wd); }
      ctx.strokeRect(-L / 2, -Wd / 2, L, Wd);
      ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(L / 2, 0); ctx.lineTo(L / 2 + Math.max(4, s * 2.2), 0); ctx.stroke();
      ctx.restore();
      if (tracked && s > 1.2 && alpha > 0.9) {
        const tag = warn ? `#${id} · ít điểm LiDAR` : isKF ? `#${id} · KF` : `#${id}`;
        ctx.font = "600 10.5px Inter, 'Segoe UI', sans-serif";
        const tw = ctx.measureText(tag).width + 10;
        const tx = X(x) - tw / 2, ty = Y(y) - wd * s * 0.9 - 18;
        const hb = f.hudBox;
        if (hb && tx < hb[2] && tx + tw > hb[0] && ty < hb[3] && ty + 16 > hb[1]) continue;
        ctx.globalAlpha = 0.9;
        ctx.fillStyle = "rgba(7, 26, 20, 0.72)";
        ctx.beginPath(); ctx.roundRect ? ctx.roundRect(tx, ty, tw, 16, 8) : ctx.rect(tx, ty, tw, 16); ctx.fill();
        ctx.fillStyle = color;
        ctx.fillText(tag, tx + 5, ty + 11.5);
        ctx.globalAlpha = 1;
      }
    }

    // Ego vehicle: fixed heading chevron at the sensor origin.
    ctx.save();
    ctx.translate(ex, ey); ctx.rotate(ego.lane.yaw);
    const k = Math.max(7, s * 4);
    ctx.fillStyle = C.ego;
    ctx.shadowColor = "rgba(199, 237, 96, 0.7)"; ctx.shadowBlur = 14;
    ctx.beginPath(); ctx.moveTo(k, 0); ctx.lineTo(-k * 0.7, k * 0.62); ctx.lineTo(-k * 0.35, 0); ctx.lineTo(-k * 0.7, -k * 0.62); ctx.closePath(); ctx.fill();
    ctx.restore();

    // Soft fade around the loop point so the jump back to frame 0 is hidden.
    const edge = Math.min(phase, 1 - phase) * CYCLE;   // seconds to the loop point
    if (!reduce.matches && edge < 0.45) {
      ctx.fillStyle = `rgba(8, 23, 27, ${0.7 * (1 - edge / 0.45)})`;
      ctx.fillRect(0, 0, w, h);
    }

    if (frame !== f.lastFrame) {
      f.lastFrame = frame;
      f.frameText.textContent = `frame ${String(frame).padStart(2, "0")}/40`;
      f.stateText.textContent = flagged ? "cần review" : isKF ? "keyframe" : "đề xuất";
      f.hud.dataset.state = flagged ? "flag" : isKF ? "kf" : "prop";
      f.ticks.forEach((tick, i) => tick.classList.toggle("now", i === frame));
    }
  }

  function loop() {
    const p = phaseNow();
    if (!document.hidden) for (const f of fields) if (f.visible) draw(f, p);
    if (!reduce.matches) requestAnimationFrame(loop);
  }

  function start() {
    document.querySelectorAll("[data-egofield]").forEach(mount);
    if (!fields.length) return;
    photo.decode?.().catch(() => {}).finally(() => fields.forEach((f) => draw(f, phaseNow())));
    for (const im of [photo, sprites]) im.addEventListener("load", () => fields.forEach((f) => draw(f, phaseNow())));
    reduce.addEventListener?.("change", () => { fields.forEach((f) => draw(f, phaseNow())); if (!reduce.matches) requestAnimationFrame(loop); });
    if (!reduce.matches) requestAnimationFrame(loop);
  }

  // Only one element may carry the shared transition name: give it to the
  // field the visitor is looking at when they leave the page.
  function nameVisibleField() {
    if (fields.length < 2) return;
    let best = null, area = 0;
    for (const f of fields) {
      const r = f.el.getBoundingClientRect();
      const a = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0)) * r.width;
      if (a > area) { area = a; best = f; }
    }
    best = best || fields[0];
    for (const f of fields) f.el.style.viewTransitionName = f === best ? "egofield" : "none";
  }
  addEventListener("pageswap", nameVisibleField);
  document.addEventListener("click", (e) => { if (e.target.closest?.("a[href]")) nameVisibleField(); }, true);

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
