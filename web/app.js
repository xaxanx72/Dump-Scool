/* ==========================================================================
   SEKOLAH DUMPER · GHOST INTEL WEB — frontend logic
   ========================================================================== */
("use strict");

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const state = {
  tools: [],
  selectedTool: null,
  lastResult: null,
  history: [],
  token: localStorage.getItem("sekolah_web_token") || "",
  view: "dashboard",
  running: false,
};

const VIEW_LABEL = {
  dashboard: "DASHBOARD",
  osint: "OSINT / DOXING",
  school: "SEKOLAH DUMP",
  forge: "FORGE",
  history: "RIWAYAT",
};

/* ------------------------------ helpers --------------------------------- */
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtSize(n) {
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
  return (n / 1024 / 1024).toFixed(2) + " MB";
}

function fmtTime(ts) {
  if (!ts) return "-";
  const d = new Date(ts * 1000);
  if (isNaN(d.getTime())) return "-";
  const p = (x) => String(x).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function toast(msg, isErr) {
  const el = document.createElement("div");
  el.className = "toast" + (isErr ? " err" : "");
  el.textContent = msg;
  $("#toast-wrap").appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(6px)";
    el.style.transition = "0.25s";
    setTimeout(() => el.remove(), 260);
  }, 2600);
}

async function api(path, opts) {
  const res = await fetch(path, opts);
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = { ok: false, error: "Balasan bukan JSON (HTTP " + res.status + ")" };
  }
  return data;
}

async function copyText(text, okMsg) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast(okMsg || "Disalin ke clipboard");
  } catch (e) {
    toast("Gagal menyalin", true);
  }
}

/* ------------------------------ eye ------------------------------------- */
const eye = {
  canvas: null,
  ctx: null,
  frames: {},
  ready: false,
  mode: "idle", // idle | scan | success | error
  modeUntil: 0,
  t0: performance.now(),
  W: 0,
  H: 0,
};

function loadEyeFrame(name) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = "/api/eye/" + name + ".png";
  });
}

async function initEye() {
  eye.canvas = $("#eye-canvas");
  if (!eye.canvas) return;
  eye.ctx = eye.canvas.getContext("2d");
  eye.W = 320;
  eye.H = 280;
  eye.canvas.width = eye.W;
  eye.canvas.height = eye.H;
  const [open, scan, shatter] = await Promise.all([
    loadEyeFrame("OPEN"),
    loadEyeFrame("SCAN"),
    loadEyeFrame("SHATTER"),
  ]);
  eye.frames = { OPEN: open, SCAN: scan, SHATTER: shatter };
  eye.ready = !!(open || scan || shatter);
  requestAnimationFrame(eyeLoop);
}

