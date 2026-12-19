// RG DS Flasher web UI. Talks to the local server's /api; the session token comes from the URL hash.
const TOKEN = location.hash.slice(1);
const $ = id => document.getElementById(id);
let S = {}, disks = [], diskErr = null, sel = null, lastJobRunning = false, quitting = false;
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }
function fmt(n) { n = Number(n || 0); const u = ["B","KB","MB","GB","TB"]; let i = 0;
  while (n >= 1000 && i < u.length - 1) { n /= 1000; i++; } return i ? n.toFixed(1) + " " + u[i] : n + " B"; }

async function api(path, body) {
  const opt = { headers: { "X-Token": TOKEN } };
  if (body !== undefined) { opt.method = "POST"; opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(body); }
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || ("HTTP " + r.status));
  return j;
}

function selectedDisk() { return disks.find(d => d.id === sel && !d.problems.length) || null; }
function usableDisks() { return disks.filter(d => !d.problems.length); }
function running() { return !!(S.job && S.job.running); }
function modalOn() { return $("modal").classList.contains("on"); }

let toastTimer = 0;
function toast(msg, ms = 3200) {
  const t = $("toast"); t.textContent = msg; t.classList.add("on");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("on"), ms);
}

// ---------------------------------------------------------------- card sigils
// Each card's glyph comes from the descriptor the server derives from the id stored on the card
// (sigil.py): a shape, a hue, an inner mark, notches and a turn. Same id, same glyph, everywhere.
function poly(n, r, start) {
  return Array.from({ length: n }, (_, i) => { const a = (start + i * 360 / n) * Math.PI / 180;
    return (r * Math.cos(a)).toFixed(1) + "," + (r * Math.sin(a)).toFixed(1); }).join(" ");
}
function star(n, r1, r2) {
  return Array.from({ length: n * 2 }, (_, i) => { const r = i % 2 ? r2 : r1, a = (-90 + i * 180 / n) * Math.PI / 180;
    return (r * Math.cos(a)).toFixed(1) + "," + (r * Math.sin(a)).toFixed(1); }).join(" ");
}
function sigilSVG(sg, size = 26) {
  if (!sg) return `<svg class="sigil blank" viewBox="-50 -50 100 100" width="${size}" height="${size}" aria-hidden="true">
      <circle r="36" fill="none" stroke="currentColor" stroke-width="5" stroke-dasharray="9 8"/></svg>`;
  const c = `hsl(${sg.hue} 85% 66%)`, dark = `hsl(${sg.hue} 40% 14%)`;
  const attrs = `fill="${dark}" stroke="${c}" stroke-width="5" stroke-linejoin="round"`;
  const outer = {
    triangle: `<polygon points="${poly(3, 42, -90)}" transform="translate(0 6)" ${attrs}/>`,
    diamond: `<polygon points="${poly(4, 42, -90)}" ${attrs}/>`,
    pentagon: `<polygon points="${poly(5, 39, -90)}" transform="translate(0 2)" ${attrs}/>`,
    hex: `<polygon points="${poly(6, 38, -90)}" ${attrs}/>`,
    octagon: `<polygon points="${poly(8, 37, -67.5)}" ${attrs}/>`,
    star: `<polygon points="${star(5, 42, 21)}" transform="translate(0 4)" ${attrs}/>`,
    ring: `<circle r="36" ${attrs}/>`,
    cross: `<path d="M-12,-38 H12 V-12 H38 V12 H12 V38 H-12 V12 H-38 V-12 H-12 Z" ${attrs}/>`,
  }[sg.shape] || `<circle r="36" ${attrs}/>`;
  const mark = {
    dot: `<circle r="8" fill="${c}"/>`,
    ring: `<circle r="11" fill="none" stroke="${c}" stroke-width="4.5"/>`,
    bars: `<g fill="${c}"><rect x="-13" y="-10" width="5" height="20" rx="2"/><rect x="-2.5" y="-10" width="5" height="20" rx="2"/><rect x="8" y="-10" width="5" height="20" rx="2"/></g>`,
    rays: `<g stroke="${c}" stroke-width="4" stroke-linecap="round">${[0, 60, 120, 180, 240, 300].map(a =>
      `<line x1="0" y1="-6" x2="0" y2="-15" transform="rotate(${a})"/>`).join("")}</g>`,
    chevron: `<polyline points="-12,6 0,-7 12,6" fill="none" stroke="${c}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`,
  }[sg.mark] || "";
  const notches = Array.from({ length: sg.notches }, (_, i) =>
    `<circle cx="0" cy="-47" r="3.4" fill="${c}" transform="rotate(${(i - (sg.notches - 1) / 2) * 22})"/>`).join("");
  return `<svg class="sigil" viewBox="-50 -50 100 100" width="${size}" height="${size}" role="img" aria-label="${esc(sg.name)}"
      style="filter: drop-shadow(0 0 ${Math.max(2, size / 9)}px hsl(${sg.hue} 90% 60% / .45))">
    ${outer}<g transform="rotate(${sg.turn})">${mark}${notches}</g></svg>`;
}
function cardName(d) { return d && d.sigil ? d.sigil.name : (d ? "/dev/" + d.id : ""); }

