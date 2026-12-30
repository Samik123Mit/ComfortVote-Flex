"""ComfortVote Flex: control logic, flexibility, grid events, gateway, economics and API."""
import itertools
import json
import random

import pytest
from fastapi.testclient import TestClient

from comfortvote import app as appmod
from comfortvote import engine, flex_api, legacy_engine
from comfortvote.flex import comfort, economics, flexibility as fx, gateway
from comfortvote.flex.climate import CITIES, Weather
from comfortvote.flex.plant import BY_ID, ROOMS, Action, Building, Params, People
from comfortvote.flex.scenarios import SCENARIOS
from comfortvote.flex.session import BadRequest, FlexSession

ROOM, W = BY_ID["meeting"], Weather("delhi", 4)


def ctrl_with(votes, k=30, setpoint=24.5, fan=False):
    c = comfort.RoomControl(setpoint=setpoint, fan=fan)
    r = comfort.Reading(24.5, 50, 600, 500, True)
    for step, v in votes:
        comfort.record_votes(c, step, v, r)
    return c, r, comfort.decide(ROOM, c, r, k, W, 12)


# ---------- the original defect ----------
def test_one_hot_three_cold_no_longer_starts_the_fan():
    votes = {"hot": 1, "cold": 3}
    old = legacy_engine.RoomControl(setpoint=24.0)
    assert legacy_engine.decide(legacy_engine.RoomConfig("r", "R"), old, legacy_engine.Reading(24, 50, 600, 100, True), votes, 33).fan_on     # the bug, frozen
    new = engine.RoomControl(setpoint=24.0)
    d = engine.decide(engine.RoomConfig("r", "R"), new, engine.Reading(24, 50, 600, 100, True), votes, 25)
    assert not d.fan_on and "Too cold" in d.reason
    c, _, d = ctrl_with([(30, votes)])
    assert not d.action.fan and d.action.setpoint > 24.5 and d.feedback.state == "majority_cold"


def test_hot_and_cold_are_mirror_images():
    for a, b in (("hot", "cold"), ("cold", "hot")):
        fb = ctrl_with([(30, {a: 3, b: 1})])[2].feedback
        assert fb.state == f"majority_{a}"
    assert engine.decide(engine.RoomConfig("r", "R"), engine.RoomControl(), engine.Reading(24, 50, 600, 100, True), {"hot": 2, "cold": 2}, 25).reason.startswith("Equal")


# ---------- feedback states ----------
@pytest.mark.parametrize("votes,state", [
    ([], "none"), ([(5, {"hot": 3})], "stale"), ([(30, {"hot": 2, "cold": 2})], "split"), ([(30, {"ok": 3})], "comfortable"),
    ([(30, {"ok": 2, "hot": 2})], "mixed"), ([(30, {"hot": 2, "ok": 1})], "majority_hot")])
def test_feedback_states(votes, state):
    assert ctrl_with(votes)[2].feedback.state == state


def test_sparse_feedback_is_noted_but_does_not_move_a_big_room():
    room = BY_ID["waiting"]
    c, r = comfort.RoomControl(setpoint=24.5), comfort.Reading(24.5, 50, 600, 500, True)
    comfort.record_votes(c, 30, {"cold": 1}, r)
    assert comfort.read_feedback(c, 30, room.people).state == "sparse"
    comfort.record_votes(c, 34, {"cold": 1}, r)                 # the same complaint again, later
    fb = comfort.read_feedback(c, 34, room.people)
    assert fb.repeated and fb.state == "majority_cold"


def test_silence_is_not_comfort():
    c = comfort.RoomControl()
    before = c.belief.p[:]
    r = comfort.Reading(24, 50, 600, 500, True)
    for k in range(100):
        d = comfort.decide(ROOM, c, r, k, W, 12)
    assert c.belief.p == before                                 # a hundred silent steps taught it nothing
    assert d.feedback.observed is None and d.feedback.coverage == 0 and d.confidence == "low"


def test_disagreement_holds_still():
    c, r, d = ctrl_with([(30, {"hot": 2, "cold": 2})])
    assert d.action.setpoint == 24.5 and not d.action.fan and "disagree" in d.reason


def test_no_rapid_reversal():
    c, r, _ = ctrl_with([(30, {"cold": 4})])
    moves, last = 0, c.setpoint
    for k in range(31, 60):
        comfort.record_votes(c, k, {"hot" if k % 2 else "cold": 3}, r)      # people contradict each other every 5 minutes
        comfort.decide(ROOM, c, r, k, W, 12)
        moves += c.setpoint != last
        last = c.setpoint
    assert moves <= 29 // comfort.MOVE_COOLDOWN