// fallback if preview PNGs unavailable: procedural ring eye
function drawFallbackEye(ctx, W, H, mode, t) {
  ctx.clearRect(0, 0, W, H);
  const cx = W / 2;
  const cy = H / 2;
  const R = H * 0.34;
  const color = mode === "error" ? "#ff4d6a" : mode === "scan" ? "#ff3ea5" : mode === "success" ? "#7dffb4" : "#39ff88";
  ctx.save();
  ctx.shadowColor = color;
  ctx.shadowBlur = 22;
  ctx.strokeStyle = color;
  ctx.lineWidth = 4;
  const blink = 1 - 0.12 * Math.max(0, Math.sin(t / 900) - 0.7) * 3;
  ctx.beginPath();
  ctx.ellipse(cx, cy, R * 1.5, Math.max(4, R * blink), 0, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(cx, cy, R * 0.52, 0, Math.PI * 2);
  ctx.stroke();
  const look = mode === "scan" ? Math.sin(t / 180) * R * 0.32 : Math.sin(t / 1400) * R * 0.12;
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(cx + look, cy, R * 0.2, 0, Math.PI * 2);
  ctx.fill();
  if (mode === "scan") {
    ctx.beginPath();
    ctx.arc(cx, cy, R * 1.35, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(255,62,165,0.5)";
    ctx.lineWidth = 2;
    ctx.setLineDash([8, 10]);
    ctx.lineDashOffset = -(t / 30) % 18;
    ctx.stroke();
  }
  ctx.restore();
}

function drawFrame(img, t, mode) {
  const ctx = eye.ctx;
  const W = eye.W;
  const H = eye.H;
  ctx.clearRect(0, 0, W, H);
  ctx.imageSmoothingEnabled = false;

  let jx = 0;
  let jy = 0;
  let alpha = 1;
  if (mode === "idle") {
    // slow breathing: brightness pulse + tiny vertical float
    alpha = 0.86 + 0.14 * Math.sin(t / 1100);
    jy = Math.sin(t / 1700) * 2;
  } else if (mode === "scan") {
    jx = (Math.random() - 0.5) * 8;
    jy = (Math.random() - 0.5) * 5 + Math.sin(t / 320) * 3;
    alpha = 0.92 + Math.random() * 0.08;
  } else if (mode === "success") {
    alpha = 0.9 + 0.1 * Math.sin(t / 90);
  } else if (mode === "error") {
    jx = (Math.random() - 0.5) * 14;
    jy = (Math.random() - 0.5) * 6;
    alpha = 0.82 + Math.random() * 0.18;
  }
  ctx.globalAlpha = alpha;
  ctx.drawImage(img, jx, jy, W, H);
  ctx.globalAlpha = 1;

  // glitch slices on scan/error
  if (mode === "scan" || mode === "error") {
    const slices = mode === "error" ? 4 : 2;
    for (let i = 0; i < slices; i++) {
      const sy = Math.floor(Math.random() * H);
      const sh = 4 + Math.random() * 12;
      const dx = (Math.random() - 0.5) * (mode === "error" ? 30 : 16);
      ctx.drawImage(eye.canvas, 0, sy, W, sh, dx, sy, W, sh);
    }
    // moving scan bar
    const barY = (t / 6) % H;
    ctx.fillStyle = mode === "error" ? "rgba(255,77,106,0.18)" : "rgba(255,62,165,0.18)";
    ctx.fillRect(0, barY, W, 2);
  }
  if (mode === "error") {
    ctx.fillStyle = "rgba(255,40,70,0.10)";
    ctx.fillRect(0, 0, W, H);
  }
  if (mode === "success") {
    ctx.fillStyle = "rgba(57,255,136,0.08)";
    ctx.fillRect(0, 0, W, H);
  }
}

function eyeLoop(now) {
  if (!eye.ctx) return;
  const t = now - eye.t0;
  let mode = eye.mode;
  if (eye.mode !== "idle" && eye.mode !== "scan" && now > eye.modeUntil) {
    eyeSet("idle");
    mode = "idle";
  }
  if (eye.ready) {
    let frame = eye.frames.OPEN;
    if (mode === "scan" && eye.frames.SCAN) frame = eye.frames.SCAN;
    else if (mode === "success" && eye.frames.SHATTER) frame = eye.frames.SHATTER;
    else if (mode === "error" && eye.frames.SHATTER) frame = eye.frames.SHATTER;
    if (frame) drawFrame(frame, t, mode);
    else drawFallbackEye(eye.ctx, eye.W, eye.H, mode, t);
  } else {
    drawFallbackEye(eye.ctx, eye.W, eye.H, mode, t);
  }
  requestAnimationFrame(eyeLoop);
}

function eyeSet(mode, holdMs) {
  eye.mode = mode;
  if (holdMs) eye.modeUntil = performance.now() + holdMs;
  const frame = $(".eye-frame");
  if (frame) {
    frame.classList.remove("scan", "error", "success");
    if (mode === "scan") frame.classList.add("scan");
    if (mode === "error") frame.classList.add("error");
    if (mode === "success") frame.classList.add("success");
  }
  const st = $("#eye-state");
  const sub = $("#eye-sub");
  const labels = {
    idle: ["OPEN · BREATHE", "mata ngawasi bench"],
    scan: ["SCAN · FRACTURE", "mata lagi kerja..."],
    success: ["SHATTER · SUCCESS", "hasil terkunci di bench"],
    error: ["CRIMSON · ERROR", "ada yang meleset"],
  };
  if (st) st.textContent = labels[mode][0];
  if (sub) sub.textContent = labels[mode][1];
  if (st) {
    st.style.color = mode === "error" ? "#ff8ea1" : mode === "scan" ? "#ff7ac4" : "#39ff88";
  }
}

/* ------------------------------ navigation ------------------------------ */
function switchView(name) {
  state.view = name;
  $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + name));
  const crumb = $("#crumb-current");
  if (crumb) crumb.textContent = VIEW_LABEL[name] || name.toUpperCase();
  if (name === "history") loadHistory();
  if (name === "dashboard") loadDashboard();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function bindNav() {
  $$(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));
  $$("[data-goto]").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.goto)));
}