// ---------------------------------------------------------------- sector rain: the write map
// The server sends one character per cell (image.WriteMap): . waiting, w written, z written but empty,
// v verified, y verified and empty, x mismatch. Changed cells get a falling drop that lights them up.
const MAP = { cells: "", shown: [], glow: null, drops: [], raf: 0, last: 0 };
const MAP_COLS = 64;
const CELL_COLOR = { ".": "#14221f", w: "#79e8b3", z: "#25493f", v: "#8fc8ff", y: "#2a4057", x: "#ff6f61" };
const DROP_MS = 420;

function updateMap(m) {
  const cells = m.cells || "";
  if (cells.length !== MAP.shown.length) {  // new job or page (re)load: show the state as it is
    MAP.shown = cells.split(""); MAP.glow = new Float32Array(cells.length); MAP.drops = [];
  } else if (cells !== MAP.cells) {
    const now = performance.now();
    for (let i = 0; i < cells.length; i++) {
      if (cells[i] === MAP.cells[i]) continue;
      if (cells[i] === ".") { MAP.shown[i] = "."; MAP.glow[i] = 0; continue; }  // a new flash starting over
      if (cells[i] === "x" || reduceMotion()) { MAP.shown[i] = cells[i]; MAP.glow[i] = 1; continue; }
      MAP.drops.push({ i, to: cells[i], t0: now + Math.random() * 160 });
    }
    // fast stretches (empty regions, verify) change many cells at once: keep the map close to the truth
    while (MAP.drops.length > 48) { const dr = MAP.drops.shift(); MAP.shown[dr.i] = dr.to; MAP.glow[dr.i] = .6; }
  }
  MAP.cells = cells;
  kickMap();
}
function kickMap() { if (!MAP.raf) MAP.raf = requestAnimationFrame(drawMap); }
function drawMap(t) {
  MAP.raf = 0;
  const cv = $("map"), n = MAP.shown.length;
  if (!n || cv.offsetParent === null) return;
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, rows = Math.ceil(n / MAP_COLS);
  const gap = W > 500 ? 2 : 1, cell = (W - gap * (MAP_COLS - 1)) / MAP_COLS, H = rows * cell + gap * (rows - 1);
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.height = H + "px";
  }
  const g = cv.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  const dt = MAP.last ? Math.min(t - MAP.last, 100) : 16; MAP.last = t;
  let busy = false;
  // land drops whose fall is over
  MAP.drops = MAP.drops.filter(dr => {
    if (t - dr.t0 < DROP_MS) return true;
    MAP.shown[dr.i] = dr.to; MAP.glow[dr.i] = 1; return false;
  });
  for (let i = 0; i < n; i++) {
    const x = (i % MAP_COLS) * (cell + gap), y = Math.floor(i / MAP_COLS) * (cell + gap), ch = MAP.shown[i];
    g.fillStyle = CELL_COLOR[ch] || CELL_COLOR["."];
    g.fillRect(x, y, cell, cell);
    if (ch === ".") { g.fillStyle = "rgba(121,232,179,.05)"; g.fillRect(x + cell * .3, y + cell * .3, cell * .4, cell * .4); }
    const gl = MAP.glow[i];
    if (gl > .01) {
      busy = true;
      g.fillStyle = `rgba(255,255,255,${(gl * .75).toFixed(3)})`; g.fillRect(x, y, cell, cell);
      g.shadowColor = CELL_COLOR[ch]; g.shadowBlur = 14 * gl; g.fillStyle = CELL_COLOR[ch];
      g.fillRect(x, y, cell, cell); g.shadowBlur = 0;
      MAP.glow[i] = ch === "x" ? Math.max(.35, gl * Math.exp(-dt / 900)) : gl * Math.exp(-dt / 260);
    }
  }
  // falling drops: a short streak from above the cell down into it
  for (const dr of MAP.drops) {
    const a = (t - dr.t0) / DROP_MS; if (a < 0) { busy = true; continue; }
    const x = (dr.i % MAP_COLS) * (cell + gap) + cell / 2, yEnd = Math.floor(dr.i / MAP_COLS) * (cell + gap) + cell / 2;
    const yStart = Math.max(-cell * 3, yEnd - cell * 6), y = yStart + (yEnd - yStart) * a * a;
    const grad = g.createLinearGradient(0, y - cell * 2.5, 0, y);
    const col = dr.to === "z" || dr.to === "y" ? "rgba(121,232,179," : dr.to === "v" ? "rgba(143,200,255," : "rgba(180,255,220,";
    grad.addColorStop(0, col + "0)"); grad.addColorStop(1, col + (dr.to === "z" || dr.to === "y" ? ".35)" : ".95)"));
    g.fillStyle = grad; g.fillRect(x - Math.max(1, cell * .18), y - cell * 2.5, Math.max(2, cell * .36), cell * 2.5);
    busy = true;
  }
  if (busy) kickMap(); else MAP.last = 0;
}
function mapMeta(m) {
  const has = ch => (m.cells || "").includes(ch);
  const key = (col, label) => `<span class="key"><i style="background:${col}"></i>${label}</span>`;
  let left = key(CELL_COLOR.w, "data") + key(CELL_COLOR.z, "empty");
  if (has("v") || has("y")) left += key(CELL_COLOR.v, "verified");
  if (has("x")) left += key(CELL_COLOR.x, "doesn't match");
  const right = m.card && !has("x") ? `${fmt(m.image)} image · ${fmt(m.card)} card: STORAGE grows into the rest on first boot`
                                    : `${fmt(m.image)} image` + (m.card ? ` · ${fmt(m.card)} card` : "");
  return `<span>${left}</span><span>${esc(right)}</span>`;
}

