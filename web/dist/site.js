"use strict";
// Navigation turns solid once the hero has scrolled away.
(() => {
  const nav = document.querySelector("#nav");
  const hero = document.querySelector(".hero");
  if (!nav || !hero) return;
  const update = () => nav.classList.toggle("solid", hero.getBoundingClientRect().bottom < 80);
  addEventListener("scroll", update, {passive: true});
  addEventListener("resize", update);
  update();
})();
// Method section: hovering or focusing a step shows its image beside it; click opens the detail dialog.
(() => {
  const steps = [...document.querySelectorAll(".pipeline li")];
  const tiles = [...document.querySelectorAll(".tiles button")];
  if (!steps.length || steps.length !== tiles.length) return;
  const show = (i) => {
    steps.forEach((s, k) => { s.classList.toggle("current", k === i); s.classList.toggle("complete", k < i); });
    tiles.forEach((t, k) => t.classList.toggle("current", k === i));
  };
  steps.forEach((step, i) => {
    step.tabIndex = 0;
    step.setAttribute("role", "button");
    step.setAttribute("aria-label", step.querySelector("h3").textContent + " — xem ảnh và chi tiết");
    step.addEventListener("mouseenter", () => show(i));
    step.addEventListener("focus", () => show(i));
    step.addEventListener("click", () => tiles[i].click());
    step.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tiles[i].click(); } });
  });
})();
// Benchmark table: proportional bars and best-per-column marks. Runs after research.js has read the
// cell text, and only touches CSS properties and classes, so the numbers it charts stay unchanged.
addEventListener("load", () => {
  const rows = [...document.querySelectorAll(".bench-table tbody tr")];
  if (!rows.length) return;
  const num = (td) => parseFloat(td.textContent.replace(",", "."));
  const columns = [{max: Math.max(...rows.map((r) => num(r.cells[1]))), lower: true}, {max: 1, lower: false}, {max: 35, lower: false}];
  columns.forEach((col, c) => {
    const cells = rows.map((r) => r.cells[c + 1]);
    const values = cells.map(num);
    const best = col.lower ? Math.min(...values) : Math.max(...values);
    cells.forEach((td, i) => {
      td.style.setProperty("--v", Math.max(0.03, values[i] / col.max).toFixed(3));
      td.classList.toggle("best", values[i] === best);
    });
  });
});
// Nav state inside the hero.
(() => {
  const nav = document.querySelector("#nav");
  if (!nav) return;
  const set = () => nav.classList.toggle("scrolled", scrollY > 8);
  addEventListener("scroll", set, {passive: true}); set();
})();

// Shared background: a straight race track runs down the page after the hero — real-looking asphalt,
// lime/white kerbs on both edges, a START grid under the hero and a FINISH line at the end. A light
// trail follows the car from the start line to where it is now.
(() => {
  const main = document.querySelector("#main"), hero = document.querySelector(".hero"), band = document.querySelector(".stack-band");
  if (!main || !hero) return;
  const layer = document.createElement("div");
  layer.className = "track-bg";
  layer.setAttribute("aria-hidden", "true");
  const slots = Array.from({length: 6}, (_, i) => `<div class="slot ${i % 2 ? "r" : "l"}" data-i="${i}"><b>P${i + 1}</b></div>`).join("");
  layer.innerHTML = '<div class="turf turf-l"></div><div class="turf turf-r"></div><div class="kerb kerb-l"></div><div class="kerb kerb-r"></div><div class="lane-line"></div>' +
    '<div class="grid-line start"><i></i><span>START</span></div><div class="grid-line finish"><span>FINISH</span><i></i></div>';
  const lights = document.createElement("div");
  lights.className = "floodlights";
  lights.setAttribute("aria-hidden", "true");
  lights.innerHTML = '<i class="glow gl"></i><i class="glow gr"></i><i class="speed sl"></i><i class="speed sr"></i>';
  document.body.append(lights);
  let lastY = scrollY, speedTimer;
  main.prepend(layer);
  layer.querySelectorAll(".slot").forEach((el) => el.style.setProperty("--i", el.dataset.i));
  const trail = layer.querySelector(".car-trail"), start = layer.querySelector(".start");
  let top = 0;
  function build() {
    top = hero.offsetTop + hero.offsetHeight;
    layer.style.top = top + "px";
    layer.style.height = Math.max(0, main.offsetHeight - top) + "px";
    start.style.top = (band ? band.offsetHeight + 18 : 18) + "px";
    layer.style.setProperty("--slot-top", (start.offsetTop + start.offsetHeight + 70) + "px");
    paint();
  }
  function paint() {
    const car = document.querySelector(".mascot");
    if (!car) return;
    const r = car.getBoundingClientRect();
    lights.classList.toggle("show", car.classList.contains("show"));
    const v = Math.min(1, Math.abs(scrollY - lastY) / 60);
    lastY = scrollY;
    lights.style.setProperty("--scroll", scrollY.toFixed(0) + "px");
    if (v > 0.05) { lights.style.setProperty("--speed", v.toFixed(2)); clearTimeout(speedTimer); speedTimer = setTimeout(() => lights.style.setProperty("--speed", "0"), 160); }
  }
  window.__egoTrail = paint;
  let raf = 0;
  addEventListener("scroll", () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(paint); }, {passive: true});
  let t; const rebuild = () => { clearTimeout(t); t = setTimeout(build, 120); };
  addEventListener("resize", rebuild); addEventListener("load", build);
  new ResizeObserver(rebuild).observe(main);
  build();
})();

