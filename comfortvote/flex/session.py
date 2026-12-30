"""One live demonstration: a simulated clinic, its controller, a baseline twin, votes and grid events.

The same class runs behind FastAPI and inside the browser preview, so both show the same numbers.
Everything it reports is simulated unless a reading arrived through the gateway (then the room says so).
"""
import copy
import hashlib

from . import comfort, economics, flexibility as fx, gateway
from .climate import CITIES, MONTHS
from .plant import BY_ID, CLOSE_H, DT, GRID_KG_PER_KWH, OPEN_H, ROOMS, STEPS, Action, Building, Params, People
from .scenarios import SCENARIOS

SPEEDS = {"slow": 2.0, "normal": 1.0, "fast": 0.5}      # seconds per 5-minute step; "fast" plays a day in 60 s
VOTES = ("hot", "ok", "cold", "dark", "glare")
VOTE_GAP_STEPS, VOTE_GAP_SECONDS = 6, 20
RECOVERY_STEPS = 12
WEAR_ALERT = 1.2
LIMITS = dict(d_temp=(-10, 10), d_rh=(-30, 30), solar=(0, 1.5), occupancy=(0.2, 2.5), participation=(0, 5),
              rotate=(-180, 180), ac_efficiency=(0.6, 1.6), tariff=(3, 20), month=(0, 11))


class BadRequest(ValueError):
    pass


def number(v, lo, hi, name):
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise BadRequest(f"{name} must be a number") from None
    if not lo <= v <= hi:                       # also rejects NaN
        raise BadRequest(f"{name} must be between {lo:g} and {hi:g}")
    return v