// ---------------------------------------------------------------- the lid
// Closed when no usable card is in the reader. Plugging one in swings it open; taking it out (or the app
// ejecting it after a job) closes it again, and the back of the lid shows how the last job went.
const LID = { open: true, init: false, prev: null };
function lidHeight() { return $("lidfront").offsetHeight; }
function setLid(open, animate = true) {
  if (LID.init && LID.open === open) return;
  if (open && quitting) return;  // the app has stopped: the lid stays shut
  const dev = $("device"), bottom = $("bottom"), first = !LID.init;
  LID.init = true; LID.open = open;
  const still = first || !animate || reduceMotion();
  if (still) dev.classList.add("still");
  if (open) {
    bottom.style.height = bottom.scrollHeight + "px"; bottom.classList.add("anim");
    dev.classList.remove("closed");
    const done = () => { bottom.style.height = ""; bottom.classList.remove("anim"); };
    if (still) done(); else {
      setTimeout(done, 950);
      dev.classList.remove("booting"); void dev.offsetWidth; dev.classList.add("booting");
      setTimeout(() => dev.classList.remove("booting"), 1300);
    }
  } else {
    const H = lidHeight();
    dev.style.setProperty("--lid-h", H + "px");
    bottom.style.height = bottom.offsetHeight + "px"; void bottom.offsetHeight;
    dev.classList.add("closed");
    bottom.style.height = (H + 12) + "px";  // the base's edge peeks out under the lid
  }
  $("bottom").inert = !open; $("lidfront").inert = !open; $("lidback").inert = open; $("hinge").inert = !open;
  if (still) requestAnimationFrame(() => requestAnimationFrame(() => dev.classList.remove("still")));
  if (open && MAP.shown.length) setTimeout(kickMap, still ? 0 : 950);
}
function lidAuto() {
  const n = usableDisks().length;
  if (LID.prev === null) setLid(n > 0 || running(), false);
  else if (running() && !LID.open) setLid(true);
  else if (LID.prev === 0 && n > 0) {
    setLid(true);
    const d = usableDisks()[0];
    toast(n === 1 ? (d.sigil ? `Card in: ${d.sigil.name}` : `Card in: /dev/${d.id}`) : `${n} cards in`);
  } else if (LID.prev > 0 && n === 0 && !running() && !modalOn()) setLid(false);
  LID.prev = n;
}
function renderLid(job) {
  const d = usableDisks()[0];
  let glyph, title, sub = "", cls = "", hint = PAD.idx != null ? "Press A or Start to open" : "Click to open";
  if (quitting) {
    glyph = `<svg viewBox="-20 -20 40 40" width="40" height="40" aria-hidden="true" fill="none" stroke="#7f9a93"
      stroke-width="3" stroke-linecap="round"><path d="M-8.5,-10.5 A13,13 0 1,0 8.5,-10.5"/><path d="M0,-15 V-2"/></svg>`;
    title = "Stopped"; sub = "RG DS Flasher has quit. You can close this tab."; hint = "Run rgds-flasher to start it again";
  } else if (d) {
    glyph = sigilSVG(d.sigil, 56); title = d.sigil ? d.sigil.name : "/dev/" + d.id;
    sub = d.sigil ? `In the reader as /dev/${d.id}` : "In the reader"; cls = "ok";
  } else if (job && job.done) {
    glyph = sigilSVG(job.sigil, 56); title = job.ok ? "Done" : "Didn't finish"; cls = job.ok ? "ok" : "err";
    sub = (job.sigil ? job.sigil.name + ": " : "") + (job.message || "");
  } else {
    glyph = `<svg viewBox="0 0 40 40" width="44" height="44" aria-hidden="true"><path d="M6 31h28" stroke="#3b4d4a" stroke-width="3" stroke-linecap="round"/>
      <g class="slot-card"><path d="M13 3h11l4 4v4l-2 2v8H13z" fill="#16241f" stroke="#79e8b3" stroke-width="2" stroke-linejoin="round"/>
      <path d="M16 6v3M19 6v3M22 6v3" stroke="#79e8b3" stroke-width="1.5" stroke-linecap="round"/></g></svg>`;
    title = "Insert a microSD card"; sub = "The lid opens when the card reader sees it.";
  }
  const key = glyph + title + sub + cls + hint;
  if ($("lidback").dataset.key === key) return;
  $("lidback").dataset.key = key;
  $("lidglyph").innerHTML = glyph;
  $("lidtitle").textContent = title; $("lidtitle").className = cls;
  $("lidsub").textContent = sub;
  $("lidhint").textContent = hint;
}