/* ------------------------------ status ---------------------------------- */
async function loadStatus() {
  const d = await api("/api/status");
  if (!d || !d.ok) return;
  $("#side-version").textContent = d.version;
  const side = $("#side-status");
  side.textContent = d.backend_online ? "Bench online · backend nyala" : "Bench online · backend offline";
  const pulse = $("#side-pulse");
  if (pulse) pulse.classList.toggle("off", !d.backend_online);
  const chip = $("#chip-backend");
  if (chip) {
    chip.classList.toggle("chip-ok", !!d.backend_online);
    chip.classList.toggle("chip-warn", !d.backend_online);
    chip.innerHTML = '<span class="dot"></span>Backend ' + (d.backend_online ? "online" : "offline");
  }
  $("#stat-tools").textContent = d.tool_count;
  $("#stat-history").textContent = d.history_count;
  $("#nav-history-count").textContent = d.history_count;
  $("#stat-backend").textContent = d.backend_online ? "ONLINE" : "OFFLINE";
  $("#stat-backend").style.color = d.backend_online ? "#39ff88" : "#ffcc66";
  $("#stat-backend-sub").textContent = d.backend_url || "-";
}

/* ------------------------------ dashboard ------------------------------- */
async function loadDashboard() {
  loadStatus();
  const [tools, hist] = await Promise.all([api("/api/tools"), api("/api/history?limit=7")]);
  if (tools && tools.ok) {
    state.tools = tools.tools;
    renderQuickLaunch();
  }
  if (hist && hist.ok) {
    state.history = hist.items;
    renderRecent(hist.items);
  }
}

function renderQuickLaunch() {
  const grid = $("#quick-grid");
  if (!grid) return;
  const quick = state.tools.slice(0, 6);
  grid.innerHTML = quick.map((t) => `
    <button class="quick-item" data-tool="${esc(t.id)}">
      <span class="q-dot"></span><span>${esc(t.label)}</span>
    </button>`).join("");
  grid.querySelectorAll(".quick-item").forEach((b) => {
    b.addEventListener("click", () => {
      switchView("osint");
      selectTool(b.dataset.tool, true);
    });
  });
}

function renderRecent(items) {
  const box = $("#recent-list");
  if (!box) return;
  if (!items.length) {
    box.innerHTML = '<div class="empty-soft">Belum ada riwayat. Jalankan satu tool dulu.</div>';
    return;
  }
  box.innerHTML = items.map((it) => `
    <div class="recent-row" data-name="${esc(it.name)}">
      <span class="r-tool">${esc(it.tool)}</span>
      <span class="r-name">${esc(it.name)}</span>
      <span class="r-time">${esc(fmtTime(it.mtime))}</span>
    </div>`).join("");
  box.querySelectorAll(".recent-row").forEach((row) => {
    row.addEventListener("click", () => {
      switchView("history");
      setTimeout(() => loadHistoryFile(row.dataset.name), 120);
    });
  });
}

/* ------------------------------ OSINT ----------------------------------- */
async function loadTools() {
  const d = await api("/api/tools");
  if (!d || !d.ok) {
    toast("Gagal memuat daftar tool", true);
    return;
  }
  state.tools = d.tools;
  renderToolGrid();
  renderQuickLaunch();
}

function renderToolGrid() {
  const grid = $("#tool-grid");
  if (!grid) return;
  grid.innerHTML = state.tools.map((t, i) => `
    <button class="tool-card" data-tool="${esc(t.id)}" data-tag="${esc(t.tag)}">
      <div class="tool-top">
        <span class="tool-idx">${String(i + 1).padStart(2, "0")}</span>
        <span class="tool-tag">${esc(t.tag)}</span>
      </div>
      <div class="tool-name">${esc(t.label)}</div>
      <div class="tool-desc">${esc(t.desc)}</div>
    </button>`).join("");
  grid.querySelectorAll(".tool-card").forEach((card) => {
    card.addEventListener("click", () => selectTool(card.dataset.tool));
  });
}

