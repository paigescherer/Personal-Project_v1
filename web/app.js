// The council chamber. One room, redrawn from state as events arrive.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const RELICS = {
  archivist: '<path d="M9 5v22M9 5h13v5M9 13h9v5M9 17h2M9 21h2M9 24h2"/>',
  alchemist: '<path d="M12 4v9a4 4 0 0 0 8 0V4M16 17v11"/><path d="M6 8c-1.5 2-1.5 4 0 6M26 8c1.5 2 1.5 4 0 6"/>',
  keeper: '<path d="M12 10h8l2 12H10zM13 10V8a3 3 0 0 1 6 0v2M10 22h12v3H10zM16 14v5M16 5V3"/>',
  cartographer: '<circle cx="8" cy="10" r="2"/><circle cx="24" cy="8" r="2"/><circle cx="16" cy="18" r="2"/><circle cx="7" cy="25" r="2"/><circle cx="25" cy="24" r="2"/><path d="M10 10.5l4.3 6M22.3 9.2l-4.8 7.3M14.5 19.5l-6 4.3M17.8 19l5.6 3.8"/>',
  loom: '<path d="M6 8h20M6 24h20M10 8v16M16 8v16M22 8v16M6 13h20M6 19h20"/>',
};
const relic = (id) => `<div class="relic"><svg viewBox="0 0 32 32">${RELICS[id]}</svg></div>`;

const ROOMS = [["scientist", "Scientist"], ["investor", "Investor"], ["practitioner", "Practitioner"], ["novice", "Curious novice"]];
const STARTERS = [
  "Instantaneous Healing & Radical Remission: when someone recovers suddenly and against the odds, what is actually happening?",
  "Frequency & Fluid Dynamics: can sound or oscillation measurably change how water behaves?",
  "Prayer vs. Quantum Entanglement: is 'non-locality' a fair word for what people report in prayer?",
];

const S = { panel: null, members: [], cases: [], case: null, stage: 1, busy: false, weaving: false, live: {}, idx: {},
            privateWho: null, plive: null, portalWho: null, room: null, es: null, lex: [], lexCat: "All" };

