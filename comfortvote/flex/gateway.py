"""Generic adapter: one small JSON envelope for sensors, equipment, meters, commands, acknowledgements and grid requests.

It is this project's own format. It is not a Schneider Electric, Zenatix, BACnet or OpenADR interface, and it has only
been tested against the simulators in this repository. See docs/INTEGRATION.md.

Envelope: {"schema": "comfortvote.flex/1", "type": ..., "site": ..., "room": ..., "ts": ..., "data": {...}}
"""
from . import comfort
from .plant import BY_ID, ROOMS

SCHEMA = "comfortvote.flex/1"
FIELDS = {
    "telemetry": dict(temp=(-10, 60), rh=(0, 100), co2=(300, 10000), lux=(0, 200000), occupied=bool),
    "equipment": dict(ac_on=bool, setpoint=(16, 30), fan_on=bool),
    "meter": dict(kw=(0, 100)),
    "ack": dict(command_id=str, ok=bool),
    "dr_request": dict(kw=(0.1, 50), minutes=(10, 60)),
}
HOLD_STEPS = 12                         # a reading stays valid for an hour of building time


def check(msg):
    """Validate an envelope. Returns its data or raises BadRequest."""
    from .session import BadRequest, number
    if not isinstance(msg, dict) or msg.get("schema") != SCHEMA:
        raise BadRequest(f"schema must be {SCHEMA}")
    kind, data = msg.get("type"), msg.get("data")
    if kind not in FIELDS:
        raise BadRequest(f"type must be one of {', '.join(FIELDS)}")
    if not isinstance(data, dict):
        raise BadRequest("data must be an object")
    if kind != "dr_request" and msg.get("room") not in BY_ID:
        raise BadRequest("Unknown room")
    out = {}
    for name, rule in FIELDS[kind].items():
        if name not in data:
            raise BadRequest(f"data.{name} is missing")
        v = data[name]
        if rule in (bool, str):
            if not isinstance(v, rule):
                raise BadRequest(f"data.{name} must be {'true or false' if rule is bool else 'text'}")
            out[name] = v[:64] if rule is str else v
        else:
            if isinstance(v, bool):
                raise BadRequest(f"data.{name} must be a number")
            out[name] = number(v, *rule, f"data.{name}")
    return out


def ingest(session, msg):
    data, kind, room = check(msg), msg["type"], msg.get("room")
    if kind == "telemetry":
        session.external[room] = (comfort.Reading(**data), session.b.k + HOLD_STEPS)
        session.note(f"{BY_ID[room].name}: reading received through the gateway")
        done = f"{BY_ID[room].name} now uses this reading instead of the simulated sensor, for one hour of building time"
    elif kind == "ack":
        session.acks = (session.acks + [data | {"room": room}])[-50:]
        done = "Acknowledgement stored"
    elif kind == "dr_request":
        e = session.request(data["kw"], data["minutes"])
        done = f"Evaluated. The building can offer {e['offer_kw']:.1f} kW. A person must still accept it"
    else:
        session.note(f"{BY_ID[room].name}: {kind} message received through the gateway")
        done = "Stored in the log. The simulated plant does not change"
    return dict(schema=SCHEMA, type="receipt", accepted=True, message=done)


def commands(session, actions):
    """Commands for the edge gateway, one per room whose state changed."""
    out = []
    old = {c["room"]: c["data"] for c in session.commands}
    for r in ROOMS:
        a = actions[r.id]
        data = dict(ac_on=a.ac, setpoint=a.setpoint, fan_on=a.fan, lights_on=a.lights)
        prev = old.get(r.id)
        same = prev and all(prev[k] == v for k, v in data.items())
        cid = prev["command_id"] if same else f"{session.b.k:03d}-{r.id}"
        out.append(dict(schema=SCHEMA, type="command", site="reference-clinic", room=r.id, ts=session.frames[-1]["t"] if session.frames else "09:00",
                        data=data | {"command_id": cid}))
    return out