// ---------------------------------------------------------------- render
function render() {
  const busy = running();
  const job = (uiError && !busy) ? { kind: "", phase: "error", message: uiError, done: true, ok: false,
                                      log: (S.job && S.job.log) || [], sigil: S.job && S.job.sigil } : S.job;
  // top screen
  const led = $("led"); led.className = "led" + (busy ? " busy" : (job && job.done && !job.ok ? " err" : ""));
  const st = $("status"); st.className = "status";
  const bar = $("bar"); bar.className = "bar";
  const map = job && job.kind === "flash" && job.map;
  $("mapwrap").classList.toggle("hidden", !map); $("mapmeta").classList.toggle("hidden", !map);
  bar.classList.toggle("hidden", !!map);
  if (map) { updateMap(map); const mm = mapMeta(map); if ($("mapmeta").innerHTML !== mm) $("mapmeta").innerHTML = mm; }
  if (job) {
    const phaseNames = { starting: "Starting", download: "Downloading", write: "Writing", verify: "Verifying",
                         repair: "Repairing", scan: "Reading card", backup: "Backing up", config: "Boot config", copy: "Copying games", check: "Checking",
                         done: "Finished", error: "Error" };
    $("phase").textContent = (job.kind ? job.kind + " · " : "") + (phaseNames[job.phase] || job.phase);
    st.textContent = job.message || "";
    if (job.done) st.classList.add(job.ok ? "ok" : "err");
    const f = job.done && job.ok ? 1 : (job.fraction || 0);
    $("fill").style.width = (f * 100).toFixed(1) + "%";
    $("pct").textContent = busy || job.ok ? Math.round(f * 100) + "%" : "";
    if (job.phase === "verify") bar.classList.add("verify");
    if (job.done && !job.ok) bar.classList.add("err");
    $("barleft").textContent = busy ? "Don't remove the card" : (job.ok ? "All good" : "");
    const log = $("log"), atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 30;
    const text = (job.log || []).join("\n");
    if (log.textContent !== text) { log.textContent = text; if (atBottom) log.scrollTop = log.scrollHeight; }
  } else {
    $("phase").textContent = "Ready";
    st.textContent = S.image ? "Pick your card: A flashes, B repairs, Y backs up, X copies games."
                             : "Download the image to get started, or pick your card to repair it or copy games.";
  }
  renderLid(job);
  // image panel
  const rel = S.release, img = S.image;
  let h = "";
  if (rel) h += `<div class="name">${esc(rel.name)}</div><div class="muted">ROCKNIX ${esc(rel.tag)} · ${esc(rel.published)} · ${fmt(rel.size)}</div>`;
  else if (S.release_error) h += `<div class="muted">${esc(S.release_error)}</div>`;
  else h += `<span class="muted">Checking GitHub for the latest ROCKNIX…</span>`;
  if (img) h += `<div class="mt6"><span class="chip ok">READY</span><span class="muted">${esc(img.label)}</span></div>`;
  else if (rel) h += `<div class="mt6"><span class="chip warn">NOT DOWNLOADED</span></div>`;
  $("imginfo").innerHTML = h;
  $("dl").disabled = busy || !rel || (img && img.source === "download");
  $("dl").textContent = img && img.source === "download" ? "Downloaded" : "Download";
  $("relrefresh").disabled = busy; $("uselocal").disabled = busy;
  const rs = $("relsel"), rels = S.releases || [];
  const relHtml = rels.length ? rels.map((r, i) => `<option value="${esc(r.tag)}">${esc(r.tag)}${i === 0 ? " (latest)" : ""}</option>`).join("")
                              : `<option>${rel ? esc(rel.tag) : "…"}</option>`;
  if (rs.dataset.html !== relHtml) { rs.innerHTML = relHtml; rs.dataset.html = relHtml; }
  if (rel && document.activeElement !== rs) rs.value = rel.tag;
  rs.disabled = busy || !rels.length;
  const ds = $("devsel"), devHtml = (S.devices || []).map(x => `<option value="${esc(x.id)}">${esc(x.name)}</option>`).join("");
  if (ds.dataset.html !== devHtml) { ds.innerHTML = devHtml; ds.dataset.html = devHtml; }
  if (S.device && document.activeElement !== ds) ds.value = S.device.id;
  ds.disabled = busy;
  // disks
  const box = $("disks");
  let boxHtml;
  if (diskErr) boxHtml = `<div class="empty">${esc(diskErr)}</div>`;
  else if (!disks.length) boxHtml = `<div class="empty">No external disks found. Plug in the card reader with the SD card.</div>`;
  else boxHtml = disks.map(d => {
    const bad = d.problems.length > 0;
    const chips = (d.rocknix ? `<span class="chip ok">ROCKNIX</span>` : "") +
      d.warnings.map(w => `<span class="chip warn">${esc(w)}</span>`).join("") +
      d.problems.map(p => `<span class="chip bad">${esc(p)}</span>`).join("");
    const parts = d.parts.map(p => `${esc(p.id)} ${esc(p.name || p.content)} ${fmt(p.size)}`).join(" · ");
    const name = d.sigil ? `<span class="dtext"><b>${esc(d.sigil.name)}</b><span class="dev">/dev/${esc(d.id)} · ${fmt(d.size)}</span></span>`
                         : `<span class="dtext"><span>/dev/${esc(d.id)} · ${fmt(d.size)}</span></span>`;
    return `<button class="disk${d.id === sel && !bad ? " sel" : ""}" data-id="${esc(d.id)}" ${bad || busy ? "disabled" : ""}>
      <div class="row1"><span class="dname">${bad ? "" : sigilSVG(d.sigil, 30)}${name}</span><span class="muted">${esc(d.media)}</span></div>
      <div class="parts">${parts || "no partitions"}</div><div>${chips}</div></button>`;
  }).join("");
  if (box.dataset.html !== boxHtml) {  // keep focus (controller and keyboard) across polls
    const focusId = document.activeElement && document.activeElement.closest && document.activeElement.closest(".disk")
      ? document.activeElement.dataset.id : null;
    box.innerHTML = boxHtml; box.dataset.html = boxHtml;
    box.querySelectorAll(".disk").forEach(b => b.onclick = () => { sel = b.dataset.id; render(); });
    if (focusId) { const b = box.querySelector(`.disk[data-id="${CSS.escape(focusId)}"]`); if (b) b.focus(); }
  }
  // actions
  const d = selectedDisk();
  $("flash").disabled = busy || !d || !img;
  $("repair").disabled = busy || !d || !d.rocknix || !S.e2fsck;
  $("refresh").disabled = busy; $("verify").disabled = busy;
  $("backup").disabled = busy || !d || !d.rocknix || !S.e2fsck;
  const dev = S.device || {}, bl = $("bootline");
  if (!d || !d.fat_part) bl.innerHTML = "";
  else if (!d.boot_mounted) bl.innerHTML = `Boot config: not readable (drive not mounted).
      <button class="btn ghost xs" id="fixboot" ${busy ? "disabled" : ""}>Set for ${esc(dev.name)}</button>`;
  else if (d.boot_dtb === dev.dtb) bl.innerHTML = `Boot config: <span class="chip ok">${esc(dev.name.toUpperCase())}</span>`;
  else bl.innerHTML = `Boot config: <span class="chip warn">SET FOR ${esc((d.boot_device || "UNKNOWN").toUpperCase())}</span>
      <button class="btn ghost xs" id="fixboot" ${busy ? "disabled" : ""}>Fix: set for ${esc(dev.name)}</button>`;
  const fb = $("fixboot"); if (fb) fb.onclick = () => act("/api/fixboot", { disk: d.id, size: d.size });
  const sl = $("sigline");
  const sigHtml = d && d.rocknix && d.boot_mounted && !d.sigil
    ? `Sigil: none yet <button class="btn ghost xs" id="givesigil" ${busy ? "disabled" : ""}>Give this card a sigil</button>` : "";
  if (sl.dataset.html !== sigHtml + busy) {
    sl.innerHTML = sigHtml; sl.dataset.html = sigHtml + busy;
    const gs = $("givesigil"); if (gs) gs.onclick = () => giveSigil(d);
  }
  const cc = d && S.card_contents && S.card_contents[d.id];
  if (!d || !d.rocknix) $("oncard").innerHTML = "";
  else if (!cc) $("oncard").innerHTML = `Games on this card: not read yet. <button class="btn ghost xs" id="scan" ${busy || !S.e2fsck ? "disabled" : ""}>See what's on it</button>`;
  else $("oncard").innerHTML = `On this card: ${cc.files} file(s), ${fmt(cc.bytes)}` +
      `<div class="ggroups">${cc.systems.length ? cc.systems.map(x => `<div class="sys"><b>${esc(x.name)}</b> <span>${x.files} · ${fmt(x.bytes)}</span></div>`).join("") : '<span>No games yet.</span>'}</div>`;
  const sc = $("scan"); if (sc) sc.onclick = () => act("/api/scan", { disk: d.id, size: d.size });
  let hint = "";
  if (S.platform && S.platform !== "darwin") hint = "This only works on macOS.";
  else if (!d) hint = "Select the SD card under Card.";
  else if (!S.e2fsck) hint = "Repair needs e2fsprogs. In Terminal: brew install e2fsprogs";
  else if (!d.rocknix) hint = "This card has no ROCKNIX partitions, so it can only be flashed.";
  else hint = "B repairs the card without erasing it (try it first if it stopped booting). Y backs up its games to ~/RG DS Backups.";
  $("hint").textContent = hint;
  // games
  if (G.error) $("gdir").innerHTML = `<div class="name">${esc(G.dir)}</div><div class="muted">${esc(G.error)}</div>`;
  else if (!G.dir) $("gdir").innerHTML = `<span class="muted">No games folder chosen yet. Use one subfolder per system (nds, gba, snes, psx…) or loose files like .nds/.gba.</span>`;
  else $("gdir").innerHTML = `<div class="name">${esc(G.dir)}</div><div class="muted">${G.files} file(s), ${fmt(G.bytes)}` +
      (G.unknown ? ` · ${G.unknown} loose file(s) of an unknown type skipped (e.g. ${esc(G.unknown_examples[0])})` : "") + `</div>`;
  $("ggroups").innerHTML = (G.groups || []).map(g =>
    `<div class="sys${g.how === "extension" ? " ext" : ""}" title="${g.how === "extension" ? "Loose files sorted by extension" : "Subfolder"}"><b>${esc(g.name)}</b> <span>${g.files} · ${fmt(g.bytes)}</span></div>`).join("");
  $("gpick").disabled = busy; $("grescan").disabled = busy || !G.dir; $("gusepath").disabled = busy;
  $("greveal").disabled = !G.dir || !!G.error;
  $("gcopy").disabled = busy || !d || !d.rocknix || !S.e2fsck || !G.files;
  let gh = "";
  if (!S.e2fsck) gh = "Needs e2fsprogs: brew install e2fsprogs";
  else if (!G.dir || !G.files) gh = "Choose the folder where you keep your games.";
  else if (!d) gh = "Select the card above.";
  else if (!d.rocknix) gh = "Flash the card and boot it once in the RG DS first.";
  else gh = "Only adds what isn't on the card yet. Nothing on the card is deleted.";
  $("ghint").textContent = gh;
  const lb = S.last_backup;
  const lbHtml = lb ? `Latest backup: ${esc(lb.when)} · ${lb.files} file(s), ${fmt(lb.bytes)}
      <button class="btn ghost xs" id="usebk" ${busy ? "disabled" : ""}>Use as games folder</button>
      <button class="btn ghost xs" id="showbk">Show in Finder</button>` : "";
  if ($("lastbk").dataset.html !== lbHtml) {
    $("lastbk").innerHTML = lbHtml; $("lastbk").dataset.html = lbHtml;
    if (lb) { $("usebk").onclick = () => gact("/api/games/use-backup"); $("showbk").onclick = () => gact("/api/backup/reveal"); }
  }
}
let G = {};
async function loadGames() { try { G = await api("/api/games"); } catch (e) { G = { error: e.message }; } }
async function gact(path, body) { uiError = null; try { await api(path, body || {}); } catch (e) { uiError = e.message; } await loadGames(); render(); }