// ---- helpers ---------------------------------------------------------------
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function inline(s) {
  return s
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[\s(])\*([^*\n]+)\*/g, "$1<i>$2</i>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}

function md(src) {
  const lines = esc(String(src ?? "").replace(/<!--[\s\S]*?-->/g, "")).split("\n");
  const out = []; let list = false, para = [];
  const flush = () => { if (para.length) { out.push(`<p>${inline(para.join(" "))}</p>`); para = []; } };
  const endList = () => { if (list) { out.push("</ul>"); list = false; } };
  for (const l of lines) {
    let m;
    if ((m = l.match(/^(#{1,4})\s+(.*)/))) { flush(); endList(); out.push(`<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`); }
    else if ((m = l.match(/^\s*[-*]\s+(.*)/))) { flush(); if (!list) { out.push("<ul>"); list = true; } out.push(`<li>${inline(m[1])}</li>`); }
    else if (!l.trim()) { flush(); endList(); }
    else { endList(); para.push(l); }
  }
  flush(); endList();
  return out.join("");
}

async function api(path, opts) {
  const r = await fetch("/api" + path, opts);
  if (!r.ok) {
    let detail;
    try { detail = (await r.json()).detail; } catch { /* not json */ }
    throw new Error(typeof detail === "string" ? detail : "Something went wrong");
  }
  return r.json();
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });

let toastTimer;
function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("on"), 5000);
}

const member = (id) => S.members.find((m) => m.id === id);
const nameOf = (id) => (id === "user" ? "You" : id === "loom" ? "The Loom" : member(id)?.name ?? id);
const kindLabel = (m) => ({ opening: "Opening view", round: `Discussion ${m.round}`, reply: "Reply to you", say: "To the room", voice: "Spoken" }[m.kind] ?? m.kind);
const sourcesHtml = (list) => (list || []).map((s) =>
  `<a class="src ${s.tier}" href="${esc(s.url)}" target="_blank" rel="noopener" title="${esc(s.tier === "blocked" ? "Rejected by the source rules" : s.note || s.url)}">${esc(s.title)}</a>`).join("");

function parseLive(text) {
  let position = "", body = text;
  const m = body.match(/^\s*\**POSITION:?\**:?\s*(.*)(\n|$)/);
  if (m) { position = m[1].replace(/\*+$/, ""); body = body.slice(m[0].length); }
  else if ("POSITION:".startsWith(body.trim().slice(0, 9))) body = "";
  return { position, text: body.split(/^\**SOURCES:?\**:?\s*$/mi)[0] };
}

// ---- alcoves ---------------------------------------------------------------
function buildAlcoves() {
  const table = $("#table");
  for (const m of S.members) {
    const el = document.createElement("article");
    el.className = "alcove";
    el.dataset.who = m.id;
    el.style.setProperty("--accent", m.accent);
    el.innerHTML = `
      <header>${relic(m.id)}<div><h3>${esc(m.name)}</h3>
        <div class="tags"><span class="tag">[ ORIGIN: ${esc(m.origin)} ]</span><span class="tag">[ LENS: ${esc(m.lens)} ]</span><span class="tag">[ PROOF: ${esc(m.proof)} ]</span></div></div></header>
      <p class="position"></p><div class="body"></div><div class="sources"></div>
      <footer><div class="pager"><button data-step="-1">‹</button><span></span><button data-step="1">›</button></div>
        <button class="pill talk">Talk 1-on-1 →</button><button class="pill proof">Show me the proof →</button></footer>`;
    el.addEventListener("mouseenter", () => focusLine(m.id));
    el.addEventListener("mouseleave", () => focusLine(null));
    $(".talk", el).onclick = () => openPrivate(m.id);
    $(".proof", el).onclick = () => openPortal(m.id);
    $$(".pager button", el).forEach((b) => (b.onclick = () => {
      const L = statements(m.id);
      const cur = S.idx[m.id] ?? L.length - 1;
      S.idx[m.id] = Math.max(0, Math.min(L.length - 1, cur + Number(b.dataset.step)));
      renderAlcove(m.id);
    }));
    $("#room").insertBefore(el, table);
  }
}

function statements(who) {
  if (!S.case) return [];
  return [...S.case.messages.filter((m) => m.who === who), ...Object.values(S.live).filter((l) => l.who === who).map((l) => ({ ...l, live: true }))];
}

function renderAlcove(who) {
  const el = $(`.alcove[data-who="${who}"]`);
  const L = statements(who);
  let i = S.idx[who];
  if (i == null || i >= L.length) i = L.length - 1;
  const m = L[i];
  const body = $(".body", el);
  let position = "", html = "", sources = "";
  if (!m) html = `<p class="waiting">[ ${S.busy ? "gathering thoughts" : "waiting for a question"} ]</p>`;
  else if (m.live) {
    const p = parseLive(m.text);
    position = p.position;
    html = p.text.trim() ? md(p.text) : `<p class="waiting">[ ${m.status === "searching" ? "searching the literature" : "thinking"} ]</p>`;
  } else { position = m.position; html = md(m.text); sources = sourcesHtml(m.sources); }
  $(".position", el).textContent = position;
  body.innerHTML = html;
  if (m?.live) body.scrollTop = body.scrollHeight;
  $(".sources", el).innerHTML = sources;
  $(".pager span", el).textContent = m ? `${kindLabel(m)} · ${i + 1}/${L.length}` : "";
  const [prev, next] = $$(".pager button", el);
  prev.disabled = i <= 0;
  next.disabled = i >= L.length - 1;
}
const renderAlcoves = () => S.members.forEach((m) => renderAlcove(m.id));

// ---- connecting lines ----------------------------------------------------------
function pathFor([x0, y0], [x1, y1], stage, i) {
  const dx = x1 - x0, dy = y1 - y0, len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
  if (stage === 2) {   // sharp, tense
    const pts = [0.2, 0.42, 0.6, 0.82].map((t, k) => {
      const o = (k % 2 ? -1 : 1) * (i % 2 ? -1 : 1) * Math.min(16, len * 0.12);
      return `L${(x0 + dx * t + nx * o).toFixed(1)} ${(y0 + dy * t + ny * o).toFixed(1)}`;
    });
    return `M${x0} ${y0} ${pts.join(" ")} L${x1} ${y1}`;
  }
  if (stage === 3) {   // vine-like
    const o = (i % 2 ? -1 : 1) * Math.min(46, len * 0.3);
    return `M${x0} ${y0} C${x0 + dx * 0.3 + nx * o} ${y0 + dy * 0.3 + ny * o}, ${x0 + dx * 0.7 - nx * o} ${y0 + dy * 0.7 - ny * o}, ${x1} ${y1}`;
  }
  return `M${x0} ${y0} L${x1} ${y1}`;
}

function drawLines() {
  const svg = $("#lines"), room = $("#room");
  if (innerWidth <= 980 || !S.members.length || $("#view-council").hidden) { svg.innerHTML = ""; return; }
  const R = room.getBoundingClientRect(), T = $("#table").getBoundingClientRect();
  const cx = T.left + T.width / 2 - R.left, s4 = S.stage === 4;
  svg.innerHTML = S.members.map((m, i) => {
    const A = $(`.alcove[data-who="${m.id}"]`).getBoundingClientRect();
    const left = i % 2 === 0, top = i < 2, side = left ? -1 : 1;
    let p0, p1;
    if (s4) {
      const x = A.left - R.left + A.width * (left ? 0.7 : 0.3);
      p0 = [x, (top ? A.bottom : A.top) - R.top];
      p1 = [cx + side * T.width * 0.25, (top ? T.top : T.bottom) - R.top];
    } else if (top) {
      p0 = [(left ? A.right : A.left) - R.left, A.top - R.top + A.height * 0.55];
      p1 = [cx + side * 10, T.top - R.top];
    } else {
      p0 = [A.left - R.left + A.width * (left ? 0.75 : 0.25), A.bottom - R.top];
      p1 = [cx + side * T.width * 0.3, T.top - R.top];
    }
    return `<path data-who="${m.id}" style="--accent:${m.accent}" d="${pathFor(p0, p1, S.stage, i)}"/><circle cx="${p1[0]}" cy="${p1[1]}" r="2"/>`;
  }).join("");
}

function focusLine(who) {
  const svg = $("#lines");
  svg.classList.toggle("focus", !!who);
  $$("path", svg).forEach((p) => p.classList.toggle("on", p.dataset.who === who));
}

// ---- stage ---------------------------------------------------------------
function setStage(n, fromUser = false) {
  S.stage = n;
  document.body.dataset.stage = n;
  $$("#scrubber li").forEach((li) => li.classList.toggle("on", Number(li.dataset.stage) === n));
  if (fromUser) {
    for (const m of S.members) {
      const L = statements(m.id);
      const opening = L.findIndex((x) => x.kind === "opening");
      S.idx[m.id] = n === 1 && opening >= 0 ? opening : null;
    }
    if (S.case) post(`/cases/${S.case.id}/stage/${n}`).catch(() => {});
  }
  renderAlcoves();
  drawLines();
  setTimeout(drawLines, 120);
  setTimeout(drawLines, 900);
}

// ---- the table ---------------------------------------------------------------
const listHtml = (title, items) => (items?.length ? `<div><h4>${title}</h4><ul>${items.map((x) => `<li>${inline(esc(x))}</li>`).join("")}</ul></div>` : "");

function renderTable() {
  const el = $("#table"), t = S.case?.table;
  const rings = '<div class="rings"><i></i><i></i><i></i></div>';
  if (S.weaving) { el.innerHTML = `${rings}<span class="tag">[ THE LOOM ]</span><p class="empty said busy">weaving what holds</p>`; return drawLines(); }
  if (!t) {
    el.innerHTML = `<span class="tag">[ THE CENTER TABLE ]</span><p class="empty">The table is clear. When you have heard enough, bring it to the table and the Loom will weave what holds.</p>`;
    return drawLines();
  }
  const b = t.bridge || {};
  el.innerHTML = `${rings}
    <span class="tag">[ THE LOOM · EXTRACTED THROUGH-THREAD ]</span>
    <p class="thread-quote">${esc(t.thread)}</p>
    <button class="pill more" id="enter4">Enter the Resonance Chamber →</button>
    <div class="woven">
      ${t.verdict ? `<p class="verdict">${inline(esc(t.verdict))}</p>` : ""}
      <div class="balance">
        <div class="ends"><span>Nature / Hardwired reality</span><span>The Seam / Shared truth</span><span>Nurture / Lived environment</span></div>
        <div class="bar"><span class="node" style="left:${t.balance ?? 50}%"></span></div>
        <p class="note">${esc(t.balance_note || "")}</p>
      </div>
      <div class="cols">${listHtml("Agreed", t.agreements)}${listHtml("Still disputed", t.tensions)}</div>
      <div class="cols">${listHtml("Who moved", t.shifts)}${listHtml("What to do with this", t.actions)}</div>
      ${b.test ? `<div class="bridge"><span class="tag">[ HIGH-LEVERAGE BRIDGE TEST ]</span>
        <p class="test">${esc(b.test)}</p>
        ${b.friction ? `<p><small>The friction point</small>${esc(b.friction)}</p>` : ""}
        ${b.mistake ? `<p><small>The siloed mistake</small>${esc(b.mistake)}</p>` : ""}
        <div class="unlocks">${(b.unlocks || []).map((u) => `<span>✓ ${esc(u)}</span>`).join("")}</div></div>` : ""}
      ${t.lexicon?.length ? `<h4>Loaded words in this conversation</h4><table class="mini">${t.lexicon.map((r) =>
        `<tr><td><b>${esc(r.term)}</b></td><td>${esc(r.grounded)}</td><td><span class="kind ${esc(r.kind)}">${r.kind === "new-claim" ? "new claim" : "translation"}</span></td></tr>`).join("")}</table>` : ""}
      <h4 style="margin-top:22px">Say it to a different room</h4>
      <div class="rooms">${ROOMS.map(([id, label]) => `<button class="pill${S.room === id ? " on" : ""}" data-room="${id}">${label}</button>`).join("")}</div>
      <div id="aud"></div>
    </div>`;
  $("#enter4").onclick = () => setStage(4, true);
  $$("[data-room]", el).forEach((b2) => (b2.onclick = () => showAudience(b2.dataset.room)));
  if (S.room) renderAudience();
  drawLines();
}

function renderAudience() {
  const box = $("#aud");
  if (!box) return;
  const a = S.case.audiences?.[S.room];
  $$("[data-room]").forEach((b) => b.classList.toggle("on", b.dataset.room === S.room));
  box.innerHTML = a
    ? `<div class="aud"><dl><dt>Opening hook</dt><dd class="hook">${esc(a.hook)}</dd><dt>They care about</dt><dd>${esc(a.cares)}</dd>
       <dt>Counts as proof</dt><dd>${esc(a.proof)}</dd><dt>Words to avoid</dt><dd>${(a.avoid || []).map(esc).join(" · ")}</dd></dl></div>`
    : `<div class="aud"><p class="said busy" style="margin:0">translating</p></div>`;
  drawLines();
}

async function showAudience(room) {
  S.room = room;
  renderAudience();
  if (S.case.audiences?.[room]) return;
  const id = S.case.id;
  try {
    const card = await api(`/cases/${id}/audience/${room}`, { method: "POST" });
    if (S.case?.id !== id) return;
    (S.case.audiences ??= {})[room] = card;
  } catch (e) { toast(e.message); S.room = null; }
  renderAudience();
}

// ---- floor & record ----------------------------------------------------------
function renderFloor() {
  const said = $("#said");
  const last = S.case?.messages.filter((m) => m.who === "user").at(-1);
  const v = voiceStatus();
  said.classList.toggle("busy", S.busy || !!v);
  said.textContent = v || (S.busy ? "the council is speaking" : last ? `You: ${last.text}` : "");
  const quiet = !S.case || S.busy || !S.case.messages.some((m) => m.who !== "user");
  $$("#say button:not(#open-record):not(#voice)").forEach((b) => (b.disabled = quiet));
  $("#say-text").disabled = quiet;
}

function renderRecord() {
  if (!S.case) return;
  $("#record-thread").innerHTML = S.case.messages.map((m) => {
    const me = m.who === "user";
    return `<div class="msg${me ? " me" : ""}" style="--accent:${member(m.who)?.accent ?? ""}">
      ${me ? "" : `<div class="who">${esc(nameOf(m.who))} · ${esc(kindLabel(m))}</div>`}
      ${m.position ? `<p class="pos">${esc(m.position)}</p>` : ""}${md(m.text)}
      <div class="sources">${sourcesHtml(m.sources)}</div></div>`;
  }).join("") || '<p class="fine">Nothing has been said yet.</p>';
}

function renderHead() {
  const c = S.case;
  $("#question").textContent = c?.question ?? "";
  const bits = [];
  if (c?.seeded) bits.push("EXAMPLE FROM THE BRIEF");
  if (c?.local) bits.push("THIS MACHINE ONLY");
  if (c?.files?.length) bits.push(`${c.files.length} FILE${c.files.length > 1 ? "S" : ""}: ${c.files.map((f) => f.name).join(", ")}`);
  $("#case-meta").textContent = bits.length ? `[ ${bits.join(" · ")} ]` : "[ THE QUESTION ]";
}

function renderCases() {
  $("#cases").innerHTML = S.cases.map((c) =>
    `<option value="${c.id}"${c.id === S.case?.id ? " selected" : ""}>${esc(c.title)}${c.example ? " · example" : ""}${c.local ? " · local" : ""}</option>`).join("");
}

function renderAll() {
  renderHead(); renderCases(); renderAlcoves(); renderTable(); renderFloor(); renderRecord();
  if (S.privateWho) renderPrivate();
}

// ---- live events ---------------------------------------------------------------
function openCase(id) {
  S.es?.close();
  voiceOff();
  Object.assign(S, { case: null, live: {}, idx: {}, busy: false, weaving: false, room: null, plive: null });
  closeDrawers();
  localStorage.setItem("case", id);
  S.es = new EventSource(`/api/cases/${id}/events`);
  S.es.onmessage = (e) => handle(JSON.parse(e.data));
}

function handle(ev) {
  const who = ev.who;
  switch (ev.type) {
    case "sync":
      S.case = ev.case; S.busy = ev.busy; S.live = {};
      ev.live.forEach((l) => (S.live[l.id] = l));
      setStage(ev.case.stage || 1);
      renderAll();
      break;
    case "start": S.live[ev.id] = { id: ev.id, who, kind: ev.kind, round: ev.round, text: "" }; S.idx[who] = null; renderAlcove(who); break;
    case "delta": if (S.live[ev.id]) { S.live[ev.id].text += ev.text; S.live[ev.id].status = null; if (S.idx[who] == null) renderAlcove(who); } break;
    case "reset": if (S.live[ev.id]) { S.live[ev.id].text = ""; renderAlcove(who); } break;
    case "status": if (S.live[ev.id]) { S.live[ev.id].status = ev.status; renderAlcove(who); } break;
    case "failed": delete S.live[ev.id]; toast(`${nameOf(who)} could not answer: ${ev.error}`); renderAlcove(who); break;
    case "message":
      if (ev.temp) delete S.live[ev.temp];
      S.case.messages.push(ev.message);
      if (ev.message.who !== "user") renderAlcove(ev.message.who);
      if (ev.message.kind === "voice") voiceHear(ev.message);
      renderFloor(); renderRecord(); drawLines();
      break;
    case "stage": setStage(ev.stage); break;
    case "busy": S.busy = ev.busy; renderFloor(); if (!ev.busy) { renderAlcoves(); voiceIdle(); } break;
    case "weaving": S.weaving = ev.on; renderTable(); break;
    case "table": S.case.table = ev.table; S.case.audiences = {}; S.room = null; S.weaving = false; renderTable(); refreshCases(); break;
    case "error": toast(ev.error); break;
    case "pstart": if (who === S.privateWho) { S.plive = { id: ev.id, text: "" }; renderPrivate(); } break;
    case "pdelta": if (S.plive?.id === ev.id) { S.plive.text += ev.text; S.plive.status = null; renderPrivate(); } break;
    case "preset": if (S.plive?.id === ev.id) { S.plive.text = ""; renderPrivate(); } break;
    case "pstatus": if (S.plive?.id === ev.id) { S.plive.status = ev.status; renderPrivate(); } break;
    case "pfailed": if (S.plive?.id === ev.id) S.plive = null; toast(`${nameOf(who)} could not answer: ${ev.error}`); renderPrivate(); break;
    case "pmessage":
      (S.case.private[who] ??= []).push(ev.message);
      if (S.plive?.id === ev.id) S.plive = null;
      if (who === S.privateWho) renderPrivate();
      break;
  }
}

async function refreshCases() {
  S.cases = await api("/cases");
  renderCases();
}

// ---- one-to-one drawer ---------------------------------------------------------
function openPrivate(who) {
  if (!S.case) return;
  S.privateWho = who; S.plive = null;
  const m = member(who), d = $("#private");
  d.style.setProperty("--accent", m.accent);
  $("#private-head").innerHTML = `${relic(who)}<span class="tag">[ PRIVATE ALCOVE · ${esc(m.origin)} ]</span><h3>${esc(m.name)}</h3><button class="close" data-close>×</button>`;
  $("#private-head .relic").style.color = m.accent;
  renderPrivate();
  d.classList.add("on");
  $("#scrim").classList.add("on");
  setTimeout(() => $("#private-text").focus(), 300);
}

function renderPrivate() {
  const who = S.privateWho, box = $("#private-thread");
  const thread = S.case?.private?.[who] || [];
  let html = thread.map((t) => `<div class="msg${t.who === "user" ? " me" : ""}">${md(t.text.split(/^\**SOURCES:?\**:?\s*$/mi)[0])}
    <div class="sources">${sourcesHtml(t.sources)}</div></div>`).join("");
  if (S.plive) html += `<div class="msg">${S.plive.text.trim() ? md(S.plive.text) : `<p class="waiting said busy">${S.plive.status === "searching" ? "searching the literature" : "thinking"}</p>`}</div>`;
  box.innerHTML = html || `<p class="fine">Just the two of you. ${esc(member(who).short)} remembers what was said in the room.</p>`;
  box.scrollTop = box.scrollHeight;
}

function closeDrawers() {
  $$(".drawer").forEach((d) => d.classList.remove("on"));
  $("#scrim").classList.remove("on");
  S.privateWho = null;
}

// ---- proof portals -----------------------------------------------------------
const MOTIFS = {
  archivist: "",
  alchemist: () => `<svg viewBox="0 0 1200 800" preserveAspectRatio="none">${[0, 1, 2, 3, 4].map((k) => {
    let d = `M0 ${400 + k * 26}`;
    for (let x = 0; x <= 1200; x += 20) d += ` L${x} ${(400 + k * 26 + Math.sin(x / (60 + k * 22)) * (70 - k * 12)).toFixed(1)}`;
    return `<path class="flow" style="animation-delay:-${k}s" d="${d}"/>`;
  }).join("")}</svg>`,
  keeper: () => `<svg viewBox="0 0 1200 800" preserveAspectRatio="xMidYMax slice">${[0, 1, 2, 3, 4].map((k) =>
    `<path d="M${90 + k * 220} 800V420a90 90 0 0 1 180 0v380"/><path d="M${120 + k * 220} 800V430a60 60 0 0 1 120 0v370" opacity=".12"/>`).join("")}</svg>`,
  cartographer: () => `<svg viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice">${[1, 2, 3, 4, 5, 6, 7].map((k) =>
    `<path class="flow" style="animation-delay:-${k}s" d="M${600 - k * 80} 420c${k * 20}-${k * 70} ${k * 120}-${k * 60} ${k * 160} 0s-${k * 30} ${k * 80}-${k * 90} ${k * 70}-${k * 90}-${k * 10}-${k * 70}-${k * 70}z"/>`).join("")}</svg>`,
};

function openPortal(who) {
  if (!S.case) return;
  S.portalWho = who;
  if (S.stage !== 3) setStage(3, true);
  const m = member(who), p = $("#portal");
  p.className = `portal on ${who}`;
  p.style.setProperty("--accent", m.accent);
  $("#portal-motif").innerHTML = typeof MOTIFS[who] === "function" ? MOTIFS[who]() : "";
  renderPortal();
  if (!S.case.proofs?.[who]) gatherProof(who);
}

function renderPortal(gathering = false) {
  const who = S.portalWho, m = member(who), d = S.case.proofs?.[who];
  const head = `<span class="tag" style="color:${m.accent}">[ ${esc(m.origin)} · ${esc(m.name)} ]</span>`;
  if (gathering || !d) {
    $("#portal-body").innerHTML = `${head}<h2>${esc(m.origin.replace(/^THE /, "The ").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase()))}</h2>
      <p class="scene">${esc(m.habitat.split(": ")[1] || "")}</p><p class="gathering">[ ${esc(m.short)} is gathering the evidence. This takes about a minute. ]</p>`;
    return;
  }
  $("#portal-body").innerHTML = `${head}<h2>${esc(d.title)}</h2><p class="scene">${esc(d.scene)}</p>
    <div class="cards">${(d.cards || []).map((c) => `<div class="card"><span class="tag">[ ${esc(c.label)} ]</span><h4>${esc(c.claim)}</h4>
      <span class="strength">Strength: ${esc(c.strength)}</span><p>${esc(c.evidence)}</p>
      ${c.url ? `<a class="src ${c.tier}" href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.source_title || c.url)}</a>` : '<span class="src general">No source in hand</span>'}</div>`).join("")}</div>
    ${d.missing ? `<div class="missing"><span class="tag">[ WHAT IS STILL MISSING ]</span><p class="scene">${esc(d.missing)}</p></div>` : ""}
    <p style="margin-top:34px"><button class="pill" id="regather">Gather the evidence again</button></p>
    <p class="fine">Sources are found by live search and checked against the source rules. Open each one before relying on it.</p>`;
  $("#regather").onclick = () => gatherProof(who);
}

async function gatherProof(who) {
  const id = S.case.id;
  renderPortal(true);
  try {
    const data = await api(`/cases/${id}/proof/${who}`, { method: "POST" });
    if (S.case?.id !== id) return;
    (S.case.proofs ??= {})[who] = data;
  } catch (e) { toast(e.message); }
  if (S.portalWho === who && $("#portal").classList.contains("on")) renderPortal();
}

// ---- lexicon & panel pages -------------------------------------------------------
async function loadLexicon() {
  S.lex = await api("/lexicon");
  const cats = ["All", ...new Set(S.lex.map((r) => r.category))];
  $("#lex-pills").innerHTML = cats.map((c) => `<button class="pill${c === S.lexCat ? " on" : ""}" data-cat="${esc(c)}">${esc(c)}</button>`).join("");
  $$("#lex-pills button").forEach((b) => (b.onclick = () => { S.lexCat = b.dataset.cat; loadLexicon(); }));
  renderLexicon();
}

function renderLexicon() {
  const q = $("#lex-search").value.trim().toLowerCase();
  const rows = S.lex.filter((r) => (S.lexCat === "All" || r.category === S.lexCat) && (!q || JSON.stringify(r).toLowerCase().includes(q)));
  $("#lex-table").innerHTML = `<tr><th>Loaded term</th><th>Why skeptics tune out</th><th>Grounded equivalent</th><th>Example rewrite</th><th>Kind</th></tr>` +
    (rows.map((r) => `<tr><td>${esc(r.term)}</td><td><i>${esc(r.trigger)}</i></td><td>${esc(r.grounded)}</td><td>“${esc(r.rewrite)}”</td>
      <td><span class="kind ${esc(r.kind)}">${r.kind === "new-claim" ? "new claim" : "translation"}</span></td></tr>`).join("") || `<tr><td colspan="5">No terms match.</td></tr>`);
}

async function loadPanel() {
  const p = await api("/panel");
  $("#panel-cards").innerHTML = [...p.members, p.loom].map((m) => `<div class="member" style="--accent:${m.accent}">
    <header><div style="color:${m.accent}">${relic(m.id)}</div><div><h3>${esc(m.name)}</h3>
      <div class="tags"><span class="tag">[ ORIGIN: ${esc(m.origin)} ]</span><span class="tag">[ LENS: ${esc(m.lens)} ]</span><span class="tag">[ PROOF: ${esc(m.proof)} ]</span></div></div></header>
    <details><summary>Soul file</summary><div class="prose">${md(m.soul)}</div></details>
    ${m.id === "loom" ? "" : `<details><summary>Journal${m.memory ? ` · ${(m.memory.match(/^## /gm) || []).length} entries` : " · empty"}</summary>
      <div class="prose">${m.memory ? md(m.memory) : "<p>Nothing yet. The first entry is written after the first conversation.</p>"}</div></details>`}</div>`).join("");
  $("#policy").innerHTML = `<span class="tag">[ SOURCE RULES ]</span><p>${esc(p.policy.rule)}</p>
    <p><b>Never cited:</b> ${p.policy.blocked.map(esc).join(", ")}.</p>
    <p>Source dots: <span class="src primary">primary research</span> <span class="src preprint">preprint</span> <span class="src general">general</span> <span class="src blocked">rejected</span></p>`;
}

// ---- wiring ---------------------------------------------------------------
function showView(name) {
  $$(".view").forEach((v) => (v.hidden = v.id !== `view-${name}`));
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.view === name));
  if (name === "lexicon") loadLexicon();
  if (name === "panel") loadPanel();
  if (name === "council") requestAnimationFrame(drawLines);
}

