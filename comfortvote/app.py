"""ComfortVote prototype server (handlers are async so they never race the ticker): demo page, QR voting, manager dashboard, gateway/sensor API.

Run:  uvicorn comfortvote.app:app --host 0.0.0.0 --port 8000
"""
import asyncio
import hashlib
import hmac
import json
import os
import secrets
import socket
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import flex_api, sim
from .demo import EVENTS, DemoRoom
from .engine import Reading

STATIC = Path(__file__).parent / "static"
ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs" / "results.json"
VOTE_LOG = ROOT / "data" / "votes.csv"     # anonymous phone votes, for the user trial
VOTE_LOG_MAX = 5_000_000                   # bytes; a public link must not fill the disk
VOTE_COOLDOWN_S = 1800       # one vote per phone per room per 30 real minutes
MAX_DEMOS = 500              # demo rooms kept in memory; the oldest is dropped


def local_settings():
    """Secret (keeps printed QR codes valid across restarts) and manager PIN: environment first, else a git-ignored file."""
    path = ROOT / "local_settings.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    out = {"secret": os.environ.get("COMFORTVOTE_SECRET") or saved.get("secret") or secrets.token_hex(16),
           "pin": os.environ.get("COMFORTVOTE_PIN") or saved.get("pin") or f"{secrets.randbelow(10**6):06d}"}
    if not (os.environ.get("COMFORTVOTE_SECRET") and os.environ.get("COMFORTVOTE_PIN")) and not path.exists():
        path.write_text(json.dumps(out))
    return out["secret"].encode(), out["pin"]


SECRET, PIN = local_settings()
VOTE_KINDS = {"hot", "ok", "cold", "dark", "glare"}


def qr_token(room):
    """Permanent per-room code, so a printed sticker keeps working."""
    return hmac.new(SECRET, room.encode(), hashlib.sha256).hexdigest()[:10]


def token_valid(room, k):
    return hmac.compare_digest(k.encode(), qr_token(room).encode())


def device_hash(device):
    return hashlib.sha256(SECRET + device.encode()).hexdigest()[:16]   # no raw device id is stored


def in_cooldown(last_votes, key):
    """True if `key` voted in the last 30 minutes; also forgets older votes."""
    now = time.time()
    for k in [k for k, t in last_votes.items() if now - t >= VOTE_COOLDOWN_S]:
        del last_votes[k]
    return key in last_votes


def log_vote(room, kind, h, accepted):
    VOTE_LOG.parent.mkdir(exist_ok=True)
    size = VOTE_LOG.stat().st_size if VOTE_LOG.exists() else 0
    if size < VOTE_LOG_MAX:
        with VOTE_LOG.open("a", encoding="utf-8") as f:
            f.write(("" if size else "time,room,vote,phone,counted\n")
                    + f"{time.strftime('%Y-%m-%d %H:%M:%S')},{room},{kind},{h},{int(accepted)}\n")


pin_failures = []


async def manager(x_pin: str = Header("")):
    """Guards everything that changes the building. shortcut: one shared PIN and a global retry limit, use accounts for real sites."""
    now = time.time()
    pin_failures[:] = [t for t in pin_failures if now - t < 60]
    if len(pin_failures) >= 10:
        raise HTTPException(429, "Too many wrong PINs. Wait a minute.")
    if not hmac.compare_digest(x_pin.encode(), PIN.encode()):
        pin_failures.append(now)
        raise HTTPException(401, "Wrong PIN")