async function loadState() { try { S = await api("/api/state"); } catch (e) { S.release_error = e.message; } }
async function loadDisks() {
  try { const r = await api("/api/disks"); disks = r.disks || []; diskErr = r.error || null; }
  catch (e) { diskErr = e.message; }
  if (sel && !disks.some(d => d.id === sel && !d.problems.length)) sel = null;
  if (!sel) { const auto = disks.filter(d => d.rocknix && !d.problems.length); if (auto.length === 1) sel = auto[0].id; }
}
let uiError = null;
function showError(msg) { uiError = msg; render(); }
async function act(path, body) { uiError = null; try { S = await api(path, body || {}); } catch (e) { uiError = e.message; } render(); }
async function giveSigil(d) {
  await act("/api/sigil", { disk: d.id, size: d.size });
  await loadDisks(); render();
  const nd = disks.find(x => x.id === d.id);
  if (nd && nd.sigil) toast(`Meet ${nd.sigil.name}. That's this card from now on.`, 4200);
}

$("dl").onclick = () => act("/api/download");
$("relsel").onchange = () => act("/api/release/select", { tag: $("relsel").value });
$("devsel").onchange = () => act("/api/device", { id: $("devsel").value });
$("relrefresh").onclick = () => act("/api/release");
$("uselocal").onclick = () => act("/api/local", { path: $("localpath").value });
$("refresh").onclick = async () => { await loadDisks(); lidAuto(); render(); };
$("gpick").onclick = () => gact("/api/games/pick");
$("gusepath").onclick = () => gact("/api/games/dir", { path: $("gpath").value });
$("greveal").onclick = () => gact("/api/games/reveal");
$("grescan").onclick = async () => { await loadGames(); render(); };
$("gcopy").onclick = () => { const d = selectedDisk(); if (d) act("/api/games/copy", { disk: d.id, size: d.size }); };
$("repair").onclick = () => { const d = selectedDisk(); if (d) act("/api/repair", { disk: d.id, size: d.size }); };
$("backup").onclick = () => { const d = selectedDisk(); if (d) act("/api/backup", { disk: d.id, size: d.size }); };
$("lidback").onclick = () => setLid(true);
$("hinge").onclick = () => { if (!running()) setLid(false); };
window.addEventListener("resize", () => {
  if (LID.open) return;
  const H = lidHeight(); $("device").style.setProperty("--lid-h", H + "px"); $("bottom").style.height = (H + 12) + "px";
});