def clock(hour):
    m = round(hour * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


class FlexSession:
    def __init__(self, scenario="normal", seed=11):
        self.version = 0
        self.seed = seed
        self.speed = "normal"
        self.load(scenario)

    # ---------- set-up ----------
    def load(self, scenario, params=None, start=None):
        if scenario not in SCENARIOS:
            raise BadRequest("Unknown scenario")
        s = SCENARIOS[scenario]
        self.scenario, self.playing = scenario, False
        self.p = Params(**(s["params"] | (params or {})))
        seed = s.get("seed", self.seed)
        self.b, self.base = Building(seed, self.p), Building(seed, self.p)
        self.people = People(seed, self.p.occupancy)
        self.ctrl = {r.id: comfort.RoomControl() for r in ROOMS}
        self.control, self.base_sp = "flex", 22.0
        self.opt_in = {r.id: not r.protected for r in ROOMS}
        self.consents = 0
        self.sensor_ok = {r.id: True for r in ROOMS}
        self.online = True
        self.external = {}                      # room -> (Reading, until step) from the gateway
        self.health = {r.id: dict(ratio=1.0, ref=[], index=1.0, over=0) for r in ROOMS}
        self.voted, self.phone_votes, self.vote_log = {}, 0, []
        self.event, self.cf, self.reports, self.log = None, None, [], []
        self.frames, self.now, self.decisions, self._flex = [], None, {}, None
        self.commands, self.acks = [], []
        self.b.start_day()
        self.base.start_day()
        self.script = []
        begin = start if start is not None else s["start"]
        while OPEN_H + self.b.k * DT < begin - 1e-6:
            self.step()
        self.script = [(self.b.k + round(m / 5), op, args) for m, op, *args in s["script"]]
        self.control = s.get("control", "flex")
        if self.control == "conventional":          # the story starts before ComfortVote is switched on
            for r in ROOMS:
                self.ctrl[r.id] = comfort.RoomControl(setpoint=22.0)
            self.b = copy.deepcopy(self.base)
            for f in self.frames:
                f["kw"], f["kwh"], f["truth"] = f["base_kw"], f["base_kwh"], f["base_truth"]
        self._run_script()
        self.kwh0 = (sum(self.b.kwh.values()), sum(self.base.kwh.values()))
        self.note("Scenario started: " + s["title"])
        self._snapshot()

    def note(self, text, kind="info"):
        self.log.append(dict(t=clock(self.hour), kind=kind, text=text))
        self.log = self.log[-60:]

    @property
    def hour(self):
        return OPEN_H + self.b.k * DT

    def _run_script(self):
        for k, op, args in [x for x in self.script if x[0] == self.b.k]:
            if op == "people":
                self.people.forced[args[0]] = args[1]
            elif op == "votes":
                self.add_votes(args[0], {args[1]: args[2]}, scripted=True)
            elif op == "wear":
                self.b.rooms[args[0]].wear = self.base.rooms[args[0]].wear = args[1]
            elif op == "sensor":
                self.sensor_ok[args[0]] = args[1]
                self.note(f"{BY_ID[args[0]].name} sensor {'is back' if args[1] else 'stopped reporting'}", "info" if args[1] else "warn")
            elif op == "online":
                self.online = args[0]
                self.note("Internet is back" if args[0] else "Internet lost: rooms run from the local gateway", "info" if args[0] else "warn")
            elif op == "grid":
                self.request(args[0], args[1])
                if self.event and self.event["phase"] == "proposed" and self.event["offer_kw"] > 0:
                    self.accept()

    # ---------- what the controller can see ----------
    def reading(self, rid, here):
        ext = self.external.get(rid)
        if ext and ext[1] >= self.b.k:
            return ext[0]
        rs = self.b.rooms[rid]
        if not self.sensor_ok[rid]:
            return comfort.Reading(rs.temp, rs.rh, 600, 0, None, 60)
        return comfort.Reading(rs.temp, rs.rh, rs.co2, rs.lux, bool(here))

    def view(self, rid):
        rs, c = self.b.rooms[rid], self.ctrl[rid]
        r = self.reading(rid, self.now[rid] if self.now else [])
        e = self.event if self.event and self.event["phase"] == "active" else None
        slot = e["rooms"].get(rid) if e else None
        return dict(temp=r.temp, rh=r.rh, setpoint=rs.action.setpoint, ac=rs.action.ac, base_fan=slot["fan0"] if slot else c.fan,
                    lights=rs.action.lights, people=BY_ID[rid].people if r.occupied else 0, occupied=r.occupied, vent=rs.vent > 0,
                    wear=self.health[rid]["ratio"], belief=c.belief, opt_in=self.opt_in[rid],
                    override=c.override is not None and self.b.k < c.override_until, released=bool(slot and slot["released"]),
                    event_temp=slot["temp0"] if slot else None, event_steps=self.b.k - e["start"] if e else 0)

    def offers(self, steps):
        return [fx.room_offer(r, self.view(r.id), steps, self.b.weather, self.hour, self.p.rotate, self.p.ac_efficiency) for r in ROOMS]

    # ---------- time ----------
    def step(self):
        if self.b.k >= STEPS:
            self.playing = False
            return
        k = self.b.k
        here = self.now = self.people.step()
        if k % 3 == 0 and k and self.online:
            for rid, v in self.b.votes(here).items():
                if v and self.control == "flex" and not BY_ID[rid].protected:
                    self.add_votes(rid, v)
        actions, prompts = {}, set()
        for r in ROOMS:
            reading = self.reading(r.id, here[r.id])
            if self.control == "conventional":
                actions[r.id] = Action(True, 22.0, False, True)
                continue
            d = self.decisions[r.id] = comfort.decide(r, self.ctrl[r.id], reading, k, self.b.weather, self.hour, self.p.tariff,
                                                       hold=bool(self.event and self.event["phase"] in ("active", "recovery")))
            actions[r.id] = copy.copy(d.action)
            if reading.co2 > comfort.CO2_LIMIT and reading.occupied:
                prompts.add(r.id)
        normal = {rid: copy.copy(a) for rid, a in actions.items()}     # what would have happened without a grid event
        self._event_actions(actions)
        expected = {r.id: self._expected_kw(r, actions[r.id]) for r in ROOMS}
        kw = self.b.step(actions, here, prompts)
        self.base.step({r.id: Action(True, 22.0 if r.protected else self.base_sp, False, True) for r in ROOMS}, here)
        for r in ROOMS:
            self._health(r.id, expected[r.id])
        self._event_measure(kw, here, normal, prompts)
        self.commands = gateway.commands(self, actions)
        self._run_script()
        self._snapshot(here)
        if self.b.k >= STEPS:
            self.playing = False
            self.note("End of the working day")

    def advance(self, n):
        for _ in range(int(number(n, 1, STEPS, "Steps"))):
            self.step()

    def _expected_kw(self, room, a):
        rs = self.b.rooms[room.id]
        kw, _ = fx.forecast(room, rs.temp, rs.rh, [a.setpoint if a.ac else None], self.hour, self.b.weather,
                            room.people if self.now[room.id] else 0, a.lights, False, self.p.rotate, 1.0, self.p.ac_efficiency, rs.vent > 0)
        return kw[0]

    def _health(self, rid, expected):
        """Metered kW against the datasheet model. The first hour is this AC's own reference, as at commissioning."""
        h, got = self.health[rid], self.b.rooms[rid].ac_kw
        if expected < 0.25 or got <= 0.02:
            return
        r = min(3.0, got / expected)
        h["ratio"] += 0.2 * (r - h["ratio"])
        if len(h["ref"]) < 12:
            h["ref"].append(r)
            return
        h["index"] += 0.15 * (r / (sum(h["ref"]) / len(h["ref"])) - h["index"])
        h["over"] = h["over"] + 1 if h["index"] > WEAR_ALERT else 0
        if h["over"] == 3:
            self.note(f"{BY_ID[rid].name}: AC using {100 * (h['index'] - 1):.0f}% more power than its own reference. Clean filter or service", "warn")

    # ---------- votes ----------
    def add_votes(self, rid, votes, phone=False, scripted=False):
        here = self.now[rid] if self.now else []
        comfort.record_votes(self.ctrl[rid], self.b.k, votes, self.reading(rid, here), phone)
        for kind, n in votes.items():
            self.vote_log.append(dict(t=clock(self.hour), k=self.b.k, room=BY_ID[rid].name, id=rid, kind=kind, n=n,
                                      source="phone" if phone else "scripted" if scripted else "simulated"))
        self.vote_log = self.vote_log[-200:]

    def vote(self, rid, kind, device, now_s, scripted=False):
        """A person's vote. Answers honestly, including when nothing changes."""
        if rid not in BY_ID or kind not in VOTES:
            raise BadRequest("Unknown room or vote")
        room, c, k = BY_ID[rid], self.ctrl[rid], self.b.k

        def answer(received, code, text, sufficient=None, **more):
            return dict(received=received, code=code, text=text, sufficient=sufficient, reassess=clock(self.hour + comfort.MOVE_COOLDOWN * DT), **more)
        if not self.online:
            return answer(False, "offline", "The internet link is down in this scenario, so your vote could not reach the building.")
        if not (self.reading(rid, self.now[rid]).occupied is None or self.now[rid]):
            return answer(False, "empty", "The sensor shows this room as empty, so the vote was not counted.")
        key = hashlib.sha256(f"{device}|{rid}".encode()).hexdigest()[:16]
        last = self.voted.get(key)
        if last and (k - last[0] < VOTE_GAP_STEPS or now_s - last[1] < VOTE_GAP_SECONDS):
            again = clock(OPEN_H + (last[0] + VOTE_GAP_STEPS) * DT)
            return answer(False, "again", f"You already voted here. You can vote again after {again} building time.", again=again)
        self.voted[key] = (k, now_s)
        self.phone_votes += not scripted
        self.add_votes(rid, {kind: 1}, phone=not scripted, scripted=scripted)
        try:
            if kind == "dark":
                return answer(True, "lights", "Lights will stay on here for the next hour.", True)
            if kind == "glare":
                return answer(True, "glare", "The manager has been asked to adjust the blinds. The AC does not change.", True)
            if room.protected:
                return answer(True, "protected", "Saved. This room stays at 22°C to protect medicines, so votes cannot change it.", False)
            if self.control == "conventional":
                fb = comfort.read_feedback(c, k, room.people)
                return answer(True, "waiting", "Saved. ComfortVote is not controlling this building yet, so nothing changes.", fb.state != "sparse")
            before = (c.setpoint, c.fan)
            d = comfort.decide(room, c, self.reading(rid, self.now[rid]), k, self.b.weather, self.hour, self.p.tariff,
                               hold=bool(self._slot(rid)))
            self.decisions[rid] = d
            fb, enough = d.feedback, d.feedback.state not in ("sparse", "none", "stale")
            slot = self._slot(rid)
            if slot and kind == "hot" and enough and fb.state == "majority_hot":
                self._release(rid)
                return answer(True, "released", "This room is leaving the grid event and cooling back down. Other rooms will cover for it.", True)
            code = ("manual" if d.basis == "manual" else "sparse" if fb.state == "sparse" else "split" if fb.state == "split"
                    else "fan_on" if c.fan and not before[1] else "fan_off" if before[1] and not c.fan
                    else "cooler" if c.setpoint < before[0] else "warmer" if c.setpoint > before[0]
                    else "settling" if d.basis == "votes" else "holding")
            return answer(True, code, d.reason + ".", enough, setpoint=c.setpoint, needed=fb.needed, voters=sum(fb.counts.values()))
        finally:
            self._snapshot()

    # ---------- grid events ----------
    def _slot(self, rid):
        e = self.event
        return e["rooms"].get(rid) if e and e["phase"] == "active" and not e["rooms"].get(rid, {}).get("released") else None

    def request(self, kw, minutes):
        kw, minutes = number(kw, 0.1, 50, "Reduction"), int(number(minutes, 10, 60, "Duration"))
        if self.control != "flex":
            raise BadRequest("Switch the building to ComfortVote Flex first")
        if not self.online:
            raise BadRequest("The internet link is down, so a grid request cannot arrive")
        if self.event and self.event["phase"] in ("active", "recovery"):
            raise BadRequest("An event is already running")
        steps = minutes // 5
        if self.b.k + steps > STEPS:
            raise BadRequest("Not enough of the working day is left for that")
        offers = self.offers(steps)
        best = fx.most(offers, steps)
        plan = fx.solve(offers, kw, steps, thorough=True)
        met = plan["met"] and kw <= best["kw"] + 0.05      # a promise needs the safety margin too
        offer = kw if met else round(best["kw"] - 0.005, 2)
        if not met and offer > 0:
            plan = fx.solve(offers, offer, steps, thorough=True)
        rooms = []
        for o in offers:
            p = plan["plans"].get(o.room_id)
            v = self.view(o.room_id)
            rooms.append(dict(id=o.room_id, name=BY_ID[o.room_id].name, included=bool(p),
                              reason=o.reason if not p or not o.included else "",
                              kw=round(sum(p.shed) / steps, 2) if p else 0, offset=p.offset if p else 0,
                              temp_now=round(v["temp"], 1), temp_end=round(p.temps[-1], 1) if p else None,
                              comfort=round(100 * p.comfort) if p else None, drop=round(100 * p.drop) if p else None,
                              rebound=round(p.rebound_kwh, 2) if p else 0))
            if o.included and not p:
                rooms[-1]["reason"] = "Available, not needed for this request"
        self.event = dict(phase="proposed", asked=kw, minutes=minutes, steps=steps, offer_kw=max(0.0, offer), met=met,
                          forecast=[round(s, 2) for s in plan["shed"]], plan_rooms=rooms, tried=plan["tried"], rooms={}, start=None,
                          at=clock(self.hour), curve=[], recovery=[], released=[], moves=0,
                          limiting=[f"{BY_ID[o.room_id].name}: {o.reason}" for o in offers if not o.included])
        self.note(f"Simulated DISCOM request: reduce {kw:g} kW for {minutes} minutes", "grid")
        self.note("Request can be met in full" if met else f"Cannot meet it. Most this building can promise is {self.event['offer_kw']:.1f} kW", "grid")
        return self.event

    def accept(self):
        e = self.event
        if not e or e["phase"] != "proposed":
            raise BadRequest("There is no request to accept")
        if e["offer_kw"] <= 0:
            raise BadRequest("Nothing can be offered within the limits")
        e.update(phase="active", start=self.b.k, target=e["offer_kw"], low=1.0, truth=[], truth_cf=[])
        for r in ROOMS:
            rs = self.b.rooms[r.id]
            e["rooms"][r.id] = dict(temp0=rs.temp, sp0=rs.action.setpoint, fan0=rs.action.fan, ac0=rs.action.ac, offset=0.0,
                                    released=False, used=False, base_temp=rs.temp, kw=0.0)
        self.cf = copy.deepcopy(self.b)             # the same building, same people, had nobody asked
        self.note(f"Accepted {'in full' if e['met'] else 'in part'}: {e['target']:.1f} kW", "grid")

    def reject(self):
        if not self.event or self.event["phase"] != "proposed":
            raise BadRequest("There is no request to reject")
        self.event["phase"] = "rejected"
        self.note("Request declined. Nothing changes", "grid")

    def cancel(self):
        if not self.event or self.event["phase"] != "active":
            raise BadRequest("No event is running")
        self.event["cancelled"] = True
        self._end_event()
        self.note("Event stopped by the manager. Rooms are recovering", "grid")

    def _release(self, rid):
        slot = self.event["rooms"][rid]
        slot.update(released=True, offset=0.0)
        self.event["released"].append(BY_ID[rid].name)
        self.note(f"{BY_ID[rid].name} said too hot. Released from the event, others take over its share", "grid")

    def _event_actions(self, actions):
        e = self.event
        if not e or e["phase"] not in ("active", "recovery") or self.control != "flex":
            return
        k = self.b.k
        if e["phase"] == "recovery":
            for i, r in enumerate(ROOMS):
                held = e["end_offsets"].get(r.id, 0)
                left = max(0.0, held - 0.5 * max(0, (k - e["ended"] - i % 3) // 2 + (k - e["ended"] >= i % 3)))
                a = actions[r.id]
                if left and a.ac and not self.ctrl[r.id].override:
                    a.setpoint, a.fan = min(comfort.SP_MAX, a.setpoint + left), True
                    self.decisions[r.id].reason = "Grid event over: returning step by step so demand does not spike"
            return
        if k - e["start"] >= e["steps"]:
            self._end_event()
            return self._event_actions(actions)
        left = e["steps"] - (k - e["start"])
        for rid, slot in e["rooms"].items():        # enough "too hot" votes take a room out
            d = self.decisions.get(rid)
            if d and slot["offset"] and not slot["released"] and d.feedback.state == "majority_hot":
                self._release(rid)
        offers = []
        for r in ROOMS:
            v, slot = self.view(r.id), e["rooms"][r.id]
            v["setpoint"] = slot["sp0"] + slot["offset"]
            v["ac"] = v["ac"] and actions[r.id].ac
            offers.append(fx.room_offer(r, v, left, self.b.weather, self.hour, self.p.rotate, self.p.ac_efficiency,
                                        slot["sp0"], slot["base_temp"]))
        plan = fx.solve(offers, e["target"], left, thorough=True)
        for r in ROOMS:
            slot, p = e["rooms"][r.id], plan["plans"].get(r.id)
            off = p.setpoints[0] - slot["sp0"] if p else 0.0
            e["moves"] += abs(off - slot["offset"]) > 0.01
            slot["offset"] = off
            slot["used"] = slot["used"] or bool(off)
            slot["low"] = p.comfort if p else None
            if p:
                a = actions[r.id]
                a.setpoint, a.fan = min(comfort.SP_MAX, slot["sp0"] + off), True
                e["low"] = min(e["low"], p.comfort)
                d = self.decisions[r.id]
                d.reason = f"Grid event: {off:g}°C warmer with the fan on" if off else "Grid event: fan on, ready to ease off"
                d.predicted = p.comfort

    def _event_measure(self, kw, here, normal, prompts):
        e = self.event
        if not self.cf or not e or e["phase"] not in ("active", "recovery"):
            return
        cf_actions = {}
        for r in ROOMS:                             # cooler moves made during the event are its own doing, so they are not
            slot, a = e["rooms"][r.id], normal[r.id]        # credited to the twin
            touched = slot["released"] or slot["used"]
            cf_actions[r.id] = Action(a.ac, max(a.setpoint, slot["sp0"]) if touched else a.setpoint, a.fan if not touched else a.fan and slot["fan0"], a.lights)
        cf_kw = self.cf.step(cf_actions, here, prompts)
        for r in ROOMS:
            e["rooms"][r.id]["kw"] = round(self.cf.rooms[r.id].kw - self.b.rooms[r.id].kw, 2)
        e["cf_kw"] = cf_kw
        point = dict(t=clock(self.hour), asked=e["asked"] if e["phase"] == "active" else 0,
                     target=e["target"] if e["phase"] == "active" else 0, delivered=round(cf_kw - kw, 2), kw=round(kw, 2), cf=round(cf_kw, 2))
        e["curve" if e["phase"] == "active" else "recovery"].append(point)
        if e["phase"] == "active":
            e["truth"].append(self.b.comfort_now(here) or 0)
            e["truth_cf"].append(self.cf.comfort_now(here) or 0)
        elif self.b.k - e["ended"] >= RECOVERY_STEPS or self.b.k >= STEPS:
            self._finish()
        if e["phase"] == "active" and self.b.k >= STEPS:
            self._end_event()
            self._finish()

    def _end_event(self):
        e = self.event
        e["end_offsets"] = {rid: s["offset"] for rid, s in e["rooms"].items() if s["offset"]}
        e.update(phase="recovery", ended=self.b.k)
        self.note("Event over. Rooms return one after another", "grid")

    def _finish(self):
        e = self.event
        d = [p["delivered"] for p in e["curve"]]
        n = max(1, len(d))
        credit = sum(min(e["target"], max(0, x)) for x in d) / n
        back = [-p["delivered"] for p in e["recovery"]]
        rep = dict(at=e["at"], asked=e["asked"], promised=round(e["target"], 2), minutes=5 * len(d),
                   delivered=round(sum(d) / n, 2), lowest=round(min(d, default=0), 2), covered=round(100 * credit / e["target"]),
                   shed_kwh=round(sum(d) * DT, 2), rebound_kwh=round(sum(max(0, x) for x in back) * DT, 2),
                   rebound_peak=round(max(back + [0]), 2), net_kwh=round((sum(d) - sum(back)) * DT, 2),
                   comfort_low=round(100 * e["low"]), truth=round(sum(e["truth"]) / n), truth_cf=round(sum(e["truth_cf"]) / n),
                   released=e["released"], moves=e["moves"], cancelled=bool(e.get("cancelled")))
        e.update(phase="done", report=rep)
        self.reports.append(rep)
        self.cf = None
        self.note(f"Event report: {rep['delivered']:.1f} kW average, {rep['covered']}% of the promise covered", "grid")

    # ---------- what the screens read ----------
    def flex_curve(self):
        if self._flex is None or self._flex[0] != self.b.k // 3:
            busy = self.event and self.event["phase"] in ("active", "recovery")
            self._flex = (self.b.k // 3, [] if busy or self.control != "flex" or not self.now else fx.curve(self.offers))
        return self._flex[1]

    def room_json(self, rid):
        r, rs, c, h = BY_ID[rid], self.b.rooms[rid], self.ctrl[rid], self.health[rid]
        here = self.now[rid] if self.now else []
        read, d = self.reading(rid, here), self.decisions.get(rid)
        a, conv = rs.action, self.control == "conventional"
        feels = comfort.feels_like(read.temp, read.rh, a.fan)
        m, s = c.belief.comfort_range(feels)
        fb = d.feedback if d and not conv else comfort.read_feedback(c, self.b.k, r.people)
        ok = read.occupied is not None
        slot = (self.event or {}).get("rooms", {}).get(rid) if self.event and self.event["phase"] == "active" else None
        alerts = list(d.alerts) if d and not conv else []
        if h["over"] >= 3:
            alerts.append(f"AC using {100 * (h['index'] - 1):.0f}% more power than its own reference: clean filter or service")
        return dict(
            id=rid, name=r.name, temp=round(read.temp, 1) if ok else None, rh=round(read.rh) if ok else None, co2=round(read.co2) if ok else None,
            lux=round(read.lux), occupied=read.occupied, people=len(here), feels=round(feels, 1), setpoint=a.setpoint, ac=a.ac, fan=a.fan,
            lights=a.lights, kw=round(rs.kw, 2), ac_kw=round(rs.ac_kw, 2), sun_kw=round(rs.sun_kw, 2), protected=r.protected,
            reason="Conventional control: fixed 22°C, always on" if conv else d.reason if d else "Starting",
            basis="none" if conv else d.basis if d else "none", confidence=d.confidence if d and not conv else "low",
            comfort=round(100 * m), spread=round(100 * s), feedback=dict(state=fb.state, counts=fb.counts, observed=None if fb.observed is None else round(100 * fb.observed),
            coverage=round(100 * fb.coverage), needed=fb.needed, repeated=fb.repeated),
            prefers=round(c.belief.mean, 1), prefers_sd=round(c.belief.sd, 1), votes_seen=round(c.belief.votes, 1), alerts=alerts,
            health=round(h["index"], 2), learning=len(h["ref"]) < 12, opt_in=self.opt_in[rid],
            override=c.override if c.override is not None and self.b.k < c.override_until else None,
            source="gateway" if rid in self.external and self.external[rid][1] >= self.b.k else "simulated", age=round(read.age_min),
            grid=dict(offset=slot["offset"], kw=slot["kw"], released=slot["released"]) if slot else None)

    def _snapshot(self, here=None):
        here = here if here is not None else self.now
        rooms = [self.room_json(r.id) for r in ROOMS]
        live = [x for x in rooms if x["occupied"] and not x["protected"]]
        n = sum(BY_ID[x["id"]].people for x in live)
        f = dict(k=self.b.k, t=clock(self.hour), hour=round(self.hour, 3), kw=round(self.b.kw, 2), base_kw=round(self.base.kw, 2),
                 kwh=round(sum(self.b.kwh.values()), 2), base_kwh=round(sum(self.base.kwh.values()), 2),
                 cf_kw=round(self.cf.kw, 2) if self.cf else None, target=self.event.get("target") if self.event and self.event["phase"] == "active" else None,
                 comfort=round(sum(x["comfort"] * BY_ID[x["id"]].people for x in live) / n) if n else None,
                 spread=round(sum(x["spread"] * BY_ID[x["id"]].people for x in live) / n) if n else None,
                 coverage=round(sum(x["feedback"]["coverage"] * BY_ID[x["id"]].people for x in live) / n) if n else 0,
                 truth=round(self.b.comfort_now(here) or 0) if here else None, base_truth=round(self.base.comfort_now(here) or 0) if here else None,
                 tout=round(self.b.weather.temp(self.hour), 1), rh_out=round(self.b.weather.rh(self.hour)),
                 sun=[round(x, 1) for x in self.b.weather.sun(self.hour)], ghi=round(self.b.weather.irradiance(self.hour)[0]),
                 rooms=rooms, base_rooms=[dict(id=r.id, temp=round(self.base.rooms[r.id].temp, 1), kw=round(self.base.rooms[r.id].kw, 2),
                                               setpoint=self.base.rooms[r.id].action.setpoint) for r in ROOMS])
        if self.frames and self.frames[-1]["k"] == f["k"]:
            self.frames[-1] = f
        else:
            self.frames.append(f)
        self.version += 1

    def state(self):
        f = self.frames[-1]
        saved = max(0.0, f["base_kwh"] - f["kwh"]) if f["base_kwh"] >= f["kwh"] else f["base_kwh"] - f["kwh"]
        e = None
        if self.event:
            e = {k: v for k, v in self.event.items() if k not in ("truth", "truth_cf")}
        return dict(
            version=self.version, frame=f, scenario=self.scenario, title=SCENARIOS[self.scenario]["title"], playing=self.playing, speed=self.speed,
            control=self.control, base_sp=self.base_sp, params=self.p.__dict__, city=CITIES[self.p.city]["name"], zone=CITIES[self.p.city]["zone"],
            month=MONTHS[self.p.month], online=self.online, ended=self.b.k >= STEPS, saved_kwh=round(saved, 1),
            saved_pct=round(100 * saved / f["base_kwh"], 1) if f["base_kwh"] else 0, saved_rs=round(saved * self.p.tariff),
            co2_kg=round(saved * GRID_KG_PER_KWH, 1), split={k: round(v, 1) for k, v in self.b.kwh.items()},
            base_split={k: round(v, 1) for k, v in self.base.kwh.items()}, flex=self.flex_curve(), event=e, reports=self.reports[-6:],
            log=self.log[-24:][::-1], votes=self.vote_log[-30:][::-1], phone_votes=self.phone_votes, consents=self.consents,
            warm_limit=comfort.warm_limit(self.b.weather.running_mean))

    def history(self):
        slim = ("k", "t", "kw", "base_kw", "cf_kw", "target", "comfort", "truth", "base_truth", "tout", "kwh", "base_kwh")
        return [{k: f[k] for k in slim} for f in self.frames]

    def frame(self, k):
        k = int(number(k, 0, STEPS, "Step"))
        return min(self.frames, key=lambda f: abs(f["k"] - k))

    def preview(self, rid, setpoint, fan=False, minutes=60):
        """What would happen in one room, before anyone commits to it."""
        if rid not in BY_ID:
            raise BadRequest("Unknown room")
        sp, v, steps = number(setpoint, 16, 30, "Setpoint"), self.view(rid), int(minutes) // 5
        args = (self.hour, self.b.weather, v["people"], v["lights"])
        kw, temps = fx.forecast(BY_ID[rid], v["temp"], v["rh"], [sp] * steps, *args, bool(fan), self.p.rotate, v["wear"], self.p.ac_efficiency)
        kw0, t0 = fx.forecast(BY_ID[rid], v["temp"], v["rh"], [v["setpoint"] if v["ac"] else None] * steps, *args, v["base_fan"], self.p.rotate, v["wear"], self.p.ac_efficiency)
        fine = [round(100 * v["belief"].comfort(comfort.feels_like(t, v["rh"], fan))) for t in temps]
        return dict(temps=[round(t, 1) for t in temps], comfort=fine, kw=round(sum(kw) / steps, 2), now_kw=round(sum(kw0) / steps, 2),
                    comfort_now=round(100 * v["belief"].comfort(comfort.feels_like(t0[-1], v["rh"], v["base_fan"]))))

    # ---------- one door for every manager action ----------
    def handle(self, action, body=None):
        b = body or {}
        rid = b.get("room")
        if action in ("override", "clear", "opt_in", "sensor", "wear", "sim_vote", "preview") and rid not in BY_ID:
            raise BadRequest("Unknown room")
        out = None
        if action == "play":
            self.playing = self.b.k < STEPS
        elif action == "pause":
            self.playing = False
        elif action == "speed":
            if b.get("speed") not in SPEEDS:
                raise BadRequest("Unknown speed")
            self.speed = b["speed"]
        elif action == "step":
            self.advance(b.get("n", 1))
        elif action == "scenario":
            self.load(b.get("id", self.scenario))
        elif action == "params":
            keep = {k: getattr(self.p, k) for k in self.p.__dict__}
            for k, v in b.items():
                if k == "city":
                    if v not in CITIES:
                        raise BadRequest("Unknown city")
                    keep[k] = v
                elif k in LIMITS:
                    keep[k] = number(v, *LIMITS[k], k)
            keep["month"] = int(keep["month"])
            start = number(b["start"], OPEN_H, CLOSE_H - 1, "Start") if "start" in b else None
            self.load(self.scenario, keep, start)
        elif action == "control":
            if b.get("mode") not in ("flex", "conventional"):
                raise BadRequest("Unknown mode")
            if self.event and self.event["phase"] in ("active", "recovery"):
                raise BadRequest("Wait for the grid event to finish")
            if b["mode"] == "flex" and self.control != "flex":
                for r in ROOMS:
                    c = self.ctrl[r.id]
                    c.setpoint, c.fan, c.moved_at, c.fan_at = self.b.rooms[r.id].action.setpoint, False, -99, -99
            self.control, self._flex = b["mode"], None
            self.note("ComfortVote Flex is now in control" if b["mode"] == "flex" else "Back to conventional control: fixed 22°C")
            if self.now and b["mode"] == "flex":
                for r in ROOMS:
                    self.decisions[r.id] = comfort.decide(r, self.ctrl[r.id], self.reading(r.id, self.now[r.id]), self.b.k, self.b.weather, self.hour, self.p.tariff)
        elif action == "baseline":
            sp = number(b.get("setpoint"), 22, 26, "Baseline")
            seed = SCENARIOS[self.scenario].get("seed", self.seed)
            k, hist = self.b.k, self.frames
            if self.scenario == "judge" or self.event and self.event["phase"] in ("active", "recovery"):
                raise BadRequest("The baseline cannot change during this event")
            # replay the baseline day from opening with the same people and weather
            self.base_sp = sp
            nb, ppl = Building(seed, self.p), People(seed, self.p.occupancy)
            nb.start_day()
            ppl.forced = {}
            marks = {f["k"]: f for f in hist}
            begin = min((x[0] for x in self.script), default=10 ** 6)
            while nb.k < k:
                if nb.k >= begin:
                    ppl.forced = dict(self.people.forced)
                h = ppl.step()
                nb.step({r.id: Action(True, 22.0 if r.protected else sp, False, True) for r in ROOMS}, h)
                if nb.k in marks:
                    marks[nb.k].update(base_kw=round(nb.kw, 2), base_kwh=round(sum(nb.kwh.values()), 2), base_truth=round(nb.comfort_now(h) or 0))
            for rid_, rs in self.base.rooms.items():
                nb.rooms[rid_].wear = rs.wear
            self.base = nb
        elif action == "sim_vote":
            out = self.vote(rid, b.get("kind"), f"scripted-{self.b.k}-{b.get('i', 0)}", 1e12, scripted=True)
        elif action == "request":
            self.request(b.get("kw"), b.get("minutes"))
        elif action == "accept":
            self.accept()
        elif action == "reject":
            self.reject()
        elif action == "cancel":
            self.cancel()
        elif action == "override":
            sp, hours = number(b.get("setpoint"), 16, 30, "Setpoint"), number(b.get("hours", 1), 0.25, 10, "Hours")
            if BY_ID[rid].protected:
                raise BadRequest("The pharmacy is protected and stays at 22°C")
            self.ctrl[rid].override, self.ctrl[rid].override_until = sp, self.b.k + round(hours / DT)
            self._flex = None
            self.note(f"{BY_ID[rid].name} set by hand to {sp:g}°C")
        elif action == "clear":
            self.ctrl[rid].override, self._flex = None, None
            self.note(f"{BY_ID[rid].name} back to automatic")
        elif action == "opt_in":
            if BY_ID[rid].protected:
                raise BadRequest("The pharmacy cannot join grid events")
            self.opt_in[rid], self._flex = bool(b.get("on")), None
        elif action == "sensor":
            self.sensor_ok[rid], self._flex = bool(b.get("on")), None
        elif action == "wear":
            self.b.rooms[rid].wear = self.base.rooms[rid].wear = number(b.get("factor"), 1, 2, "Factor")
        elif action == "online":
            self.online = bool(b.get("on"))
        elif action == "preview":
            return self.preview(rid, b.get("setpoint"), b.get("fan"))
        elif action == "history":
            return self.history()
        elif action == "frame":
            return self.frame(b.get("k"))
        elif action == "economics":
            return economics.calculate(b)
        elif action == "gateway":
            out = gateway.ingest(self, b)
        elif action == "commands":
            return self.commands
        else:
            raise BadRequest("Unknown action")
        self._snapshot()
        return out