class LiveSite:
    """Live demo: ComfortVote building and a shadow baseline building fed the same occupants."""

    def __init__(self, seed=11):
        self.occ = sim.Occupants(seed)
        self.base, self.cv = sim.Building("baseline", seed), sim.Building("comfortvote", seed)
        self.clock = sim.Clock(month=2)                    # start in May
        self.running, self.seconds_per_tick, self.dr = True, 2.0, "auto"
        self.pending, self.last_vote, self.sensors, self.last_reason = {}, {}, {}, {}
        self.ticks, self.history, self.log = 0, [], []
        self.kwh_base = self.kwh_cv = 0.0
        self._new_day()
        self.step()                                       # so every room has a reading + decision

    def _new_day(self):
        self.base.start_day(self.clock)
        self.cv.start_day(self.clock)
        self.history = []

    def grid(self):
        return sim.dr_window(self.clock) if self.dr == "auto" else self.dr

    def step(self):
        people = self.occ.step()
        overrides = {rid: r for rid, (r, until) in self.sensors.items() if until > self.ticks}
        grid, label = self.grid(), self.clock.label()
        votes, self.pending = self.pending, {}
        kb = self.base.step(self.clock, people)
        kc = self.cv.step(self.clock, people, grid, votes, overrides)
        self.kwh_base += kb * sim.DT
        self.kwh_cv += kc * sim.DT
        self.history.append((label[-5:], round(kb, 2), round(kc, 2)))
        for rid, rs in self.cv.rooms.items():      # log each room's decision when it changes
            if rs.decision.reason != self.last_reason.get(rid):
                self.last_reason[rid] = rs.decision.reason
                self.log.append((label, rs.spec.cfg.name, rs.decision.reason))
        self.log = self.log[-30:]
        self.ticks += 1
        if self.clock.advance():
            self._new_day()

    def vote(self, room, kind, device):
        rs = self.cv.rooms[room]
        if rs.reading and not rs.reading.occupied:
            return False, "This room shows as empty right now, so the vote was not counted."
        key = (device_hash(device), room)
        if in_cooldown(self.last_vote, key):
            return False, "You already voted in the last 30 minutes. Thanks!"
        self.last_vote[key] = time.time()
        self.pending.setdefault(room, {})
        self.pending[room][kind] = self.pending[room].get(kind, 0) + 1
        return True, {"hot": "Noted. Within 15 minutes the fan comes on, then the AC cools 0.5°C if needed.",
                      "cold": "Noted. Within 15 minutes the fan goes off, then the room warms 0.5°C (within safe limits).",
                      "ok": "Thanks! Your OK lets the room save energy.",
                      "dark": "Lights will switch on.",
                      "glare": "Facility manager alerted to adjust blinds."}[kind]

    def room_json(self, rid, public=False):
        rs, b = self.cv.rooms[rid], self.base.rooms[rid]
        r, d = rs.reading, rs.decision
        out = dict(id=rid, name=rs.spec.cfg.name, temp=round(rs.temp, 1), rh=round(rs.rh), co2=round(rs.co2),
                   occupied=bool(r and r.occupied), air="Good" if rs.co2 < 1000 else "Stuffy",
                   setpoint=d.setpoint if d else None)
        if public:
            return out
        return out | dict(ac_on=d.ac_on, fan_on=d.fan_on, lights_on=d.lights_on, reason=d.reason,
                          alerts=self.cv.alerts.get(rid, []), votes=rs.votes, exempt=rs.spec.cfg.exempt,
                          kw=round(rs.kw, 2), baseline_kw=round(b.kw, 2), override=rs.ctrl.override_ticks > 0,
                          live_sensor=rid in self.sensors and self.sensors[rid][1] > self.ticks)

    def state(self):
        saved = self.kwh_base - self.kwh_cv
        s, b = self.cv.summary(), self.base.summary()
        return dict(clock=self.clock.label(), running=self.running, seconds_per_tick=self.seconds_per_tick,
                    grid=self.grid(), dr=self.dr, weather=dict(zip(("month", "tmin", "tmax", "rh"),
                                                                   sim.WEATHER[self.clock.month])),
                    kwh_base=round(self.kwh_base, 1), kwh_cv=round(self.kwh_cv, 1), saved_kwh=round(saved, 1),
                    saved_pct=round(100 * saved / self.kwh_base, 1) if self.kwh_base else 0,
                    saved_rupees=round(saved * sim.TARIFF), co2_kg=round(saved * sim.GRID_KG_PER_KWH),
                    comfort_pct=round(s["comfort_pct"]), comfort_base_pct=round(b["comfort_pct"]),
                    good_air_pct=round(s["good_air_pct"]), good_air_base_pct=round(b["good_air_pct"]),
                    ok_vote_pct=round(s["ok_vote_pct"]),
                    rooms=[self.room_json(r) for r in self.cv.rooms], history=self.history, log=self.log[::-1])


site = LiveSite()
demos = {}                   # session id -> DemoRoom, one per visitor


async def ticker():
    while True:
        if site.running:
            site.step()
        await asyncio.sleep(site.seconds_per_tick)


@asynccontextmanager
async def lifespan(_):
    tasks = [asyncio.create_task(ticker()), asyncio.create_task(flex_api.ticker())]
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="ComfortVote Flex prototype", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def room_or_404(room):
    if room not in site.cv.rooms:
        raise HTTPException(404, "Unknown room")
    return room


def demo_or_404(sid):
    if sid not in demos:
        raise HTTPException(404, "This demo has ended. Reload the demo page.")
    demos[sid] = demos.pop(sid)         # most recently used last
    return demos[sid]


def lan_ip(request):
    """This laptop's Wi-Fi address, so a phone can reach a page opened as localhost."""
    if request.url.hostname not in ("localhost", "127.0.0.1"):
        return None
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))     # no packet is sent; just picks the LAN interface
            return s.getsockname()[0]
    except OSError:
        return None


flex_api.setup(STATIC, ROOT, qr_token, lan_ip, device_hash)
app.include_router(flex_api.router)


@app.get("/classic")
async def demo_page():
    return FileResponse(STATIC / "demo.html")


@app.get("/manager")
async def dashboard():
    return FileResponse(STATIC / "dashboard.html")


@app.get("/vote/{room}")
async def vote_page(room: str):
    if not room.startswith("demo-"):    # an ended demo still gets the page, which explains itself
        room_or_404(room)
    return FileResponse(STATIC / "vote.html")


@app.get("/qr")
async def qr_page():
    return FileResponse(STATIC / "qr.html")


@app.get("/api/state")
async def state():
    return site.state()


@app.get("/api/room/{room}")
async def room_info(room: str):
    if room.startswith("demo-"):
        return demo_or_404(room[5:]).room()
    return site.room_json(room_or_404(room), public=True)


