"""HTTP side of ComfortVote Flex: private demo sessions, a live stream (SSE), phone votes and the generic gateway."""
import asyncio
import hmac
import json
import secrets
import time

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from .flex import gateway
from .flex.plant import BY_ID
from .flex.scenarios import SCENARIOS
from .flex.session import SPEEDS, BadRequest, FlexSession

MAX_SESSIONS = 40                   # the least recently used is dropped
sessions = {}                       # id -> dict(s=FlexSession, token=..., due=..., used=...)
router = APIRouter()
STATIC = ROOT = qr_token = lan_ip = device_hash = None      # set by app.py


def setup(static, root, token_fn, ip_fn, hash_fn):
    global STATIC, ROOT, qr_token, lan_ip, device_hash
    STATIC, ROOT, qr_token, lan_ip, device_hash = static, root, token_fn, ip_fn, hash_fn


def find(sid):
    if sid not in sessions:
        raise HTTPException(404, "This session has ended. Reload the page for a new one.")
    x = sessions[sid] = sessions.pop(sid)
    return x


def owner(sid, token):
    x = find(sid)
    if not hmac.compare_digest(token.encode(), x["token"].encode()):
        raise HTTPException(401, "Only the presenter's screen can change this building")
    return x["s"]


async def ticker():
    """Moves every playing session on. A step takes a few milliseconds, so one loop is enough."""
    while True:
        now = time.monotonic()
        for x in list(sessions.values()):
            s = x["s"]
            if s.playing and now >= x["due"]:
                x["due"] = now + SPEEDS[s.speed]
                try:
                    s.step()
                except Exception as e:                      # one broken session must not stop the others
                    s.playing = False
                    s.note(f"Stopped by an internal error: {type(e).__name__}", "warn")
                    s.version += 1
        await asyncio.sleep(0.05)


@router.get("/")
async def flex_page():
    return FileResponse(STATIC / "flex" / "index.html")


@router.get("/v/{sid}/{room}")
async def flex_vote_page(sid: str, room: str):
    return FileResponse(STATIC / "flex" / "vote.html")


class NewSession(BaseModel):
    scenario: str = "normal"


@router.post("/api/flex")
async def create(request: Request, body: NewSession | None = None):
    sid = secrets.token_hex(6)
    try:
        s = FlexSession(body.scenario if body else "normal")
    except BadRequest as e:
        raise HTTPException(400, str(e)) from None
    sessions[sid] = dict(s=s, token=secrets.token_hex(16), due=0.0)
    while len(sessions) > MAX_SESSIONS:
        del sessions[next(iter(sessions))]
    links = {r: f"/v/{sid}/{r}?k={qr_token(f'flex-{sid}-{r}')}" for r in BY_ID}
    return dict(id=sid, token=sessions[sid]["token"], vote=links, lan_ip=lan_ip(request), state=s.state())


@router.get("/api/flex/scenarios")
async def scenarios():
    return {k: dict(title=v["title"], text=v["text"]) for k, v in SCENARIOS.items() if not v.get("hidden")}


@router.get("/api/flex/validation")
async def validation():
    f = ROOT / "docs" / "validation.json"
    if not f.exists():
        raise HTTPException(404, "Run scripts/validate.py first")
    return FileResponse(f, media_type="application/json")


@router.get("/api/flex/validation.csv")
async def validation_csv():
    f = ROOT / "docs" / "validation_runs.csv"
    if not f.exists():
        raise HTTPException(404, "Run scripts/validate.py first")
    return FileResponse(f, media_type="text/csv", filename="comfortvote-flex-validation.csv")


@router.get("/api/flex/{sid}")
async def state(sid: str):
    return find(sid)["s"].state()


@router.get("/api/flex/{sid}/stream")
async def stream(sid: str, request: Request):
    find(sid)

    async def events():
        seen, beat = -1, time.monotonic()
        while sid in sessions and not await request.is_disconnected():
            s = sessions[sid]["s"]
            if s.version != seen:
                seen = s.version
                yield f"data: {json.dumps(s.state(), ensure_ascii=False)}\n\n"
                beat = time.monotonic()
            elif time.monotonic() - beat > 10:
                yield ": still here\n\n"
                beat = time.monotonic()
            await asyncio.sleep(0.1)
        if sid not in sessions:
            yield "event: ended\ndata: {}\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/api/flex/{sid}/room/{room}")
async def room(sid: str, room: str):
    s = find(sid)["s"]
    if room not in BY_ID:
        raise HTTPException(404, "Unknown room")
    r = s.room_json(room)
    e = s.event
    return {k: r[k] for k in ("id", "name", "temp", "rh", "co2", "occupied", "setpoint", "ac", "fan", "lights", "protected")} | dict(
        time=s.frames[-1]["t"], online=s.online, grid_event=bool(e and e["phase"] == "active"))


class FlexVote(BaseModel):
    kind: str = Field(max_length=10)
    device: str = Field(min_length=8, max_length=64)
    k: str = Field("", max_length=64)


def check_code(sid, room, k):
    if room not in BY_ID:
        raise HTTPException(404, "Unknown room")
    if not hmac.compare_digest(k.encode(), qr_token(f"flex-{sid}-{room}").encode()):
        raise HTTPException(403, "This link is not from the room's QR code. Please scan it again.")


@router.post("/api/flex/{sid}/vote/{room}")
async def vote(sid: str, room: str, v: FlexVote):
    s = find(sid)["s"]
    check_code(sid, room, v.k)
    try:
        return s.vote(room, v.kind, device_hash(v.device), time.time())
    except BadRequest as e:
        raise HTTPException(400, str(e)) from None


@router.post("/api/flex/{sid}/consent/{room}")
async def consent(sid: str, room: str, v: FlexVote):
    """Separate from voting on purpose: saying how a room feels is not agreeing to join grid events."""
    x = find(sid)
    check_code(sid, room, v.k)
    said = x.setdefault("consent", set())
    h = device_hash(v.device)
    (said.add if v.kind == "yes" else said.discard)(h)
    x["s"].consents = len(said)
    x["s"].version += 1
    return dict(ok=True, count=len(said))


@router.post("/api/flex/{sid}/{action}")
async def act(sid: str, action: str, request: Request, x_flex_token: str = Header("")):
    s = owner(sid, x_flex_token)
    raw = await request.body()
    if len(raw) > 10_000:
        raise HTTPException(413, "Too much data")
    try:
        body = json.loads(raw) if raw else {}
        if not isinstance(body, dict):
            raise BadRequest("Send a JSON object")
        result = s.handle(action, body)
    except json.JSONDecodeError:
        raise HTTPException(400, "Not valid JSON") from None
    except BadRequest as e:
        raise HTTPException(400, str(e)) from None
    if action in ("preview", "history", "frame", "economics", "commands"):
        return result
    return dict(result=result, state=s.state())


@router.get("/api/flex/{sid}/day.csv")
async def day_csv(sid: str):
    h = find(sid)["s"].history()
    cols = list(h[0])
    return PlainTextResponse("\n".join([",".join(cols)] + [",".join("" if f[c] is None else str(f[c]) for c in cols) for f in h]) + "\n",
                             media_type="text/csv", headers={"Content-Disposition": "attachment; filename=comfortvote-flex-day.csv"})


GATEWAY_SCHEMA = gateway.SCHEMA