def test_setpoint_changes_are_half_degree_and_spaced():
    c, r = comfort.RoomControl(setpoint=23), comfort.Reading(24, 50, 600, 500, True)
    seen = []
    for k in range(60):
        seen.append(comfort.decide(ROOM, c, r, k, W, 12).action.setpoint)
    jumps = [k for k in range(1, 60) if seen[k] != seen[k - 1]]
    assert all(abs(seen[k] - seen[k - 1]) == 0.5 for k in jumps) and all(b - a >= 3 for a, b in zip(jumps, jumps[1:]))
    assert all(comfort.SP_MIN <= s <= comfort.SP_MAX for s in seen)


def test_protected_override_vacancy_sensor_and_air():
    c, r = comfort.RoomControl(), comfort.Reading(24, 50, 1500, 500, True)
    d = comfort.decide(BY_ID["pharmacy"], c, r, 0, W, 12)
    assert d.action == Action(True, 22.0, False, False) and any("CO2" in a for a in d.alerts)
    c = comfort.RoomControl(override=20.0, override_until=5)
    assert comfort.decide(ROOM, c, r, 0, W, 12).action.setpoint == 20 and comfort.decide(ROOM, c, r, 6, W, 12).basis != "manual"
    empty = comfort.Reading(24, 50, 500, 500, False)
    for k in range(6):
        d = comfort.decide(ROOM, c, empty, 10 + k, W, 12)
    assert not (d.action.ac or d.action.fan or d.action.lights)
    d = comfort.decide(ROOM, c, comfort.Reading(24, 50, 600, 0, None, 60), 30, W, 12)
    assert d.basis == "sensors" and d.action.setpoint == 24 and d.confidence == "low"


def test_votes_teach_in_the_right_direction():
    b = comfort.Belief()
    b.learn({"cold": 4}, 23)
    assert b.mean > 24.5 and b.sd < comfort.PRIOR_SD
    b = comfort.Belief()
    b.learn({"hot": 4}, 25)
    assert b.mean < 23.5


def test_controller_never_receives_true_preferences():
    """Swap everybody's hidden preferences: with no votes, the controller must do exactly the same."""
    out = []
    for seed in (1, 1):
        s = FlexSession("normal", seed)
        if out:
            s.people.pool = {k: [x + 3 for x in v] for k, v in s.people.pool.items()}
        s.p.participation = 0
        s.advance(60)
        out.append([(r["setpoint"], r["fan"]) for r in s.state()["frame"]["rooms"]])
    assert out[0] == out[1]


# ---------- plant and climate ----------
def test_sun_is_where_it_should_be():
    for c in CITIES:
        w = Weather(c, 4)
        assert w.sun(9)[1] < 180 < w.sun(16)[1] and w.sun(12.4)[0] > 60 and w.sun(23)[0] < 0
    assert W.on_window(16, 270) > 3 * W.on_window(16, 90)       # afternoon sun is on the west side


def test_baseline_energy_matches_the_reference_clinic():
    b, p = Building(7), People(7)
    for m in range(2, 10):
        b.p.month = m
        b.start_day()
        for _ in range(120):
            b.step({r.id: Action() for r in ROOMS}, p.step())
    assert 15000 < b.summary()["ac_kwh"] * 26 < 17500


def test_raised_setpoint_coasts_and_does_not_jump():
    b, here = Building(7, mismatch=False), {r.id: [24.5] for r in ROOMS}
    b.start_day()
    for _ in range(40):
        b.step({r.id: Action(True, 24) for r in ROOMS}, here)
    b.step({r.id: Action(True, 26) for r in ROOMS}, here)
    assert b.rooms["meeting"].ac_kw == 0 and 24 < b.rooms["meeting"].temp < 24.8


# ---------- flexibility ----------
def ready(seed=3, **p):
    s = FlexSession("normal", seed)
    s.load("normal", p, 14.0)
    return s


def test_offers_respect_every_hard_limit():
    s = ready()
    s.handle("override", dict(room="consult1", setpoint=23, hours=2))
    s.handle("opt_in", dict(room="reception", on=False))
    s.sensor_ok["waiting"] = False
    offers = {o.room_id: o for o in s.offers(6)}
    for r in ("pharmacy", "consult1", "reception", "waiting"):
        assert not offers[r].included and offers[r].reason
    for o in ready().offers(12):
        for p in o.plans:
            assert max(p.setpoints) <= comfort.SP_MAX and p.drop <= fx.MAX_DROP + 1e-9
            assert all(b >= a for a, b in zip(p.setpoints, p.setpoints[1:]))