// ---------------------------------------------------------------- erase confirmation and the hold-to-erase ritual
function backupChosen() { return $("mbackup").style.display !== "none" && $("mdobackup").checked; }
function syncGoLabel() { $("mgolabel").textContent = backupChosen() ? "Hold to back up, then erase" : "Hold to erase & flash"; }
function canGo() { const d = selectedDisk(); return !!d && $("mconfirm").value.trim() === d.id; }
$("mdobackup").onchange = syncGoLabel;
$("flash").onclick = () => {
  const d = selectedDisk(); if (!d) return;
  const who = d.sigil ? `<b>${esc(d.sigil.name)}</b> (/dev/${esc(d.id)}, ${fmt(d.size)}${d.media ? ", " + esc(d.media) : ""})`
                      : `<b>/dev/${esc(d.id)}</b> (${fmt(d.size)}${d.media ? ", " + esc(d.media) : ""})`;
  $("msigil").innerHTML = sigilSVG(d.sigil, 54);
  $("mname").textContent = d.sigil ? `${d.sigil.name} keeps its sigil after the flash.` : "This card gets a sigil when it's flashed.";
  $("mtext").innerHTML = `Everything on ${who} will be erased and replaced with <b>${esc(S.image.name)}</b>, set up to boot on the <b>${esc((S.device || {}).name || "")}</b>.`;
  $("mdisk").textContent = d.id; $("mconfirm").value = ""; $("mgo").disabled = true;
  const cc = S.card_contents && S.card_contents[d.id];
  $("mbackup").style.display = d.rocknix ? "" : "none";
  $("mdobackup").checked = !!(d.rocknix && S.e2fsck); $("mdobackup").disabled = !S.e2fsck;
  $("mbackuptext").textContent = !S.e2fsck ? "Needs e2fsprogs (brew install e2fsprogs)."
    : "Copies every system folder with games in it, plus ROCKNIX's settings, to ~/RG DS Backups, and checks the copy. If anything goes wrong, nothing is erased." +
      (cc ? ` Last read: ${cc.files} file(s), ${fmt(cc.bytes)}.` : "");
  syncGoLabel(); cancelCharge();
  $("modal").classList.add("on"); setTimeout(() => $("mconfirm").focus(), 30);
};
function closeModal() { cancelCharge(); $("modal").classList.remove("on"); }
$("mconfirm").oninput = () => { $("mgo").disabled = !canGo(); if (!canGo()) cancelCharge(); };
$("mcancel").onclick = closeModal;