// ---- voice mode ---------------------------------------------------------------
// Hands-free: it listens, sends when you stop talking, speaks the replies, then
// listens again. Hearing uses the browser's speech recognition; speaking uses
// the voice service when a key is set, otherwise the browser's own voices.
const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
const V = { on: false, state: "off", rec: null, heard: "", interim: "", timer: null, queue: [], playing: false, stop: null, service: false, who: null };
const BROWSER_VOICE = { archivist: { pitch: 0.85, rate: 0.98 }, alchemist: { pitch: 1.1, rate: 1.08 }, keeper: { pitch: 1.0, rate: 0.9 }, cartographer: { pitch: 0.95, rate: 1.0 } };

function voiceStatus() {
  if (!V.on) return "";
  if (V.state === "listening") return `${V.heard} ${V.interim}`.trim() || "listening. just talk";
  if (V.state === "speaking") return `${nameOf(V.who)} is speaking. press space to cut in`;
  return "thinking";
}

function stopRec() {
  clearTimeout(V.timer);
  const r = V.rec;
  V.rec = null;
  if (r) { r.onend = r.onresult = r.onerror = null; try { r.abort(); } catch { /* already stopped */ } }
}

function voiceListen(resume = false) {
  if (!V.on || S.busy || V.playing || V.queue.length) return;
  if (!resume) { V.heard = ""; V.interim = ""; }
  V.state = "listening";
  renderFloor();
  if (V.rec) return;
  const rec = new Rec(), base = V.heard;
  rec.continuous = true;
  rec.interimResults = true;
  rec.lang = "en-US";
  rec.onresult = (e) => {
    let fin = "", inter = "";
    for (const r of e.results) { if (r.isFinal) fin += r[0].transcript; else inter += r[0].transcript; }
    V.heard = `${base} ${fin}`.trim();
    V.interim = inter.trim();
    renderFloor();
    clearTimeout(V.timer);
    V.timer = setTimeout(voiceSend, V.interim ? 1800 : 1200);   // a pause means you have finished
  };
  rec.onerror = (e) => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      toast("The microphone is blocked here. Open the app in its own browser tab and allow the microphone.");
      voiceOff();
    }
  };
  rec.onend = () => { V.rec = null; if (V.on && V.state === "listening") setTimeout(() => voiceListen(true), 200); };
  V.rec = rec;
  try { rec.start(); } catch { V.rec = null; }
}

