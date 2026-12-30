import * as api from "./backend.js";
import { mountVote } from "./voteui.js";
import { LAYERS, gradient, plan } from "./plan.js";
import { lines } from "./charts.js";
import { pages } from "./pages.js";
import { judge } from "./judge.js";
import { createTwin } from "./twin.js";

export const $ = (s, el = document) => el.querySelector(s);
export const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;" }[c]));
export const inr = n => "₹" + Math.round(n).toLocaleString("en-IN");
const ICON = { live:"M4 20V9l8-5 8 5v11zM9 20v-6h6v6", flex:"M3 17c4 0 4-10 9-10s5 10 9 10M3 21h18", lab:"M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8", data:"M4 20V4M4 20h16M8 16v-4M12 16V8M16 16v-6", health:"M3 12h4l3-7 4 14 3-7h4", link:"M9 7H6a3 3 0 0 0-3 3v4a3 3 0 0 0 3 3h3M15 7h3a3 3 0 0 1 3 3v4a3 3 0 0 1-3 3h-3M8 12h8", votes:"M4 5h16v11H9l-5 4zM9 10.500l2 2 4-4", money:"M7 4h10M7 8h10M7 4c7 0 7 8 0 8l7 8" };
const VIEWS = { live:"Live building", flex:"Flexibility engine", lab:"Scenario lab", data:"Energy and comfort", health:"Equipment health", link:"Integration", votes:"Occupant feedback", money:"Deployment and cost" };
const FEEDBACK = { none:"No votes yet", stale:"Only old votes", sparse:"Too few votes to act", comfortable:"Most are comfortable", majority_hot:"Most say too hot", majority_cold:"Most say too cold", split:"People disagree", mixed:"No clear majority" };

export const app = { S:null, F:null, scrub:null, sel:null, layer:"comfort", view:"live", link:null, twin:null, twoD:false, FEEDBACK, act, toast, openPhone, qr, inr, goto:setView, select, setLayer, api, inspector };

export function qr(text) { try { const q = qrcode(0, "M"); q.addData(text); q.make(); return q.createSvgTag({ scalable:true, margin:2 }); } catch { return ""; } }
let tt; export function toast(m) { $(".toast")?.remove(); const t = document.createElement("div"); t.className = "toast"; t.role = "status"; t.textContent = m; document.body.append(t); clearTimeout(tt); tt = setTimeout(() => t.remove(), 4500); }
export async function act(action, body, quiet) { try { return await api.act(action, body); } catch (e) { if (quiet) throw e; toast(e.message); return undefined; } }