function selectTool(id, focusInput) {
  const tool = state.tools.find((t) => t.id === id);
  if (!tool) return;
  state.selectedTool = id;
  $$(".tool-card").forEach((c) => c.classList.toggle("active", c.dataset.tool === id));
  const idx = state.tools.findIndex((t) => t.id === id) + 1;
  $("#runner-index").textContent = String(idx).padStart(2, "0");
  $("#runner-title").textContent = tool.label;
  $("#runner-desc").textContent = tool.desc;
  $("#runner-tag").textContent = "READY";
  $("#runner-tag").className = "runner-tag";
  const input = $("#runner-input");
  input.disabled = false;
  input.placeholder = tool.placeholder || "Target...";
  input.value = "";
  $("#runner-run").disabled = false;
  $("#runner-clear").disabled = false;
  if (focusInput) input.focus();
}

function paintOutput(text) {
  const pre = $("#terminal-output");
  if (!text) {
    pre.innerHTML = '<span class="t-dim">// output kosong.</span>';
    return;
  }
  const lines = String(text).replace(/\r/g, "").split("\n");
  const html = lines.map((line) => {
    const e = esc(line);
    if (/Traceback|Error:|ERR\b|Exception/.test(line)) return '<span class="t-red">' + e + "</span>";
    if (/COMBOLIST|HIT\b|HIT\]|^●|TERDAFTAR|ADA\b/.test(line)) return '<span class="t-green">' + e + "</span>";
    if (/COMBOLIST LEAK/.test(line)) return '<span class="t-magenta">' + e + "</span>";
    if (/^╭|^╰|^│/.test(line)) return '<span class="t-cyan">' + e + "</span>";
    return e;
  });
  pre.innerHTML = html.join("\n");
  pre.scrollTop = 0;
}

async function runSelectedTool() {
  if (state.running) return;
  const tool = state.selectedTool;
  if (!tool) {
    toast("Pilih tool dulu", true);
    return;
  }
  const target = $("#runner-input").value.trim();
  if (!target) {
    toast("Target masih kosong", true);
    $("#runner-input").focus();
    return;
  }
  const meta = state.tools.find((t) => t.id === tool);
  state.running = true;
  eyeSet("scan");
  const tag = $("#runner-tag");
  tag.textContent = "SCANNING";
  tag.className = "runner-tag scan";
  $("#runner-run").disabled = true;
  $("#runner-run").textContent = "Jalan...";
  $("#terminal-title").textContent = (meta ? meta.label : tool) + " — scanning";
  paintOutput("// menjalankan " + (meta ? meta.label : tool) + " untuk: " + target + "\n// sabar, ada yang scraping paralel...");
  const t0 = performance.now();

  let res;
  try {
    res = await api("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tool, target }),
    });
  } catch (e) {
    res = { ok: false, error: "Gagal menghubungi server lokal: " + e.message, output: "" };
  }

  const elapsed = ((performance.now() - t0) / 1000).toFixed(1);
  state.running = false;
  $("#runner-run").disabled = false;
  $("#runner-run").textContent = "Jalankan";

  if (res && res.ok) {
    state.lastResult = res;
    eyeSet("success", 1400);
    tag.textContent = "DONE";
    tag.className = "runner-tag ok";
    $("#terminal-title").textContent = (meta ? meta.label : tool) + " — selesai";
    paintOutput(res.output || "(selesai, output kosong)");
    const metaBox = $("#runner-meta");
    metaBox.innerHTML =
      `<span>● sukses</span>` +
      `<span>waktu: ${esc(res.elapsed != null ? res.elapsed : elapsed)}s</span>` +
      `<span>target: ${esc(target)}</span>` +
      `<span>otomatis tersimpan di riwayat</span>`;
    loadStatus();
    loadHistory();
  } else {
    eyeSet("error", 1600);
    tag.textContent = "ERROR";
    tag.className = "runner-tag err";
    $("#terminal-title").textContent = (meta ? meta.label : tool) + " — gagal";
    const errText = (res && (res.error || res.output)) || "Tidak ada balasan dari server.";
    paintOutput((res && res.output ? res.output + "\n" : "") + "\n[ERROR] " + ((res && res.error) || "gagal"));
    const metaBox = $("#runner-meta");
    metaBox.innerHTML = `<span>● gagal</span><span>waktu: ${esc(elapsed)}s</span><span>target: ${esc(target)}</span>`;
    if (!res || !res.output) toast(errText.slice(0, 120), true);
  }
}