function voiceSend() {
  const text = `${V.heard} ${V.interim}`.trim();
  if (!text || !V.on || V.state !== "listening") return;
  stopRec();
  V.state = "thinking";
  renderFloor();
  post(`/cases/${S.case.id}/voice`, { text }).catch((e) => { toast(e.message); voiceListen(); });
}

function voiceHear(m) {
  if (!V.on) return;
  V.queue.push(m);
  voicePlay();
}

async function voicePlay() {
  if (V.playing || !V.on) return;
  const m = V.queue.shift();
  if (!m) return voiceIdle();
  V.playing = true; V.state = "speaking"; V.who = m.who;
  const el = $(`.alcove[data-who="${m.who}"]`);
  el.classList.add("speaking");
  $("#room").classList.add("voicing");
  renderFloor();
  await speakAloud(m.who, m.text.replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/\(unverified\)/gi, "").replace(/[*_`#]/g, ""));
  el.classList.remove("speaking");
  $("#room").classList.remove("voicing");
  V.playing = false; V.stop = null;
  voicePlay();
}

function speakAloud(who, text) {
  return new Promise(async (resolve) => {
    if (V.service) {
      try {
        const r = await fetch("/api/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ who, text }) });
        if (!r.ok) throw new Error((await r.json()).detail);
        const audio = new Audio(URL.createObjectURL(await r.blob()));
        audio.onended = audio.onerror = resolve;
        V.stop = () => { audio.pause(); resolve(); };
        if (!V.on) return resolve();
        await audio.play();
        return;
      } catch (e) {
        V.service = false;
        toast(`${e.message || "The voice service failed"}. Using the browser's voice instead.`);
      }
    }
    if (!window.speechSynthesis || !V.on) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    const english = speechSynthesis.getVoices().filter((v) => v.lang.startsWith("en"));
    const i = S.members.findIndex((m) => m.id === who);
    if (english.length) u.voice = english[(i * 3) % english.length];
    Object.assign(u, BROWSER_VOICE[who] || {});
    u.onend = u.onerror = resolve;
    V.stop = () => { speechSynthesis.cancel(); resolve(); };
    speechSynthesis.speak(u);
  });
}