class VoteIn(BaseModel):
    kind: str
    device: str = Field(min_length=8, max_length=64)
    k: str = Field("", max_length=64)


@app.post("/api/vote/{room}")
async def vote(room: str, v: VoteIn):
    demo = demo_or_404(room[5:]) if room.startswith("demo-") else None
    if not demo:
        room_or_404(room)
    if v.kind not in VOTE_KINDS:
        raise HTTPException(400, "Unknown vote")
    if not token_valid(room, v.k):
        raise HTTPException(403, "This link is not from the room's QR code. Please scan the sticker.")
    h = device_hash(v.device)
    if not demo:
        ok, msg = site.vote(room, v.kind, v.device)
    elif in_cooldown(demo.voted, h):
        ok, msg = False, "You already voted in the last 30 minutes. To try again, restart the demo on the big screen."
    else:
        ok, msg = demo.event(v.kind, "phone")
        if ok:
            demo.voted[h] = time.time()
    log_vote("demo" if demo else room, v.kind, h, ok)
    return {"accepted": ok, "message": msg}


@app.post("/api/demo")
async def demo_start(request: Request):
    sid = secrets.token_hex(6)
    demos[sid] = DemoRoom()
    while len(demos) > MAX_DEMOS:
        del demos[next(iter(demos))]
    return {"id": sid, "vote_path": f"/vote/demo-{sid}?k={qr_token(f'demo-{sid}')}", "lan_ip": lan_ip(request)}


@app.get("/api/demo/{sid}")
async def demo_state(sid: str):
    return demo_or_404(sid).state()


@app.post("/api/demo/{sid}/{event}")
async def demo_event(sid: str, event: str):
    demo = demo_or_404(sid)
    if event == "reset":
        seq = demo.seq
        demos[sid] = demo = DemoRoom()
        demo.seq = seq + 1              # so open pages notice
    elif event in VOTE_KINDS or event in EVENTS:
        demo.event(event)
    else:
        raise HTTPException(400, "Unknown event")
    return demo.state()


@app.get("/api/auth", dependencies=[Depends(manager)])
async def auth():
    return {"ok": True}


@app.get("/api/votes.csv", dependencies=[Depends(manager)])
async def votes_csv():
    if not VOTE_LOG.exists():
        raise HTTPException(404, "No phone votes yet")
    return FileResponse(VOTE_LOG, media_type="text/csv", filename="votes.csv")


class ControlIn(BaseModel):
    running: bool | None = None
    seconds_per_tick: float | None = Field(None, ge=0.2, le=30)
    dr: str | None = Field(None, pattern="^(auto|normal|precool|peak)$")
    step: bool = False


@app.post("/api/control", dependencies=[Depends(manager)])
async def control(c: ControlIn):
    if c.running is not None:
        site.running = c.running
    if c.seconds_per_tick:
        site.seconds_per_tick = c.seconds_per_tick
    if c.dr:
        site.dr = c.dr
    if c.step:
        site.step()
    return site.state()


class OverrideIn(BaseModel):
    setpoint: float = Field(ge=16, le=30)
    hours: float = Field(1, gt=0, le=12)


@app.post("/api/override/{room}", dependencies=[Depends(manager)])
async def override(room: str, o: OverrideIn):
    ctrl = site.cv.rooms[room_or_404(room)].ctrl
    ctrl.override_setpoint, ctrl.override_ticks = o.setpoint, int(o.hours / sim.DT)
    return {"ok": True}


@app.delete("/api/override/{room}", dependencies=[Depends(manager)])
async def clear_override(room: str):
    site.cv.rooms[room_or_404(room)].ctrl.override_ticks = 0
    return {"ok": True}


class TelemetryIn(BaseModel):
    temp: float = Field(ge=-10, le=60)
    rh: float = Field(ge=0, le=100)
    co2: float = Field(ge=300, le=10000)
    lux: float = Field(ge=0, le=200000)
    occupied: bool


@app.post("/api/telemetry/{room}", dependencies=[Depends(manager)])
async def telemetry(room: str, t: TelemetryIn):
    """A real sensor node (ESP32 etc.) posts readings here; they replace the simulated room for 4 ticks."""
    site.sensors[room_or_404(room)] = (Reading(**t.model_dump()), site.ticks + 4)
    return {"ok": True}


@app.get("/api/commands/{room}")
async def commands(room: str):
    """What the edge gateway should send to the IR blaster, fan switch and light relay."""
    d = site.cv.rooms[room_or_404(room)].decision
    return {"ac_on": d.ac_on, "setpoint": d.setpoint, "fan_on": d.fan_on, "lights_on": d.lights_on,
            "reason": d.reason} if d else {}


@app.get("/api/qr", dependencies=[Depends(manager)])
async def qr_links(request: Request):
    return {"lan_ip": lan_ip(request),
            "rooms": [{"id": r, "name": rs.spec.cfg.name, "k": qr_token(r)} for r, rs in site.cv.rooms.items()]}


@app.get("/api/season")
async def season():
    """Full-season results written by scripts/season_report.py."""
    return FileResponse(RESULTS, media_type="application/json")
