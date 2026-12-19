// RG DS Flasher web UI. Talks to the local server's /api; the session token comes from the URL hash.
const TOKEN = location.hash.slice(1);
const $ = id => document.getElementById(id);
let S = {}, disks = [], diskErr = null, sel = null, lastJobRunning = false, quitting = false;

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
function running() { return !!(S.job && S.job.running); }

function render() {
  const busy = running();
  const job = (uiError && !busy) ? { kind: "", phase: "error", message: uiError, done: true, ok: false,
                                      log: (S.job && S.job.log) || [] } : S.job;
  // top screen
  const led = $("led"); led.className = "led" + (busy ? " busy" : (job && job.done && !job.ok ? " err" : ""));
  const st = $("status"); st.className = "status";
  const bar = $("bar"); bar.className = "bar";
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
  if (diskErr) box.innerHTML = `<div class="empty">${esc(diskErr)}</div>`;
  else if (!disks.length) box.innerHTML = `<div class="empty">No external disks found. Plug in the card reader with the SD card.</div>`;
  else box.innerHTML = disks.map(d => {
    const bad = d.problems.length > 0;
    const chips = (d.rocknix ? `<span class="chip ok">ROCKNIX</span>` : "") +
      d.warnings.map(w => `<span class="chip warn">${esc(w)}</span>`).join("") +
      d.problems.map(p => `<span class="chip bad">${esc(p)}</span>`).join("");
    const parts = d.parts.map(p => `${esc(p.id)} ${esc(p.name || p.content)} ${fmt(p.size)}`).join(" · ");
    return `<button class="disk${d.id === sel && !bad ? " sel" : ""}" data-id="${esc(d.id)}" ${bad || busy ? "disabled" : ""}>
      <div class="row1"><span>/dev/${esc(d.id)} · ${fmt(d.size)}</span><span class="muted">${esc(d.media)}</span></div>
      <div class="parts">${parts || "no partitions"}</div><div>${chips}</div></button>`;
  }).join("");
  box.querySelectorAll(".disk").forEach(b => b.onclick = () => { sel = b.dataset.id; render(); });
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
  const gdef = $("gdefault"); gdef.classList.toggle("hidden", !(S.default_games_dir && G.dir !== S.default_games_dir));
  gdef.disabled = busy;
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
  $("lastbk").innerHTML = lb ? `Latest backup: ${esc(lb.when)} · ${lb.files} file(s), ${fmt(lb.bytes)}
      <button class="btn ghost xs" id="usebk" ${busy ? "disabled" : ""}>Use as games folder</button>
      <button class="btn ghost xs" id="showbk">Show in Finder</button>` : "";
  if (lb) { $("usebk").onclick = () => gact("/api/games/use-backup"); $("showbk").onclick = () => gact("/api/backup/reveal"); }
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

$("dl").onclick = () => act("/api/download");
$("relsel").onchange = () => act("/api/release/select", { tag: $("relsel").value });
$("devsel").onchange = () => act("/api/device", { id: $("devsel").value });
$("relrefresh").onclick = () => act("/api/release");
$("uselocal").onclick = () => act("/api/local", { path: $("localpath").value });
$("refresh").onclick = async () => { await loadDisks(); render(); };
$("gpick").onclick = () => gact("/api/games/pick");
$("gusepath").onclick = () => gact("/api/games/dir", { path: $("gpath").value });
$("gdefault").onclick = () => gact("/api/games/default");
$("greveal").onclick = () => gact("/api/games/reveal");
$("grescan").onclick = async () => { await loadGames(); render(); };
$("gcopy").onclick = () => { const d = selectedDisk(); if (d) act("/api/games/copy", { disk: d.id, size: d.size }); };
$("repair").onclick = () => { const d = selectedDisk(); if (d) act("/api/repair", { disk: d.id, size: d.size }); };
$("backup").onclick = () => { const d = selectedDisk(); if (d) act("/api/backup", { disk: d.id, size: d.size }); };
function syncGoLabel() { $("mgolabel").textContent = ($("mbackup").style.display !== "none" && $("mdobackup").checked) ? "Back up, then erase & flash" : "Erase & flash"; }
$("mdobackup").onchange = syncGoLabel;
$("flash").onclick = () => {
  const d = selectedDisk(); if (!d) return;
  $("mtext").innerHTML = `Everything on <b>/dev/${esc(d.id)}</b> (${fmt(d.size)}${d.media ? ", " + esc(d.media) : ""}) will be erased and replaced with <b>${esc(S.image.name)}</b>, set up to boot on the <b>${esc((S.device || {}).name || "")}</b>.`;
  $("mdisk").textContent = d.id; $("mconfirm").value = ""; $("mgo").disabled = true;
  const cc = S.card_contents && S.card_contents[d.id];
  $("mbackup").style.display = d.rocknix ? "" : "none";
  $("mdobackup").checked = !!(d.rocknix && S.e2fsck); $("mdobackup").disabled = !S.e2fsck;
  $("mbackuptext").textContent = !S.e2fsck ? "Needs e2fsprogs (brew install e2fsprogs)."
    : "Copies every system folder with games in it, plus ROCKNIX's settings, to ~/RG DS Backups, and checks the copy. If anything goes wrong, nothing is erased." +
      (cc ? ` Last read: ${cc.files} file(s), ${fmt(cc.bytes)}.` : "");
  syncGoLabel();
  $("modal").classList.add("on"); setTimeout(() => $("mconfirm").focus(), 30);
};
$("mconfirm").oninput = () => { const d = selectedDisk(); $("mgo").disabled = !d || $("mconfirm").value.trim() !== d.id; };
$("mcancel").onclick = () => $("modal").classList.remove("on");
$("mgo").onclick = () => {
  const d = selectedDisk(); $("modal").classList.remove("on");
  if (d) act("/api/flash", { disk: d.id, size: d.size, confirm: $("mconfirm").value.trim(), verify: $("verify").checked,
                            backup: $("mbackup").style.display !== "none" && $("mdobackup").checked });
};
$("quit").onclick = async () => {
  try { await api("/api/quit", {}); quitting = true; document.body.innerHTML = '<p class="stopped">RG DS Flasher stopped. You can close this tab.</p>'; }
  catch (e) { showError(e.message); }
};

let tick = 0;
async function loop() {
  if (quitting) return;
  await loadState();
  const nowRunning = running();
  if (tick % 5 === 0 || (lastJobRunning && !nowRunning)) await loadDisks();
  lastJobRunning = nowRunning; tick++;
  if (!$("modal").classList.contains("on") || nowRunning) render();
  setTimeout(loop, nowRunning ? 500 : 1000);
}
(async () => { await Promise.all([loadDisks(), loadGames()]); loop(); })();