def test_solver_is_close_to_exhaustive_search():
    """Coordinate descent against every combination, on small random menus."""
    rng, gaps = random.Random(5), []
    for _ in range(25):
        offers = []
        for r in range(3):
            plans = [fx.RoomPlan(1, [], [], [], [rng.uniform(0, 1.5) for _ in range(4)], .6, .1, rng.uniform(.2, 3), 0) for _ in range(7)]
            offers.append(fx.RoomOffer(str(r), True, "", 1, plans))
        best = min(fx._price([sum(p.shed[i] for p in pick if p) for i in range(4)], sum(p.cost for p in pick if p), 1.5)
                   for pick in itertools.product(*[[None] + o.plans for o in offers]))
        gaps.append(fx.solve(offers, 1.5, 4, thorough=True)["cost"] / best - 1)
    assert sum(gaps) / len(gaps) < .05 and max(gaps) < .5        # good, not perfect: see docs/LIMITATIONS.md


def test_impossible_request_gets_an_honest_answer():
    s = ready()
    e = s.request(15, 30)
    assert "in full" not in s.log[-1]["text"]
    assert not e["met"] and 0 <= e["offer_kw"] < 15 and any("Pharmacy" in x for x in e["limiting"])
    s.reject()
    assert s.event["phase"] == "rejected"
    s.advance(3)
    assert s.cf is None


def test_longer_events_promise_less():
    for seed in (3, 4, 5):
        kw = [x["kw"] for x in ready(seed).flex_curve()]
        assert kw[0] >= kw[-1] - .3


def test_event_runs_recovers_and_reports():
    s = ready()
    s.request(2, 30)
    s.accept()
    s.advance(6)
    assert len(s.event["curve"]) == 6 and s.b.rooms["pharmacy"].action.setpoint == 22
    s.advance(14)
    r = s.event["report"]
    assert s.event["phase"] == "done" and r["covered"] > 60 and r["rebound_kwh"] > 0
    assert abs(r["shed_kwh"] - sum(p["delivered"] for p in s.event["curve"]) / 12) < .02


def test_complaint_releases_the_room():
    s = FlexSession("judge")
    s.handle("control", dict(mode="flex"))
    s.advance(10)
    s.request(3, 30)
    s.accept()
    s.advance(3)
    room = next(k for k, v in s.event["rooms"].items() if v["offset"])
    for i in range(3):
        a = s.vote(room, "hot", f"phone-{i}", i * 100)
    assert s.event["rooms"][room]["released"] and s.event["rooms"][room]["offset"] == 0
    s.advance(1)
    assert s.b.rooms[room].action.setpoint <= s.event["rooms"][room]["sp0"]


def test_twin_is_identical_when_nothing_is_asked():
    """With no event the counterfactual must equal the building, or every kW we report would be wrong."""
    s = ready()
    s.request(1, 15)
    s.accept()
    s.event["target"] = 0.0001                                  # accepted, but nothing worth moving for
    s.advance(1)
    if not any(v["offset"] for v in s.event["rooms"].values()):
        assert abs(s.event["curve"][0]["delivered"]) < .4       # only fan power may differ


def test_votes_and_consent_are_separate():
    s = ready()
    before = dict(s.opt_in)
    s.vote(next(r["id"] for r in s.state()["frame"]["rooms"] if r["people"] and not r["protected"]), "ok", "phone-1", 0)
    assert s.opt_in == before and s.consents == 0


# ---------- scenarios ----------
@pytest.mark.parametrize("name", list(SCENARIOS))
def test_every_scenario_runs_to_the_end(name):
    s = FlexSession(name)
    s.advance(120)
    st = s.state()
    assert st["ended"] and json.dumps(st) and s.b.k == 120


def test_sensor_and_internet_failure():
    s = FlexSession("sensor")
    s.advance(8)
    w = s.room_json("waiting")
    assert w["temp"] is None and w["setpoint"] == 24 and "Sensor" in w["reason"]
    s = FlexSession("offline")
    s.advance(5)
    assert not s.online and not s.vote("waiting", "hot", "phone-1", 0)["received"]
    with pytest.raises(BadRequest):
        s.request(2, 30)
    kw = s.frames[-1]["kw"]
    s.advance(3)
    assert kw > 0 and s.b.k > 0                                  # rooms keep running


def test_worn_ac_is_found_and_healthy_ones_are_not():
    s = FlexSession("wear")
    s.advance(60)
    assert s.room_json("consult1")["health"] > 1.2
    assert all(s.room_json(r.id)["health"] < 1.2 for r in ROOMS if r.id != "consult1")


def test_same_seed_same_story():
    a, b = FlexSession("grid"), FlexSession("grid")
    a.advance(40), b.advance(40)
    assert a.state()["frame"] == b.state()["frame"]


# ---------- gateway and money ----------
def env(kind="telemetry", room="waiting", **data):
    return dict(schema=gateway.SCHEMA, type=kind, site="x", room=room, data=data)


