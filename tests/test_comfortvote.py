import pytest
from fastapi.testclient import TestClient

from comfortvote import app as appmod
from comfortvote import sim
from comfortvote.engine import (SAFETY_MAX, SAFETY_MIN, Reading, RoomConfig, RoomControl,
                                ac_health_alert, decide, imac_band)

ROOM = RoomConfig("r", "Room")
HOT_MONTH_MEAN = 33.0       # Delhi May running mean


def occupied(temp=25.0, rh=55, co2=600, lux=100):
    return Reading(temp, rh, co2, lux, True)


def test_imac_band_respects_safety_limits():
    for t in (10, 20, 30, 40):
        lo, hi = imac_band(t)
        assert SAFETY_MIN <= lo <= hi <= SAFETY_MAX


def test_hot_votes_turn_fan_on_before_cooling_more():
    c = RoomControl(setpoint=24.5, fan_on=False)
    d = decide(ROOM, c, occupied(), {"hot": 3, "ok": 1}, 25.0)
    assert d.fan_on and d.setpoint == 24.5
    d = decide(ROOM, c, occupied(), {"hot": 3, "ok": 1}, 25.0)
    assert d.fan_on and d.setpoint == 24.0
    for _ in range(20):                         # never below the IMAC/safety floor
        d = decide(ROOM, c, occupied(), {"hot": 5}, HOT_MONTH_MEAN)
    assert d.setpoint == imac_band(HOT_MONTH_MEAN)[0]


def test_setpoints_stay_on_half_degree_grid():
    c = RoomControl(setpoint=23.0)
    for votes in ({}, {"hot": 1}, {}, {"cold": 2}, {"ok": 3}, {}):
        assert decide(ROOM, c, occupied(rh=70), votes, HOT_MONTH_MEAN).setpoint * 2 % 1 == 0


def test_cold_votes_switch_fan_off_then_warm():
    c = RoomControl(setpoint=25.0, fan_on=True)
    d = decide(ROOM, c, occupied(), {"cold": 2}, 25.0)
    assert not d.fan_on and d.setpoint == 25.0
    d = decide(ROOM, c, occupied(), {"cold": 2}, 25.0)
    assert d.setpoint == 25.5 and not d.fan_on


def test_never_warmer_than_occupants_accepted():
    c = RoomControl(setpoint=25.0, fan_on=True)
    decide(ROOM, c, occupied(), {"hot": 2}, HOT_MONTH_MEAN)     # 25.0 rejected → ceiling 24.5 or band min
    for _ in range(10):
        d = decide(ROOM, c, occupied(), {}, HOT_MONTH_MEAN)        # silence must not push past the ceiling
        assert d.setpoint <= c.ceiling


def test_silence_creeps_up_but_stays_in_band():
    c = RoomControl(setpoint=23.0)
    for _ in range(30):
        d = decide(ROOM, c, occupied(), {}, HOT_MONTH_MEAN)
    assert d.setpoint == imac_band(HOT_MONTH_MEAN)[1]


def test_vacancy_switches_everything_off():
    c = RoomControl(setpoint=25.0, fan_on=True)
    empty = Reading(28, 50, 500, 100, False)
    decide(ROOM, c, empty, {}, HOT_MONTH_MEAN)
    d = decide(ROOM, c, empty, {}, HOT_MONTH_MEAN)
    assert not (d.ac_on or d.fan_on or d.lights_on)


def test_override_and_exempt_win():
    c = RoomControl(setpoint=25.0, override_setpoint=20.0, override_ticks=1)
    assert decide(ROOM, c, occupied(), {"hot": 5}, HOT_MONTH_MEAN).setpoint == 20.0
    pharmacy = RoomConfig("p", "Pharmacy", exempt=True, exempt_setpoint=22.0)
    d = decide(pharmacy, RoomControl(), Reading(30, 50, 500, 0, False), {}, HOT_MONTH_MEAN)
    assert d.ac_on and d.setpoint == 22.0


def test_co2_and_humidity_and_dr():
    c = RoomControl(setpoint=26.0)
    d = decide(ROOM, c, occupied(co2=1400, rh=70), {}, 28.0, grid="peak")
    assert any("CO2" in a for a in d.alerts) and any("RH" in a for a in d.alerts)
    assert d.setpoint <= imac_band(28.0)[1]


def test_ac_health_alert():
    assert ac_health_alert([1.0] * 6) is None
    assert "more energy" in ac_health_alert([1.0, 1.0, 1.0, 1.3, 1.3, 1.3])


def test_season_saves_energy_without_losing_comfort():
    r = sim.run_season(24)                      # conservative: baseline already at BEE's 24°C default
    assert r["saved_pct"] > 5
    assert r["comfortvote"]["comfort_pct"] >= r["baseline"]["comfort_pct"] - 5
    assert r["comfortvote"]["good_air_pct"] > r["baseline"]["good_air_pct"]
    assert r["ac_health_alerts"]                # the degrading AC gets flagged
    # baseline calibrated to the reference clinic (~16,640 kWh AC)
    assert 15000 < sim.run_season(22)["baseline"]["ac_kwh"] < 17500


def test_exactly_80_percent_ok_is_not_a_complaint():
    c = RoomControl(setpoint=24.0)
    assert decide(ROOM, c, occupied(), {"ok": 4, "hot": 1}, 25.0).setpoint >= 24.0 and not c.fan_on


