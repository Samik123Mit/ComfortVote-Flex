// Browser preview: the same Python files as the server, run by Pyodide inside the page. One viewer, one building.
import { FILES, SCENARIOS, VALIDATION } from "./bundle.js";
import { RECORDING } from "./recording.js";
export const mode = "browser";
const BASE = globalThis.PYODIDE_BASE || "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/", GAP = { slow:2000, normal:1000, fast:500 };
const MIRROR = "https://cdn.jsdelivr.net/npm/pyodide@0.27.7/";
let py, listener, state, recording = RECORDING, at = 0, phase = "loading", why = "";
const within = (ms, p, what) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error(what)), ms))]);
const script = src => new Promise((ok, no) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => no(new Error("the Python runtime was blocked or not found")); document.head.append(s); });
function call(action, body = {}) { const r = JSON.parse(py(action, JSON.stringify(body))); if (r.error) throw Object.assign(new Error(r.error), { status:400 }); return r; }
function tell(fresh) { state = call("state").result; listener?.({ state, fresh }); }
export const ready = () => phase === "live";
export const label = () => ({ loading:"Recording, live soon", live:"Simulated, live", failed:"Recording only" }[phase]);
export const notReady = () => phase === "loading" ? "The live engine is still loading. This is a recording of a grid event until then." : `This is a recording: ${why}. The server version runs live.`;
async function engine(base) { if (!globalThis.loadPyodide) await within(45000, script(base + "pyodide.js"), "the Python runtime took too long"); return within(120000, loadPyodide({ indexURL:base }), "the Python runtime took too long"); }
export async function start() {
  state = { ...recording[0], playing:true };
  const reel = setInterval(() => { if (state.playing) { at = (at + 1) % recording.length; state = { ...recording[at], playing:true, speed:state.speed }; listener?.({ state, fresh:!at }); } }, 1500);
  live(reel); return { state };
}
async function live(reel) {
  try {
    await new Promise(r => setTimeout(r, 1200));                    // let the 3D view draw first
    const p = await engine(BASE).catch(e => { console.warn(e.message); globalThis.loadPyodide = undefined; return engine(MIRROR); });
    p.FS.mkdirTree("/app/comfortvote/flex"); for (const [f, t] of Object.entries(FILES)) p.FS.writeFile("/app/comfortvote/" + f, t);
    py = p.runPython(`
import sys, json, time
sys.path.insert(0, "/app")
from comfortvote.flex.session import FlexSession, BadRequest
S = FlexSession("normal")
def door(action, body):
    b = json.loads(body)
    try:
        if action == "state": out = S.state()
        elif action == "tick": out = S.step()
        elif action == "vote": out = S.vote(b["room"], b["kind"], b["device"], time.time())
        elif action == "consent":
            S.consents = int(b["yes"]); S.version += 1; out = dict(count=S.consents)
        elif action == "info":
            r = S.room_json(b["room"]); out = r | dict(time=S.frames[-1]["t"], online=S.online, grid_event=bool(S.event and S.event["phase"] == "active"))
        else: out = S.handle(action, b)
        return json.dumps(dict(result=out))
    except BadRequest as e:
        return json.dumps(dict(error=str(e)))
door`);
    clearInterval(reel); recording = null; phase = "live"; call("play"); tell(true);
    import("./app.js").then(m => m.app.toast("The live engine is ready. Everything can be changed now."));
    (function tick() { setTimeout(() => { if (state.playing && !document.hidden) { call("tick"); tell(); } tick(); }, GAP[state.speed]); })();
  } catch (e) { console.warn(e.message); phase = "failed"; why = e.message; listener?.({ state }); import("./app.js").then(m => m.app.toast(notReady())); }
}
export const listen = f => { listener = f; };
export async function act(action, body) {
  if (recording) { if (action === "play" || action === "pause") { state = { ...state, playing:action === "play" }; listener?.({ state }); return; } if (action === "history") return recording.slice(0, at + 1).map(s => s.frame); if (action === "frame") return recording.map(s => s.frame).reduce((a, f) => Math.abs(f.k - body.k) < Math.abs(a.k - body.k) ? f : a); if (action === "commands") return []; throw new Error(notReady()); }
  const r = call(action, body); if (!["preview", "history", "frame", "economics", "commands"].includes(action)) tell(); return r.result;
}
export const scenarios = async () => SCENARIOS;
export const validation = async () => VALIDATION;
export const files = () => ({});
const need = () => { if (recording) throw Object.assign(new Error(notReady()), { status:503 }); };
export const voteApi = () => ({ info:async room => need() || call("info", { room }).result, vote:async (room, kind, device) => { need(); const r = call("vote", { room, kind, device }).result; tell(); return r; }, consent:async (room, yes) => { need(); const r = call("consent", { yes }).result; tell(); return r; } });