const HOLD_MS = 1600;
let charge = null;
function startCharge(src) {
  if (charge || !canGo()) return;
  charge = { src, t0: performance.now() };
  $("mgo").classList.add("charging"); rumble(60, .2, .1);
  const step = () => {
    if (!charge) return;
    const f = Math.min((performance.now() - charge.t0) / HOLD_MS, 1);
    $("mgo").style.setProperty("--charge", f.toFixed(3));
    if (f >= 1) { charge = null; $("mgo").classList.remove("charging"); go(); return; }
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
function cancelCharge(src) {
  if (!charge || (src && charge.src !== src)) return;
  charge = null; $("mgo").classList.remove("charging"); $("mgo").style.setProperty("--charge", 0);
}
function go() {
  const d = selectedDisk(); if (!d || !canGo()) return;
  rumble(260, 1, .8);
  const body = { disk: d.id, size: d.size, confirm: $("mconfirm").value.trim(), verify: $("verify").checked,
                 backup: backupChosen() };
  $("modal").classList.remove("on"); $("mgo").style.setProperty("--charge", 0);
  act("/api/flash", body);
}
$("mgo").addEventListener("pointerdown", e => { if (e.button === 0) { $("mgo").setPointerCapture(e.pointerId); startCharge("pointer"); } });
["pointerup", "pointercancel", "lostpointercapture"].forEach(ev => $("mgo").addEventListener(ev, () => cancelCharge("pointer")));
$("mgo").addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); startCharge("key"); } });
$("mgo").addEventListener("keyup", e => { if (e.key === "Enter" || e.key === " ") cancelCharge("key"); });
$("mgo").addEventListener("click", e => e.preventDefault());
$("mconfirm").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); startCharge("key"); } });
$("mconfirm").addEventListener("keyup", e => { if (e.key === "Enter") cancelCharge("key"); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && modalOn()) closeModal(); });

$("quit").onclick = async () => {
  try { await api("/api/quit", {}); } catch (e) { showError(e.message); return; }
  quitting = true;
  $("led").className = "led off"; $("device").classList.add("quit");
  renderLid(S.job); setLid(false);
  $("lidback").disabled = true;  // nothing to open any more, but its message stays readable
};