def test_ignoring_votes_changes_the_outcome():
    voted, silent = (sim.Building("comfortvote", policy=p) for p in ("votes", "silent"))
    for b in (voted, silent):
        clock, occ = sim.Clock(month=2), sim.Occupants(7)
        for _ in range(sim.TICKS_PER_DAY * 5):
            if clock.tick == 0:
                b.start_day(clock)
            b.step(clock, occ.step())
            clock.advance()
    assert voted.summary() != silent.summary()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(appmod, "VOTE_LOG", tmp_path / "votes.csv")
    appmod.pin_failures.clear()
    appmod.site = appmod.LiveSite()
    with TestClient(appmod.app, headers={"X-Pin": appmod.PIN}) as c:
        appmod.site.running = False
        yield c


def test_vote_flow(client):
    room = next(r for r, rs in appmod.site.cv.rooms.items() if rs.reading.occupied)
    k = appmod.qr_token(room)
    body = {"kind": "cold", "device": "phone-12345678", "k": k}
    assert client.post(f"/api/vote/{room}", json=body).json()["accepted"]
    assert not client.post(f"/api/vote/{room}", json=body).json()["accepted"]       # 30-min cooldown
    assert client.post(f"/api/vote/{room}", json=body | {"k": "bad"}).status_code == 403
    assert client.post(f"/api/vote/{room}", json=body | {"kind": "x"}).status_code == 400
    assert appmod.site.pending[room]["cold"] == 1
    assert "phone-12345678" not in str(appmod.site.last_vote)                       # only hashes stored
    log = client.get("/api/votes.csv").text
    assert log.count("\n") == 3 and "phone-12345678" not in log                     # header + two attempts


def test_changing_the_building_needs_the_pin(client):
    bad = {"X-Pin": "nope"}
    assert client.post("/api/control", json={"step": True}, headers=bad).status_code == 401
    assert client.post("/api/override/consult1", json={"setpoint": 21}, headers=bad).status_code == 401
    assert client.delete("/api/override/consult1", headers=bad).status_code == 401
    assert client.post("/api/telemetry/meeting", json={}, headers=bad).status_code == 401
    assert client.get("/api/qr", headers=bad).status_code == 401
    assert client.get("/api/votes.csv", headers=bad).status_code == 401
    assert client.get("/api/state", headers=bad).status_code == 200                 # looking is public
    for _ in range(10):
        client.get("/api/auth", headers=bad)
    assert client.get("/api/auth").status_code == 429


def test_demo_room_story(client):
    d = client.post("/api/demo").json()
    api, room = f"/api/demo/{d['id']}", f"/api/vote/demo-{d['id']}"
    start = client.get(api).json()["room"]
    assert start["ac_on"] and start["setpoint"] == 23.5 and not start["fan_on"]
    vote = {"kind": "cold", "device": "phone-12345678", "k": d["vote_path"].split("k=")[1]}
    assert client.post(room, json=vote).json()["accepted"]
    s = client.get(api).json()
    assert s["room"]["setpoint"] == 24.0 and s["seq"] == 1 and "phone" in s["last"]["steps"][0]
    assert not client.post(room, json=vote).json()["accepted"]                       # same phone, too soon
    assert client.post(api + "/peak").json()["room"]["setpoint"] == 25.0
    assert client.post(api + "/normal").json()["room"]["setpoint"] == 24.0
    empty = client.post(api + "/empty").json()["room"]
    assert not (empty["ac_on"] or empty["fan_on"] or empty["lights_on"]) and empty["kw"] == 0
    assert not client.post(api + "/hot").json()["last"]["accepted"]                  # nobody there to vote
    back = client.post(api + "/return").json()["room"]
    assert back["ac_on"] and back["setpoint"] == 24.0
    assert client.post(api + "/hot").json()["room"]["fan_on"]                        # fan before colder air
    assert any("more energy" in a for a in client.post(api + "/filter").json()["room"]["alerts"])
    assert client.post(api + "/reset").json()["room"]["setpoint"] == 23.5
    assert client.post(room, json=vote).json()["accepted"]
    assert client.post(api + "/nope").status_code == 400
    assert client.get("/api/demo/none").status_code == 404


def test_demo_rooms_are_separate_and_capped(client, monkeypatch):
    monkeypatch.setattr(appmod, "MAX_DEMOS", 2)
    a, b = (client.post("/api/demo").json()["id"] for _ in range(2))
    client.post(f"/api/demo/{a}/cold")
    assert client.get(f"/api/demo/{b}").json()["seq"] == 0
    client.get(f"/api/demo/{a}")
    client.post("/api/demo")
    assert client.get(f"/api/demo/{a}").status_code == 200 and client.get(f"/api/demo/{b}").status_code == 404


def test_dashboard_api(client):
    s = client.get("/api/state").json()
    assert len(s["rooms"]) == 6 and s["clock"].startswith("May")
    assert client.post("/api/override/consult1", json={"setpoint": 21, "hours": 1}).json()["ok"]
    client.post("/api/control", json={"step": True})
    assert client.get("/api/commands/consult1").json()["setpoint"] == 21
    client.post("/api/telemetry/meeting", json={"temp": 31, "rh": 60, "co2": 1500, "lux": 50, "occupied": True})
    client.post("/api/control", json={"step": True})
    m = next(r for r in client.get("/api/state").json()["rooms"] if r["id"] == "meeting")
    assert m["live_sensor"] and any("CO2" in a for a in m["alerts"])
    assert client.get("/api/room/nope").status_code == 404
    for page in ("/", "/manager", "/qr", "/vote/reception", "/static/style.css", "/api/season"):
        assert client.get(page).status_code == 200