// Sticky F1 car: an original open-wheel racer seen from above, so all four wheels show. Tyre marks
// roll with the scroll; it slides in after the hero and drives down the left lane.
(() => {
  const hero = document.querySelector(".hero");
  if (!hero) return;
  const car = document.createElement("div");
  car.className = "mascot f1";
  car.setAttribute("aria-hidden", "true");
  // Far-side tyres show their tread; near-side tyres show the sidewall (rim + lime stripe) and spin.
  const tyre = (x, y, w, h) => `<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${w * 0.34}" fill="#0a0d11"/>
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${w * 0.34}" fill="url(#tread)"/>
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${w * 0.34}" fill="url(#tyreShade)"/>
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${w * 0.34}" fill="none" stroke="#000" stroke-opacity=".55" stroke-width="1.5"/></g>`;
  const spokes = Array.from({length: 10}, (_, i) => { const r = i * Math.PI / 5;
    return `<path d="M${(Math.cos(r) * 5).toFixed(2)} ${(Math.sin(r) * 5).toFixed(2)} L${(Math.cos(r) * 15).toFixed(2)} ${(Math.sin(r) * 15).toFixed(2)}" stroke="#6b7682" stroke-width="2.2" stroke-linecap="round"/>`; }).join("");
  const sidewall = (cx, cy, r, sx) => `<g transform="translate(${cx} ${cy}) scale(${sx} 1)">
      <circle r="${r}" fill="#0a0d11"/><circle r="${r * 0.86}" fill="#141920"/>
      <circle r="${r * 0.74}" fill="none" stroke="#c7ed60" stroke-width="${r * 0.07}"/>
      <g class="wheel"><circle r="${r * 0.6}" fill="#1c232c"/><g transform="scale(${(r / 26).toFixed(3)})">${spokes}</g>
        <circle r="${r * 0.6}" fill="none" stroke="#3a4552" stroke-width="2"/></g>
      <circle r="${r * 0.16}" fill="#c7ed60"/><circle r="${r}" fill="none" stroke="#000" stroke-opacity=".6" stroke-width="2"/></g>`;
  car.innerHTML = `<div class="mascot-inner"><i class="mascot-shadow"></i><svg viewBox="0 0 176 330">
    <defs>
      <pattern id="tread" width="40" height="14" patternUnits="userSpaceOnUse"><rect y="0" width="40" height="2.6" fill="#262c33"/><rect y="7" width="40" height="1.2" fill="#181c22"/></pattern>
      <linearGradient id="navy" x1="0" x2="1"><stop offset="0" stop-color="#0b1222"/><stop offset=".3" stop-color="#1e2c4a"/><stop offset=".55" stop-color="#2a3c62"/><stop offset=".78" stop-color="#1a2742"/><stop offset="1" stop-color="#0a111f"/></linearGradient>
      <linearGradient id="side" x1="0" x2="1"><stop offset="0" stop-color="#070b14"/><stop offset="1" stop-color="#121b2e"/></linearGradient>
      <linearGradient id="carb" x1="0" x2="1"><stop offset="0" stop-color="#090b0e"/><stop offset=".5" stop-color="#1e2329"/><stop offset="1" stop-color="#090b0e"/></linearGradient>
      <linearGradient id="tyreShade" x1="0" x2="1"><stop offset="0" stop-color="#000" stop-opacity=".45"/><stop offset=".35" stop-color="#fff" stop-opacity=".06"/><stop offset=".65" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#000" stop-opacity=".45"/></linearGradient>
      <linearGradient id="lime" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#dcff7a"/><stop offset="1" stop-color="#a9d33e"/></linearGradient>
    </defs>
    <!-- far-side (right) tyres -->
    ${tyre(140, 58, 28, 66)}${tyre(136, 226, 24, 52)}
    <!-- suspension -->
    <g stroke="#0d1015" stroke-width="3.2" stroke-linecap="round"><path d="M140 84 L114 94"/><path d="M140 104 L114 110"/><path d="M136 244 L110 234"/><path d="M136 262 L110 248"/>
      <path d="M36 84 L62 94"/><path d="M36 104 L62 110"/><path d="M40 244 L66 234"/><path d="M40 262 L66 248"/></g>
    <!-- rear wing with N1-02B -->
    <path d="M24 12 H152 V34 H24 Z" fill="url(#navy)"/><rect x="26" y="34" width="124" height="7" rx="2" fill="url(#carb)"/>
    <text x="88" y="29" text-anchor="middle" font-family="EP Sans, Segoe UI, sans-serif" font-weight="700" font-size="14" letter-spacing="1.2" fill="#ffffff">G03-T20</text>
    <rect x="17" y="6" width="10" height="44" rx="2.5" fill="url(#lime)"/><rect x="149" y="6" width="10" height="44" rx="2.5" fill="url(#lime)"/>
    <!-- floor -->
    <path d="M48 82 Q36 136 40 186 L60 206 L116 206 L136 186 Q140 136 128 82 Z" fill="url(#carb)"/>
    <path d="M42 186 L60 206 L116 206" fill="none" stroke="#c7ed60" stroke-width="1.6" opacity=".8"/>
    <!-- near-side panel (gives the 3/4 depth) -->
    <path d="M58 86 L46 104 L42 170 L54 190 L60 186 L58 104 Z" fill="url(#side)"/>
    <!-- body -->
    <path d="M76 40 L100 40 L106 82 Q130 98 130 134 Q130 168 120 184 L106 196 L102 258 L95 300 L81 300 L74 258 L70 196 L56 184 Q46 168 46 134 Q46 98 70 82 Z" fill="url(#navy)"/>
    <!-- engine cover with EgoProp running along it -->
    <path d="M84 40 H92 V112 H84 Z" fill="#c7ed60"/>
    
    <!-- sidepod inlets and lettering -->
    <path d="M50 126 Q56 106 72 100 L72 122 Q60 122 50 126 Z" fill="#05080d"/><path d="M126 126 Q120 106 104 100 L104 122 Q116 122 126 126 Z" fill="#05080d"/>
    <text transform="translate(59 128) rotate(90)" font-family="EP Mono, Consolas, monospace" font-weight="500" font-size="7.5" fill="#c7ed60">LiDAR 3D</text>
    
    <path d="M54 104 Q48 128 50 152 Q52 170 60 180" fill="none" stroke="#ffffff" stroke-opacity=".35" stroke-width="1.5"/>
    <text transform="translate(111 127) rotate(90)" font-family="EP Sans, Segoe UI, sans-serif" font-weight="700" font-size="11.5" letter-spacing=".3" fill="#ffffff">CuoiLop</text>
    <!-- cockpit, helmet, halo -->
    <ellipse cx="88" cy="168" rx="13" ry="21" fill="#04060a"/>
    <circle cx="88" cy="164" r="9" fill="#f4f7f2"/><path d="M79.5 163 h17" stroke="#0b1222" stroke-width="3.6"/><path d="M80 158 q8 -6 16 0" stroke="#c7ed60" stroke-width="2.2" fill="none"/>
    <path d="M74 182 Q88 140 102 182" fill="none" stroke="#151a20" stroke-width="5" stroke-linecap="round"/><path d="M88 146 V186" stroke="#151a20" stroke-width="3.2"/>
    <ellipse cx="62" cy="184" rx="4.5" ry="3" fill="#0b1222"/><ellipse cx="114" cy="184" rx="4.5" ry="3" fill="#0b1222"/>
    <!-- nose with number -->
    <rect x="80" y="208" width="16" height="20" rx="4" fill="#f4f7f2"/><text x="88" y="223" text-anchor="middle" font-family="EP Sans, Segoe UI, sans-serif" font-weight="700" font-size="12.5" fill="#0b1222">41</text>
    <path d="M78 236 L74 258" stroke="#c7ed60" stroke-width="2" opacity=".85"/>
    <path d="M83 270 L93 270 L92 300 L84 300 Z" fill="url(#lime)"/>
    <!-- front wing with AI20K -->
    <path d="M14 286 Q88 274 162 286 L162 296 Q88 285 14 296 Z" fill="url(#carb)"/>
    <path d="M14 297 Q88 286 162 297 L162 306 Q88 296 14 306 Z" fill="url(#navy)"/>
    <text x="118" y="304" text-anchor="middle" font-family="EP Sans, Segoe UI, sans-serif" font-weight="700" font-size="8.5" letter-spacing="1" fill="#ffffff">AI20K</text>
    <text x="58" y="304" text-anchor="middle" font-family="EP Sans, Segoe UI, sans-serif" font-weight="700" font-size="8.5" letter-spacing="1" fill="#ffffff">CVAT</text>
    <path d="M16 307 Q88 298 160 307 L160 312 Q88 303 16 312 Z" fill="#c7ed60"/>
    <rect x="9" y="280" width="10" height="36" rx="2.5" fill="url(#lime)"/><rect x="157" y="280" width="10" height="36" rx="2.5" fill="url(#lime)"/>
    <!-- near-side (left) tyres, in front of the body -->
    <rect x="3" y="60" width="7" height="62" rx="3" fill="#161b22"/><rect x="5" y="62" width="1.6" height="58" fill="#c7ed60"/>
    <rect x="11" y="228" width="6" height="48" rx="3" fill="#161b22"/><rect x="12.8" y="230" width="1.5" height="44" fill="#c7ed60"/>
    ${tyre(8, 58, 28, 66)}${tyre(16, 226, 24, 52)}
    <!-- gloss -->
    <path d="M110 92 Q126 106 126 134" fill="none" stroke="#ffffff" stroke-opacity=".28" stroke-width="2.2" stroke-linecap="round"/>
  </svg></div>`;
  document.body.append(car);
  const tread = car.querySelector("#tread");
  const spinners = [...car.querySelectorAll(".wheel")];
  let lastDirY = scrollY;
  const inner = car.querySelector(".mascot-inner");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const navH = () => document.querySelector("#nav")?.offsetHeight || 68;
  let stopTimer;
  function place() {
    const W = document.documentElement.clientWidth;
    const gutter = Math.max(24, (W - 1200) / 2);
    const turf = 0, kerb = 12;
    const laneStart = turf + kerb + 14, laneW = Math.max(40, gutter - laneStart - 10);
    const w = Math.min(118, Math.max(54, laneW * 0.7));
    car.style.width = w + "px";
    // left lane when driving down the page, mirrored right lane when you scroll back up
    const leftLane = laneStart + (laneW - w) / 2, rightLane = W - leftLane - w;
    car.style.left = (car.classList.contains("up") ? rightLane : leftLane) + "px";
  }
  function update() {
    car.classList.toggle("show", hero.getBoundingClientRect().bottom < navH() + 10);
    if (!reduce.matches) {
      tread.setAttribute("patternTransform", `translate(0 ${(-scrollY * 0.6) % 14})`);
      spinners.forEach((w) => { w.style.transform = `rotate(${scrollY * 1.2}deg)`; });
      if (Math.abs(scrollY - lastDirY) > 6) {
        const up = scrollY < lastDirY;
        if (up !== car.classList.contains("up")) { car.classList.toggle("up", up); place(); }
        lastDirY = scrollY;
      }
      inner.style.transform = `translateX(${(Math.sin(scrollY / 420) * 6).toFixed(1)}px)`;
      car.classList.add("moving");
      clearTimeout(stopTimer); stopTimer = setTimeout(() => car.classList.remove("moving"), 200);
    }
    window.__egoTrail?.();
  }
  let raf = 0;
  addEventListener("scroll", () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(update); }, {passive: true});
  addEventListener("resize", () => { place(); update(); });
  place(); update(); car.classList.remove("moving");
})();