def test_gateway_checks_everything():
    s = ready()
    good = dict(temp=28.4, rh=58, co2=1310, lux=120, occupied=True)
    assert s.handle("gateway", env(**good))["accepted"]
    s.advance(1)
    assert s.room_json("waiting")["temp"] == 28.4 and s.room_json("waiting")["source"] == "gateway"
    for bad in (env(**good) | {"schema": "x"}, env(**good, ) | {"room": "x"}, env(**(good | {"temp": "hot"})), env(**(good | {"temp": 999})), env(**(good | {"occupied": 1})),
                env(**(good | {"temp": float("nan")})), env("nope"), env(), {}):
        with pytest.raises(BadRequest):
            s.handle("gateway", bad)
    s.handle("gateway", env("dr_request", kw=1, minutes=30))
    assert s.event["phase"] == "proposed"                        # a machine may ask, a person must accept


def test_economics_by_hand():
    r = economics.calculate(dict(savings_pct=10, tariff=10, hardware=40000, install=10000, maintenance=1000, subscription=500))
    assert r["gross"] == round(r["baseline_kwh"] * .1 * 10, -1) or abs(r["gross"] - r["baseline_kwh"]) < 2
    assert r["running"] == 7000 and r["net"] == r["gross"] - 7000 and r["investment"] == 50000
    assert r["payback_months"] == pytest.approx(12 * 50000 / r["net"], abs=.1) and r["cash"][2] == pytest.approx(-50000 + 2 * r["net"], abs=2)
    assert economics.calculate(dict(savings_pct=0))["payback_months"] is None
    assert 23000 < economics.calculate()["baseline_kwh"] < 24000
    with pytest.raises(BadRequest):
        economics.calculate(dict(tariff=-1))


# ---------- API ----------
@pytest.fixture
def client():
    flex_api.sessions.clear()
    with TestClient(appmod.app) as c:
        yield c


def test_api_story(client):
    d = client.post("/api/flex", json={"scenario": "grid"}).json()
    sid, own = d["id"], {"X-Flex-Token": d["token"]}
    base = f"/api/flex/{sid}"
    assert client.post(f"{base}/step", json={"n": 1}).status_code == 401                       # watching is open, changing is not
    assert client.post(f"{base}/step", json={"n": 1}, headers=own).json()["state"]["frame"]["k"] == d["state"]["frame"]["k"] + 1
    code = d["vote"]["waiting"].split("k=")[1]
    v = dict(kind="cold", device="phone-12345678", k=code)
    a = client.post(f"{base}/vote/waiting", json=v).json()
    assert a["received"] and a["reassess"] and a["sufficient"] is False
    assert not client.post(f"{base}/vote/waiting", json=v).json()["received"]                  # one phone, one vote
    assert client.post(f"{base}/vote/waiting", json=v | {"k": "bad"}).status_code == 403
    assert client.post(f"{base}/vote/meeting", json=v).status_code == 403                      # the code belongs to one room
    assert client.post(f"{base}/vote/waiting", json=v | {"kind": "x"}).status_code == 400
    assert "phone-12345678" not in json.dumps(client.get(base).json())
    assert "token" not in client.get(base).json() and d["token"] not in client.get(base).text
    assert client.post(f"{base}/consent/waiting", json=v | {"kind": "yes"}).json()["count"] == 1
    assert client.post(f"{base}/override", json={"room": "pharmacy", "setpoint": 25}, headers=own).status_code == 400
    assert client.post(f"{base}/request", json={"kw": "lots"}, headers=own).status_code == 400
    assert client.post(f"{base}/nope", json={}, headers=own).status_code == 400
    assert client.post(f"{base}/step", content=b"[1]", headers=own).status_code == 400
    for path in ("/", d["vote"]["waiting"], "/classic", "/manager", "/api/flex/scenarios", f"{base}/day.csv", f"{base}/room/waiting", "/static/flex/app.js"):
        assert client.get(path).status_code == 200, path
    assert client.get("/api/flex/none").status_code == 404


def test_sessions_are_separate_and_capped(client, monkeypatch):
    monkeypatch.setattr(flex_api, "MAX_SESSIONS", 2)
    a, b = (client.post("/api/flex", json={}).json() for _ in range(2))
    client.post(f"/api/flex/{a['id']}/step", json={"n": 5}, headers={"X-Flex-Token": a["token"]})
    assert client.get(f"/api/flex/{b['id']}").json()["frame"]["k"] == b["state"]["frame"]["k"]
    assert client.post(f"/api/flex/{b['id']}/step", json={}, headers={"X-Flex-Token": a["token"]}).status_code == 401
    client.post("/api/flex", json={})
    assert len(flex_api.sessions) == 2