function bindOsint() {
  $("#runner-run").addEventListener("click", runSelectedTool);
  $("#runner-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runSelectedTool();
    }
  });
  $("#runner-clear").addEventListener("click", () => {
    paintOutput("");
    $("#runner-meta").innerHTML = "";
    $("#terminal-title").textContent = "bench — output";
    state.lastResult = null;
  });
  $("#copy-output").addEventListener("click", () => {
    const text = state.lastResult && state.lastResult.output ? state.lastResult.output : $("#terminal-output").textContent;
    copyText(text, "Output disalin");
  });
  $("#download-output").addEventListener("click", () => {
    if (!state.lastResult) {
      toast("Belum ada hasil buat diunduh", true);
      return;
    }
    const data = state.lastResult.data != null ? state.lastResult.data : { output: state.lastResult.output };
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `sekolah_${state.selectedTool}_${Date.now()}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    toast("JSON diunduh");
  });
}

/* ------------------------------ school ---------------------------------- */
function showAccount(me) {
  const box = $("#school-account");
  const logged = !!(me && me.ok && me.user);
  box.hidden = !logged;
  $("#school-login-form").hidden = logged;
  $("#school-logout-btn").hidden = !logged;
  if (logged) {
    $("#school-acc-user").textContent = me.user.username || "-";
    $("#school-acc-role").textContent = me.user.role || "-";
    $("#school-acc-tokens").textContent =
      (me.user.tokens != null ? me.user.tokens : "-") + " / " + (me.daily_tokens != null ? me.daily_tokens : "-");
    $("#school-user-badge").textContent = String(me.user.username || "user").toUpperCase();
    $("#school-npsn").disabled = false;
    $("#school-dump-btn").disabled = false;
  } else {
    $("#school-user-badge").textContent = "GUEST";
    $("#school-npsn").disabled = true;
    $("#school-dump-btn").disabled = true;
  }
}

async function schoolMe() {
  if (!state.token) {
    showAccount(null);
    return;
  }
  const d = await api("/api/school/me", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: state.token }),
  });
  if (d && d.ok) {
    showAccount(d);
  } else {
    state.token = "";
    localStorage.removeItem("sekolah_web_token");
    showAccount(null);
  }
}

async function schoolAuth(mode) {
  const username = $("#school-username").value.trim();
  const password = $("#school-password").value;
  const msg = $("#school-login-msg");
  if (!username || !password) {
    msg.className = "form-msg err";
    msg.textContent = "Username dan password wajib diisi.";
    return;
  }
  msg.className = "form-msg";
  msg.textContent = mode === "register" ? "Mendaftar..." : "Login...";
  let d;
  try {
    d = await api("/api/school/" + (mode === "register" ? "register" : "login"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
  } catch (e) {
    d = { ok: false, message: "Server lokal gagal dihubungi." };
  }
  if (d && d.ok && d.token) {
    state.token = d.token;
    localStorage.setItem("sekolah_web_token", d.token);
    msg.className = "form-msg ok";
    msg.textContent = d.message || "Login berhasil.";
    $("#school-password").value = "";
    eyeSet("success", 1200);
    await schoolMe();
  } else {
    msg.className = "form-msg err";
    msg.textContent = (d && d.message) || "Login gagal.";
    if (d && d.ok) { /* login ok tanpa token: jangan terjadi */ }
  }
}

async function schoolLogout() {
  if (state.token) {
    await api("/api/school/logout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: state.token }),
    }).catch(() => {});
  }
  state.token = "";
  localStorage.removeItem("sekolah_web_token");
  showAccount(null);
  $("#school-login-msg").className = "form-msg";
  $("#school-login-msg").textContent = "Logout.";
  $("#school-result-panel").hidden = true;
}

function renderSchoolResult(res) {
  const panel = $("#school-result-panel");
  const box = $("#school-result");
  const data = (res && res.result) || {};
  const entries = Object.entries(data).filter(([k]) => k !== "raw");
  if (!entries.length) {
    panel.hidden = false;
    box.innerHTML = '<div class="empty-soft">Tidak ada field hasil.</div>';
    return;
  }
  panel.hidden = false;
  const flat = [];
  const walk = (val, prefix) => {
    if (val == null) return;
    if (typeof val === "object" && !Array.isArray(val)) {
      const inner = Object.entries(val);
      if (inner.length && inner.every(([, v]) => v == null || typeof v !== "object")) {
        inner.forEach(([k, v]) => flat.push([prefix ? prefix + "." + k : k, v]));
      } else {
        inner.forEach(([k, v]) => walk(v, prefix ? prefix + "." + k : k));
      }
    } else if (Array.isArray(val)) {
      flat.push([prefix, val.map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join(", ")]);
    } else {
      flat.push([prefix, val]);
    }
  };
  walk(data, "");
  box.innerHTML = flat.slice(0, 80).map(([k, v]) =>
    `<div class="kv-card"><span>${esc(k)}</span><strong>${esc(v == null || v === "" ? "-" : v)}</strong></div>`
  ).join("");
  panel.dataset.raw = JSON.stringify(res, null, 2);
}

async function schoolDump() {
  const npsn = $("#school-npsn").value.trim();
  const msg = $("#school-dump-msg");
  if (!/^\d{8}$/.test(npsn)) {
    msg.className = "form-msg err";
    msg.textContent = "NPSN harus 8 digit angka.";
    return;
  }
  if (!state.token) {
    msg.className = "form-msg err";
    msg.textContent = "Login dulu.";
    return;
  }
  msg.className = "form-msg";
  msg.textContent = "Dumping NPSN " + npsn + "...";
  $("#school-dump-btn").disabled = true;
  eyeSet("scan");
  let d;
  try {
    d = await api("/api/school/dump", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: state.token, npsn }),
    });
  } catch (e) {
    d = { ok: false, message: "Server lokal gagal dihubungi." };
  }
  $("#school-dump-btn").disabled = false;
  if (d && d.ok) {
    eyeSet("success", 1500);
    msg.className = "form-msg ok";
    msg.textContent = "Dump sukses.";
    renderSchoolResult(d);
    if (d.tokens != null) {
      $("#school-acc-tokens").textContent = d.tokens + " / " + (d.daily_tokens != null ? d.daily_tokens : "-");
    }
  } else {
    eyeSet("error", 1500);
    msg.className = "form-msg err";
    msg.textContent = (d && d.message) || "Dump gagal.";
  }
}

function bindSchool() {
  $("#school-login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    schoolAuth("login");
  });
  const regBtn = $("#school-register-btn");
  if (regBtn) regBtn.addEventListener("click", () => schoolAuth("register"));
  $("#school-logout-btn").addEventListener("click", schoolLogout);
  $("#school-dump-form").addEventListener("submit", (e) => {
    e.preventDefault();
    schoolDump();
  });
  $("#school-result-copy").addEventListener("click", () => {
    copyText($("#school-result-panel").dataset.raw || "{}", "Hasil disalin");
  });
}

/* ------------------------------ forge ----------------------------------- */
function genNIK() {
  const region = $("#forge-region").value.trim();
  const birth = $("#forge-birth").value;
  const gender = $("#forge-gender").value;
  const out = $("#forge-nik-out");
  if (!/^\d{4}$/.test(region)) {
    out.textContent = "Kode wilayah harus 4 digit.";
    return;
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(birth)) {
    out.textContent = "Tanggal lahir belum diisi.";
    return;
  }
  const [y, m, d] = birth.split("-").map(Number);
  let dd = d;
  if (gender === "P") dd += 40;
  const rand = String(Math.floor(Math.random() * 9000) + 1000);
  const nik = region + String(dd).padStart(2, "0") + String(m).padStart(2, "0") + String(y).slice(-2) + rand;
  out.textContent = nik;
  out.dataset.nik = nik;
}

function genPassword() {
  const out = $("#forge-pw-out");
  let len = parseInt($("#forge-pw-len").value, 10);
  if (!Number.isFinite(len)) len = 20;
  len = Math.max(8, Math.min(64, len));
  $("#forge-pw-len").value = len;
  const sets = [
    "ABCDEFGHJKLMNPQRSTUVWXYZ",
    "abcdefghijkmnopqrstuvwxyz",
    "23456789",
    "!@#$%^&*()-_=+[]{};:,.?",
  ];
  const all = sets.join("");
  const bytes = new Uint32Array(len);
  crypto.getRandomValues(bytes);
  const chars = [];
  for (let i = 0; i < len; i++) chars.push(all[bytes[i] % all.length]);
  // guarantee at least one from each set
  for (let s = 0; s < sets.length && s < len; s++) {
    const b = new Uint32Array(2);
    crypto.getRandomValues(b);
    chars[s] = sets[s][b[0] % sets[s].length];
  }
  for (let i = chars.length - 1; i > 0; i--) {
    const b = new Uint32Array(1);
    crypto.getRandomValues(b);
    const j = b[0] % (i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  out.textContent = chars.join("");
}

function b64Encode(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  bytes.forEach((b) => { bin += String.fromCharCode(b); });
  return btoa(bin);
}

function b64Decode(text) {
  const bin = atob(text.replace(/\s+/g, ""));
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

function bindForge() {
  $("#forge-nik-gen").addEventListener("click", genNIK);
  $("#forge-nik-parse").addEventListener("click", () => {
    const nik = $("#forge-nik-out").dataset.nik || $("#forge-nik-out").textContent.trim();
    if (!/^\d{16}$/.test(nik)) {
      toast("Generate NIK dulu", true);
      return;
    }
    switchView("osint");
    selectTool("nik");
    $("#runner-input").value = nik;
    runSelectedTool();
  });
  $("#forge-pw-gen").addEventListener("click", genPassword);
  $("#forge-b64-enc").addEventListener("click", () => {
    $("#forge-b64-out").textContent = b64Encode($("#forge-b64").value || "");
  });
  $("#forge-b64-dec").addEventListener("click", () => {
    try {
      $("#forge-b64-out").textContent = b64Decode($("#forge-b64").value || "");
    } catch (e) {
      $("#forge-b64-out").textContent = "Base64 tidak valid.";
    }
  });
}

/* ------------------------------ history --------------------------------- */
async function loadHistory() {
  const d = await api("/api/history?limit=60");
  if (!d || !d.ok) return;
  state.history = d.items;
  $("#nav-history-count").textContent = d.items.length;
  const tag = $("#history-tag");
  if (tag) tag.textContent = d.items.length + " FILE";
  const list = $("#history-list");
  if (!d.items.length) {
    list.innerHTML = '<div class="empty-soft">Belum ada file tersimpan.</div>';
    return;
  }
  list.innerHTML = d.items.map((it) => `
    <div class="history-item" data-name="${esc(it.name)}">
      <span class="h-tool">${esc(it.tool)}</span>
      <span class="h-name">${esc(it.name)}</span>
      <span class="h-size">${esc(fmtSize(it.size))}</span>
    </div>`).join("");
  list.querySelectorAll(".history-item").forEach((row) => {
    row.addEventListener("click", () => loadHistoryFile(row.dataset.name));
  });
}

let historyRaw = "";
async function loadHistoryFile(name) {
  const d = await api("/api/history/" + encodeURIComponent(name));
  $$(".history-item").forEach((r) => r.classList.toggle("active", r.dataset.name === name));
  if (!d || !d.ok) {
    $("#history-view").textContent = "// gagal memuat file";
    historyRaw = "";
    return;
  }
  $("#history-view-title").textContent = name;
  historyRaw = JSON.stringify(d.content, null, 2);
  $("#history-view").textContent = historyRaw;
}

function bindHistory() {
  $("#history-refresh").addEventListener("click", loadHistory);
  $("#history-copy").addEventListener("click", () => {
    if (!historyRaw) {
      toast("Belum ada file dipilih", true);
      return;
    }
    copyText(historyRaw, "JSON disalin");
  });
}

/* ------------------------------ clock ----------------------------------- */
function startClock() {
  const el = $("#clock");
  if (!el) return;
  const tick = () => {
    const d = new Date();
    const p = (x) => String(x).padStart(2, "0");
    el.textContent = `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  };
  tick();
  setInterval(tick, 1000);
}

/* ------------------------------ boot ------------------------------------ */
async function boot() {
  bindNav();
  bindOsint();
  bindSchool();
  bindForge();
  bindHistory();
  startClock();
  initEye();
  eyeSet("idle");
  await loadStatus();
  await loadTools();
  await loadDashboard();
  await schoolMe();
  setInterval(loadStatus, 20000);
}

document.addEventListener("DOMContentLoaded", boot);