// ---------------------------------------------------------------- controllers
// Any controller the browser sees drives the app. Face buttons follow the RG DS layout by position
// (A right, B bottom, X top, Y left), so they match the letters on screen whatever is printed on the pad.
const PAD = { idx: null, prev: [], raf: 0 };
const FACE = { 1: "A", 0: "B", 3: "X", 2: "Y" };
const ACTION_BTN = { A: "flash", B: "repair", X: "gcopy", Y: "backup" };
function pad() { return PAD.idx != null ? (navigator.getGamepads() || [])[PAD.idx] : null; }
function rumble(ms, strong, weak) {
  const gp = pad(), act = gp && gp.vibrationActuator;
  if (act && act.playEffect) act.playEffect("dual-rumble", { duration: ms, strongMagnitude: strong, weakMagnitude: weak }).catch(() => {});
}
window.addEventListener("gamepadconnected", e => {
  PAD.idx = e.gamepad.index; PAD.prev = e.gamepad.buttons.map(b => b.pressed);
  document.body.classList.add("pad");
  toast("Controller ready: A right · B bottom · X top · Y left, like the RG DS", 4200);
  $("lidback").dataset.key = ""; render();
  if (!PAD.raf) PAD.raf = requestAnimationFrame(padLoop);
});
window.addEventListener("gamepaddisconnected", e => {
  if (e.gamepad.index !== PAD.idx) return;
  PAD.idx = null; cancelCharge("pad"); document.body.classList.remove("pad"); toast("Controller disconnected");
  $("lidback").dataset.key = ""; render();
});
document.addEventListener("pointerdown", () => document.body.classList.remove("pad"));
function padLoop() {
  PAD.raf = 0;
  const gp = pad(); if (!gp) return;
  const now = gp.buttons.map(b => b.pressed);
  const ax = gp.axes || [], dz = .6;  // left stick works as a d-pad
  now[100] = ax[1] < -dz; now[101] = ax[1] > dz; now[102] = ax[0] < -dz; now[103] = ax[0] > dz;
  now.forEach((p, i) => { if (p && !PAD.prev[i]) padDown(i); else if (!p && PAD.prev[i]) padUp(i); });
  PAD.prev = now;
  PAD.raf = requestAnimationFrame(padLoop);
}
function focusables() {
  const root = modalOn() ? $("modal") : document;
  return [...root.querySelectorAll("button, select, input, summary")]
    .filter(el => !el.disabled && el.offsetParent !== null && !el.closest("[inert]"));
}
function moveFocus(dir) {
  const list = focusables(); if (!list.length) return;
  const i = list.indexOf(document.activeElement);
  const next = list[i < 0 ? (dir > 0 ? 0 : list.length - 1) : (i + dir + list.length) % list.length];
  next.focus(); next.scrollIntoView({ block: "nearest", behavior: reduceMotion() ? "auto" : "smooth" });
}
function press(id) {
  const b = $(id); if (!b || b.disabled) return false;
  b.classList.add("pressed"); setTimeout(() => b.classList.remove("pressed"), 140);
  b.click(); return true;
}
function padDown(i) {
  document.body.classList.add("pad");
  const face = FACE[i];
  if (modalOn()) {
    if (face === "A") startCharge("pad");
    else if (face === "B") closeModal();
    else if (i === 12 || i === 14 || i === 100 || i === 102) moveFocus(-1);
    else if (i === 13 || i === 15 || i === 101 || i === 103) moveFocus(1);
    return;
  }
  if (!LID.open) { if (face === "A" || i === 9) { setLid(true); rumble(80, .3, .2); } return; }
  if (face) { if (!press(ACTION_BTN[face])) rumble(40, 0, .3); return; }
  if (i === 4 || i === 5) {  // L / R: pick the previous / next card
    const list = usableDisks(); if (!list.length) return;
    const k = list.findIndex(d => d.id === sel);
    sel = list[(k + (i === 5 ? 1 : -1) + list.length) % list.length].id;
    render(); toast(`Selected ${cardName(selectedDisk())}`, 1600);
  } else if (i === 8) press("refresh");
  else if (i === 9) {  // Start: activate whatever has focus
    const el = document.activeElement;
    if (el && el.tagName === "SELECT") {
      el.selectedIndex = (el.selectedIndex + 1) % el.options.length; el.dispatchEvent(new Event("change"));
    } else if (el && el !== document.body) el.click();
  } else if (i === 12 || i === 14 || i === 100 || i === 102) moveFocus(-1);
  else if (i === 13 || i === 15 || i === 101 || i === 103) moveFocus(1);
}
function padUp(i) { if (FACE[i] === "A") cancelCharge("pad"); }

// ---------------------------------------------------------------- polling
let tick = 0;
async function loop() {
  if (quitting) return;
  await loadState();
  const nowRunning = running();
  if (tick % 5 === 0 || (lastJobRunning && !nowRunning)) { await loadDisks(); lidAuto(); }
  if (lastJobRunning && !nowRunning && S.job) rumble(S.job.ok ? 180 : 600, S.job.ok ? .5 : 1, S.job.ok ? .9 : .4);
  lastJobRunning = nowRunning; tick++;
  if (!modalOn() || nowRunning) render();
  setTimeout(loop, nowRunning ? 500 : 1000);
}
(async () => { await Promise.all([loadDisks(), loadGames(), loadState()]); render(); lidAuto(); loop(); })();