function voiceIdle() {
  if (V.on && !S.busy && !V.playing && !V.queue.length) voiceListen();
}

function voiceCutIn() {
  if (!V.on || V.state !== "speaking") return;
  V.queue = [];
  V.stop?.();
}

function voiceOff() {
  if (!V.on) return;
  V.on = false; V.state = "off"; V.queue = [];
  stopRec();
  V.stop?.();
  $("#voice").textContent = "Voice";
  $("#voice").classList.remove("solid");
  renderFloor();
}

async function voiceOn() {
  if (!Rec) return toast("This browser cannot listen. Chrome and Edge can.");
  if (!S.case || !S.case.messages.some((m) => m.who !== "user")) return toast("Pose a question first, then talk it over.");
  V.on = true; V.state = "thinking";
  $("#voice").textContent = "End voice";
  $("#voice").classList.add("solid");
  window.speechSynthesis?.getVoices();
  try { V.service = (await api("/voice")).service; } catch { V.service = false; }
  renderFloor();
  voiceIdle();
}

function setupVoice() {
  $("#voice").onclick = () => (V.on ? voiceOff() : voiceOn());
  $("#said").onclick = voiceCutIn;
  document.addEventListener("keydown", (e) => {
    if (e.code === "Space" && V.state === "speaking" && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); voiceCutIn(); }
  });
}