function shell() {
  $("#app").innerHTML = `<header class="top"><a class="brand" href="#live" style="color:inherit;text-decoration:none"><svg viewBox="0 0 64 64" aria-hidden="true"><use href="#lg"/></svg><span>ComfortVote <i>Flex</i></span></a>
    <select id="city" aria-label="Building"><option value="delhi">Reference clinic, Delhi</option><option value="jaipur">Same clinic in Jaipur</option><option value="mumbai">Same clinic in Mumbai</option><option value="bengaluru">Same clinic in Bengaluru</option><option value="shimla">Same clinic in Shimla</option></select>
    <span class="chip sim" id="src">Simulated</span><span class="now"><b id="clock"></b> <span class="soft small" id="wx"></span></span><span class="sp"></span><span class="chip opt" id="net" hidden>Internet down</span><button class="btn main" id="judge">Judge Mode</button></header>
    <nav class="rail" aria-label="Views">${Object.entries(VIEWS).map(([k, n]) => `<button data-view="${k}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[k]}"/></svg>${n}</button>`).join("")}</nav>
    <main id="main" tabindex="-1"><div class="live" id="v-live"><section class="stage" id="stage" aria-label="3D building"><div class="layers"><div class="seg lay" role="group" aria-label="Show">${Object.entries(LAYERS).map(([k, l]) => `<button data-layer="${k}">${l.name}</button>`).join("")}</div><select class="laysel" id="laysel" aria-label="Show" style="width:auto">${Object.entries(LAYERS).map(([k, l]) => `<option value="${k}">${l.name}</option>`).join("")}</select>
      <div class="seg" role="group" aria-label="Camera">${[["home", "Reset view"], ["roof", "Roof"], ["explode", "Exploded"], ["compare", "Compare"], ["flat", "2D plan"], ["full", "Full screen"]].map(([k, n]) => `<button data-cam="${k}">${n}</button>`).join("")}</div></div>
      <div class="flat" id="flat" hidden></div><div class="legend" id="legend"></div></section>
      <aside class="side" id="side" aria-label="Details"></aside>
      <div class="time"><button class="btn play" id="play" aria-label="Play"></button><div class="seg" role="group" aria-label="Speed">${[["slow", "Slow"], ["normal", "Normal"], ["fast", "Day in 60 s"]].map(([k, n]) => `<button data-speed="${k}">${n}</button>`).join("")}</div>
        <div class="track" id="track"><svg aria-hidden="true" preserveAspectRatio="none" viewBox="0 0 1000 60"></svg><input type="range" min="0" max="120" aria-label="Time of day"></div><button class="btn" id="tolive" hidden>Back to now</button><select id="scen" aria-label="Scenario"></select><button class="btn" id="reset">Restart</button></div></div>
      ${Object.keys(VIEWS).filter(k => k !== "live").map(k => `<div class="page" id="v-${k}" hidden></div>`).join("")}</main>`;
  document.body.insertAdjacentHTML("beforeend", `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><g id="lg"><path d="M8 58V20L32 6l24 14v38z" fill="#10251f" stroke="#3dcd58" stroke-width="3.5" stroke-linejoin="round"/><g fill="#a7f3d0">${[0, 120, 240].map(d => `<path d="M32 30c-3-6-3-12 1-16 4 3 5 10 1.5 16z" transform="rotate(${d} 32 32)"/>`).join("")}<circle cx="32" cy="32" r="3.2"/></g><path d="M41 50l4.500 4.500L55 44" fill="none" stroke="#42d9f5" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></g></svg>`);
}