async function act(fn) {
  try { await fn(); } catch (e) { toast(e.message); }
}

async function init() {
  const p = await api("/panel");
  S.panel = p; S.members = p.members;
  buildAlcoves();
  S.cases = await api("/cases");
  const want = localStorage.getItem("case");
  const first = S.cases.find((c) => c.id === want) || S.cases[0];
  if (first) openCase(first.id); else { renderAll(); $("#ask").showModal(); }

  $$("#tabs button").forEach((b) => (b.onclick = () => showView(b.dataset.view)));
  $$("#scrubber li").forEach((li) => ($("button", li).onclick = () => setStage(Number(li.dataset.stage), true)));
  $("#cases").onchange = (e) => openCase(e.target.value);
  $("#new").onclick = () => $("#ask").showModal();
  $("#ask-cancel").onclick = () => $("#ask").close();
  $("#starters").innerHTML = STARTERS.map((s, i) => `<button type="button" class="pill" data-i="${i}">${esc(s.split(":")[0])}</button>`).join("");
  $$("#starters button").forEach((b) => (b.onclick = () => ($("#ask-text").value = STARTERS[b.dataset.i])));
  $("#ask-files").onchange = (e) => {
    const n = e.target.files.length;
    $("#drop-label").textContent = n ? [...e.target.files].map((f) => f.name).join(", ") : "Attach files (PDF, Word, text), optional";
  };
  $("#ask-form").onsubmit = (e) => {
    e.preventDefault();
    const q = $("#ask-text").value.trim();
    if (!q) return;
    const fd = new FormData();
    fd.append("question", q);
    fd.append("local", $("#ask-local").checked ? "true" : "false");
    [...$("#ask-files").files].forEach((f) => fd.append("files", f));
    act(async () => {
      const c = await api("/cases", { method: "POST", body: fd });
      $("#ask").close();
      $("#ask-form").reset();
      $("#drop-label").textContent = "Attach files (PDF, Word, text), optional";
      await refreshCases();
      showView("council");
      openCase(c.id);
    });
  };
  $("#say").onsubmit = (e) => {
    e.preventDefault();
    const text = $("#say-text").value.trim();
    if (!text) return;
    $("#say-text").value = "";
    act(() => post(`/cases/${S.case.id}/say`, { text }));
  };
  setupVoice();
  $("#argue").onclick = () => act(() => post(`/cases/${S.case.id}/argue`));
  $("#distil").onclick = () => act(() => post(`/cases/${S.case.id}/distil`));
  $("#open-record").onclick = () => { renderRecord(); $("#record").classList.add("on"); $("#scrim").classList.add("on"); };
  $("#scrim").onclick = closeDrawers;
  document.addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeDrawers(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if ($("#portal").classList.contains("on")) $("#portal").classList.remove("on"); else closeDrawers();
  });
  $("#private-form").onsubmit = (e) => {
    e.preventDefault();
    const text = $("#private-text").value.trim(), who = S.privateWho;
    if (!text || !who || S.plive) return;
    $("#private-text").value = "";
    (S.case.private[who] ??= []).push({ who: "user", text });
    S.plive = { id: null, text: "" };
    renderPrivate();
    act(() => post(`/cases/${S.case.id}/private/${who}`, { text }));
  };
  $("#portal-back").onclick = () => $("#portal").classList.remove("on");
  $("#lex-search").oninput = renderLexicon;
  new ResizeObserver(drawLines).observe($("#room"));
  addEventListener("resize", drawLines);
}

init().catch((e) => toast(e.message));