// ---------- live panel ----------
const num = (v, u = "") => v == null ? "–" : v + u;
const pct = (v, s) => v == null ? "–" : `${v}%<small> ±${s}</small>`;
function overview() {
  const { S, F } = app, r15 = S.flex.find(x => x.minutes === 30), e = S.event;
  const saved = app.scrub ? F.base_kwh - F.kwh : S.saved_kwh, p = F.base_kwh ? 100 * saved / F.base_kwh : 0;
  const busy = e && ["active", "recovery"].includes(e.phase);
  return `<dl class="nums"><div><dt>Power now</dt><dd>${F.kw.toFixed(1)} <small>kW</small></dd></div><div><dt>Can give up, 30 min</dt><dd>${S.control !== "flex" ? "–" : busy ? "<small>In an event</small>" : r15 ? `${r15.kw.toFixed(1)} <small>kW</small>` : "–"}</dd></div>
    <div><dt>Predicted comfort</dt><dd>${pct(F.comfort, F.spread)}</dd></div><div><dt>Voted, last 30 min</dt><dd>${F.coverage}%<small> of people</small></dd></div>
    <div><dt>Saved vs fixed ${S.base_sp}°C</dt><dd class="${saved < 0 ? "warn" : ""}">${saved.toFixed(1)} <small>kWh, ${p.toFixed(0)}%</small></dd></div><div><dt>Saved today</dt><dd>${inr(saved * S.params.tariff)}</dd></div></dl>
    ${S.control === "conventional" ? `<p class="why warn">Old controls are running: 22°C everywhere, always on.</p>` : ""}${e && e.phase !== "rejected" ? eventMini(e) : ""}
    <ul class="rowlist">${F.rooms.map(r => `<li><button class="row" data-room="${r.id}"><h3><span>${r.name}</span><span class="${r.alerts.length ? "warn" : "soft"}">${r.ac ? `${r.setpoint}°C${r.fan ? " + fan" : ""}` : "Off"}</span></h3><span class="small soft">${esc(r.alerts[0] || r.reason)}</span></button></li>`).join("")}</ul>${qrBlock(app.sel || "waiting")}`;
}
function eventMini(e) {
  const last = [...e.curve, ...e.recovery].at(-1);
  const text = { proposed:`Asked for ${e.asked} kW for ${e.minutes} min. ${e.met ? "Can be met in full." : `Can promise ${e.offer_kw.toFixed(1)} kW.`}`, active:`Giving ${(last?.delivered ?? 0).toFixed(1)} kW of ${e.target?.toFixed(1)} kW promised.`, recovery:`Over. Rooms are returning, ${Math.max(0, -(last?.delivered ?? 0)).toFixed(1)} kW extra now.`, done:e.report ? `Finished: ${e.report.delivered.toFixed(1)} kW average, ${e.report.covered}% of the promise covered.` : "" }[e.phase];
  return `<p class="why">Simulated grid event<br><span style="font-weight:500">${text}</span> <button class="btn" data-view="flex" style="min-height:32px;padding:3px 10px;margin-top:6px">Open event</button></p>`;
}
export function qrBlock(room) {
  const r = app.F.rooms.find(x => x.id === room), url = app.link.link?.(room);
  return `<div class="qr">${url ? `<div class="code" aria-label="QR code for ${r.name}">${qr(url)}</div>` : `<div class="code" style="display:grid;place-items:center;color:#081512;text-align:center;font-size:13px;font-weight:650;line-height:1.25">QR needs the server version</div>`}<div><h3>Vote for ${r.name}</h3><p class="small soft">${url ? "Scan with a phone. No app, no login." : "Phones cannot reach this preview. Vote on this screen instead."}</p><button class="btn" data-phone="${room}" style="margin-top:8px;min-height:36px;padding:5px 12px">Vote on this screen</button></div></div>`;
}
let previewOf = "";
function inspector() {
  const { S, F } = app, r = F.rooms.find(x => x.id === app.sel), f = r.feedback, c = f.counts, v = Object.entries(c).filter(([, n]) => n).map(([k, n]) => `${n} ${{ hot:"too hot", ok:"OK", cold:"too cold" }[k]}`).join(", ");
  const act_ = r.temp == null ? "" : `<div class="block" style="margin-top:14px"><h3>What if this room changed?</h3><div class="form" style="grid-template-columns:1fr 1fr;margin-top:8px"><label>Setpoint °C<input id="p-sp" type="number" min="16" max="30" step=".5" value="${r.setpoint}"></label><label>Fan<select id="p-fan"><option value="1" ${r.fan ? "selected" : ""}>On</option><option value="" ${r.fan ? "" : "selected"}>Off</option></select></label></div><p id="p-out" class="small" style="margin-top:8px" role="status"></p><div class="acts"><button class="btn" id="p-try">Predict</button>${r.protected ? "" : `<button class="btn" id="p-set">Hold for 1 hour</button>${r.override != null ? `<button class="btn" id="p-clear">Back to automatic</button>` : ""}`}</div></div>`;
  return `<button class="btn" data-room="" style="min-height:34px;padding:4px 12px">All rooms</button><h2 style="margin-top:12px;font-size:22px">${r.name}</h2><p class="soft">${r.occupied == null ? "Occupancy unknown" : r.people ? `${r.people} people` : "Empty"}${r.source === "gateway" ? ", reading from the gateway" : ", simulated sensor"}</p>
    <p class="why">${esc(r.reason)}</p>${r.alerts.map(a => `<p class="warn">${esc(a)}</p>`).join("")}${r.grid ? `<p class="good">${r.grid.released ? "Released from the grid event" : r.grid.offset ? `Giving ${Math.max(0, r.grid.kw).toFixed(2)} kW to the grid event` : "In the grid event, not needed yet"}</p>` : ""}
    <dl class="facts one"><div><dt>Temperature</dt><dd>${num(r.temp, "°C")}${r.temp == null ? "" : `, feels ${r.feels}°C`}</dd></div><div><dt>Humidity</dt><dd>${num(r.rh, "%")}</dd></div><div><dt>CO₂</dt><dd class="${r.co2 > 1000 ? "warn" : ""}">${num(r.co2, " ppm")}</dd></div><div><dt>Sun through window</dt><dd>${Math.round(r.sun_kw * 1000)} W</dd></div>
      <div><dt>AC</dt><dd>${r.ac ? `${r.setpoint}°C, ${r.ac_kw.toFixed(2)} kW` : "Off"}</dd></div><div><dt>Fan and lights</dt><dd>Fan ${r.fan ? "on" : "off"}, lights ${r.lights ? "on" : "off"}</dd></div><div><dt>AC health</dt><dd class="${r.health > 1.2 ? "warn" : ""}">${r.learning ? "Learning its reference" : `${Math.round(r.health * 100)}% of reference`}</dd></div></dl>
    <h3 style="margin-top:16px">Feedback, last 30 minutes</h3><dl class="facts one"><div><dt>Votes</dt><dd>${v || "None"}</dd></div><div><dt>Reading</dt><dd>${FEEDBACK[f.state]}${f.repeated ? ", repeated" : ""}</dd></div><div><dt>Said OK</dt><dd>${f.observed == null ? "Not known" : f.observed + "%"}</dd></div><div><dt>Coverage</dt><dd>${f.coverage}% of people</dd></div><div><dt>Predicted comfortable</dt><dd>${r.comfort}% ±${r.spread}</dd></div><div><dt>Confidence</dt><dd>${r.confidence}${r.temp == null ? "" : `, data ${r.age} min old`}</dd></div></dl>${app.scrub ? "" : act_}${app.scrub ? "" : qrBlock(r.id)}`;
}
function drawSide() {
  const el = $("#side"), keep = document.activeElement?.closest?.("#side") && ["INPUT", "SELECT"].includes(document.activeElement.tagName); if (keep) return;
  const id = document.activeElement?.closest?.("#side") && (document.activeElement.id || document.activeElement.dataset.room), top = el.scrollTop, out = $("#p-out")?.textContent, sp = $("#p-sp")?.value, fan = $("#p-fan")?.value;
  el.innerHTML = app.sel ? inspector() : overview(); el.scrollTop = top;
  if (previewOf === app.sel && out) { $("#p-out") && ($("#p-out").textContent = out); if ($("#p-sp")) { $("#p-sp").value = sp; $("#p-fan").value = fan; } } else previewOf = "";
  if (id) (document.getElementById(id) || el.querySelector(`[data-room="${id}"]`))?.focus({ preventScroll:true });
}
let hist = [], histAt = -1;
async function drawTrack() {
  const { S } = app; if (S.version !== histAt) { histAt = S.version; const f = S.frame, i = hist.findIndex(h => h.k === f.k); if (i >= 0) hist = hist.slice(0, i + 1); if (!hist.length || f.k > hist.at(-1).k + 1 || app.reload) { app.reload = false; hist = await act("history", {}, true).catch(() => hist); } else if (i < 0) hist.push(f); else hist[i] = f; }
  if (!hist.length) return; const top = Math.max(18, ...hist.map(h => h.base_kw)), X = k => k / 120 * 1000, Y = v => 56 - v / top * 50, p = key => hist.map((h, i) => `${i ? "L" : "M"}${X(h.k).toFixed(1)} ${Y(h[key]).toFixed(1)}`).join(""), now = app.F.k, ev = hist.filter(h => h.target != null);
  $("#track svg").innerHTML = `${ev.length ? `<rect x="${X(ev[0].k)}" y="0" width="${Math.max(4, X(ev.at(-1).k) - X(ev[0].k))}" height="60" fill="var(--amber)" opacity=".18"/>` : ""}<path d="M0 56H1000" stroke="var(--line-2)"/><path d="${p("base_kw")}" fill="none" stroke="var(--soft)" stroke-width="1.5" vector-effect="non-scaling-stroke"/><path d="${p("kw")}L${X(hist.at(-1).k)} 56L${X(hist[0].k)} 56Z" fill="var(--green)" opacity=".18"/><path d="${p("kw")}" fill="none" stroke="var(--green)" stroke-width="2.200" vector-effect="non-scaling-stroke"/><path d="M${X(now)} 0V60" stroke="var(--text)" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
  const inp = $("#track input"); if (document.activeElement !== inp || !app.scrub) inp.value = now; inp.setAttribute("aria-valuetext", app.F.t);
}
app.history = () => hist;

function draw() {
  const { S } = app; if (!S) return; app.F = app.scrub || S.frame; const F = app.F;
  $("#clock").textContent = F.t; $("#wx").textContent = `${S.month}, ${F.tout}°C outside, ${F.rh_out}% RH`; $("#net").hidden = S.online; $("#city").value = S.params.city;
  $("#src").textContent = F.rooms.some(r => r.source === "gateway") ? "Simulated + gateway" : api.label();
  $("#play").innerHTML = S.playing ? `<svg viewBox="0 0 16 16"><path d="M3 2h4v12H3zM9 2h4v12H9z"/></svg>` : `<svg viewBox="0 0 16 16"><path d="M4 2l10 6-10 6z"/></svg>`; $("#play").setAttribute("aria-label", S.playing ? "Pause" : "Play");
  document.querySelectorAll("[data-speed]").forEach(b => b.setAttribute("aria-pressed", b.dataset.speed === S.speed)); if ($("#scen").value !== S.scenario) $("#scen").value = S.scenario; $("#tolive").hidden = !app.scrub;
  app.twin?.update(F, S.params, !!S.event && S.event.phase === "active");
  if (app.view === "live") { drawSide(); drawTrack(); if (app.twoD) $("#flat").innerHTML = plan(F.rooms, { layer:app.layer, sel:app.sel }); }
  else pages[app.view].update($(`#v-${app.view}`), app);
  app.onDraw?.();
}
function setLayer(l) { app.layer = l; document.querySelectorAll("[data-layer]").forEach(b => b.setAttribute("aria-pressed", b.dataset.layer === l)); $("#laysel").value = l; const L = LAYERS[l]; $("#legend").innerHTML = `${L.legend}<i style="background:${gradient(l)}"></i><div>${L.ends.map(x => `<span>${x}</span>`).join("")}</div>`; app.twin?.layer(l); if (app.twoD && app.F) $("#flat").innerHTML = plan(app.F.rooms, { layer:l, sel:app.sel }); }
function select(id, move = true) { app.sel = id || null; app.twin?.select(app.sel, move); $("#side").scrollTop = 0; previewOf = ""; if (app.F) draw(); }
export function setView(v, push = true) {
  if (!VIEWS[v]) v = "live"; app.view = v; for (const k in VIEWS) $(`#v-${k}`).hidden = k !== v; document.querySelectorAll(".rail [data-view]").forEach(b => b.dataset.view === v ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  const el = $(`#v-${v}`); if (v !== "live" && !el.dataset.ready) { pages[v].build(el, app); el.dataset.ready = 1; }
  app.twin?.pause(v !== "live"); $("#main").scrollTop = 0; if (innerWidth < 821) scrollTo(0, 0); if (push && location.hash.slice(1) !== v) location.hash = v; document.title = `${VIEWS[v]} | ComfortVote Flex`; if (app.S) draw();
}
function flat(on, why) { app.twoD = on; $("#flat").hidden = !on; $("#stage canvas")?.toggleAttribute("hidden", on); const l = $("#stage .labels"); if (l) l.hidden = on; document.querySelector('[data-cam="flat"]').setAttribute("aria-pressed", on); if (why) { toast(why); document.querySelectorAll('[data-cam]:not([data-cam="flat"]):not([data-cam="full"])').forEach(b => b.disabled = true); } if (app.F) draw(); }
let unmount; function openPhone(room) { const d = $("#phone"); unmount?.(); unmount = mountVote(d.firstElementChild, { room, code:app.link.code?.(room), api:api.voteApi(), onClose:() => d.close() }); d.showModal(); d.onclose = () => { unmount?.(); unmount = null; }; }

document.addEventListener("click", async e => {
  const b = e.target.closest("button, [data-room]"); if (!b) return; const d = b.dataset;
  if (d.view) return setView(d.view); if (d.layer) return setLayer(d.layer); if (d.speed) return act("speed", { speed:d.speed }); if (d.phone) return openPhone(d.phone);
  if (d.room !== undefined && (b.closest("#side") || b.closest("#flat"))) return select(d.room);
  if (d.cam) { const on = b.getAttribute("aria-pressed") !== "true"; if (d.cam === "home") return select(null); if (d.cam === "flat") return flat(on); if (d.cam === "full") return document.fullscreenElement ? document.exitFullscreen() : $("#v-live").requestFullscreen?.().catch(() => toast("Full screen is not available here")); b.setAttribute("aria-pressed", on); if (d.cam === "explode") app.twin?.explode(on); if (d.cam === "roof") app.twin?.roof(on); if (d.cam === "compare") { app.twin?.compare(on); if (on) toast("Left: every AC fixed. Right: ComfortVote Flex. Same people, same weather."); } return; }
  const sp = () => ({ room:app.sel, setpoint:+$("#p-sp").value, fan:!!$("#p-fan").value });
  if (b.id === "play") { app.scrub = null; return act(app.S.playing ? "pause" : "play"); }
  if (b.id === "tolive") { app.scrub = null; return draw(); }
  if (b.id === "reset") return load(app.S.scenario);
  if (b.id === "judge") return api.ready() ? judge(app) : toast(api.notReady());
  if (b.id === "p-try") { const r = await act("preview", sp()); if (r) { previewOf = app.sel; $("#p-out").textContent = `In an hour: ${r.temps.at(-1)}°C, ${r.kw.toFixed(2)} kW on average (${r.now_kw.toFixed(2)} if nothing changes). Predicted comfortable: ${r.comfort.at(-1)}% (${r.comfort_now}% if nothing changes).`; } return; }
  if (b.id === "p-set") { const s = sp(); if (await act("override", { room:s.room, setpoint:s.setpoint, hours:1 }) !== undefined) toast(`Held at ${s.setpoint}°C for 1 hour of building time`); return; }
  if (b.id === "p-clear") return act("clear", { room:app.sel });
});
document.addEventListener("keydown", e => { if ((e.key === "Enter" || e.key === " ") && e.target.matches?.("svg [data-room]")) { e.preventDefault(); e.target.dispatchEvent(new MouseEvent("click", { bubbles:true })); } });
export async function load(id) { app.scrub = null; app.reload = true; hist = []; app.sel = null; app.twin?.select(null); const r = await act("scenario", { id }); await act("play"); return r; }
app.load = load;

const step = m => { const e = $("#bootmsg"); if (e) e.textContent = m; };
async function boot() {
  step("Preparing the simulation…"); shell(); const s = await api.start("normal", step); app.link = s;
  const list = await fetchScenarios(); $("#scen").innerHTML = Object.entries(list).map(([k, v]) => `<option value="${k}">${esc(v.title)}</option>`).join("") + `<option value="judge" hidden>Judge Mode</option>`; app.scenarios = list;
  api.listen(m => { if (m.lost) { $("#src").textContent = "Reconnecting…"; return; } if (m.ended) { toast("This session ended. Reload the page for a new one."); return; } if (app.S && m.state.version < app.S.version && m.state.scenario === app.S.scenario) return; if (m.fresh) { app.scrub = null; app.reload = true; } app.S = m.state; draw(); });
  app.S = s.state; app.reload = true;
  step("Drawing the building…"); await new Promise(r => setTimeout(r, 0));
  try { app.twin = createTwin($("#stage"), { onPick:id => select(id), onSlow:() => {} }); } catch (e) { console.warn("3D is not available:", e.message); }
  setLayer("comfort"); setView(location.hash.slice(1) || "live", false); if (!app.twin) flat(true, "3D is not available on this device, so the 2D plan is shown."); draw();
  $("#boot").remove();
  $("#city").onchange = e => { app.reload = true; act("params", { city:e.target.value }).then(() => act("play")); }; $("#scen").onchange = e => load(e.target.value); $("#laysel").onchange = e => setLayer(e.target.value);
  $("#track input").oninput = async e => { const k = +e.target.value; if (k >= app.S.frame.k) { app.scrub = null; return draw(); } const f = await act("frame", { k }); if (f) { app.scrub = f; draw(); } };
  addEventListener("hashchange", () => setView(location.hash.slice(1), false)); document.addEventListener("visibilitychange", () => app.twin?.pause(document.hidden || app.view !== "live"));
  act("play");
}
const fetchScenarios = () => api.scenarios ? api.scenarios() : fetch("/api/flex/scenarios").then(r => r.json());
boot().catch(e => { console.error(e); $("#bootmsg").textContent = `The building could not start: ${e.message}. Reload to try again.`; });
