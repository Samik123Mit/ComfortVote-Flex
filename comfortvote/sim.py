"""Simulated reference building: 186 m² Delhi clinic, 6 rooms, 8 split ACs, 10 h/day, 26 days/month,
8 cooling months. Replaces the hardware kit so the comfort engine can be tested end to end.

Everything here is a simplified model (1-node thermal room, synthetic weather and occupants);
numbers it produces are simulation results, not field measurements.
"""
import math
import random
from dataclasses import dataclass, field

from .engine import Decision, Reading, RoomConfig, RoomControl, ac_health_alert, decide

DT = 0.25                       # hours per tick (15 min)
OPEN_H, CLOSE_H = 9, 19         # operating hours
TICKS_PER_DAY = int((CLOSE_H - OPEN_H) / DT)
DAYS_PER_MONTH = 26
TARIFF = 9.0                    # ₹/kWh
GRID_KG_PER_KWH = 0.71          # CEA grid emission factor (approx.)
PLUG_KW = 3000 / (8 * DAYS_PER_MONTH * 10)   # plug loads, unchanged by ComfortVote
AREA_M2 = 186
BASELINE_SETPOINT = 22.0

# Delhi cooling months: (month, Tmin, Tmax, outdoor RH%) — climate-normal approximations.
WEATHER = [("Mar", 15, 30, 45), ("Apr", 21, 36, 30), ("May", 26, 40, 30), ("Jun", 28, 39, 50),
           ("Jul", 27, 35, 75), ("Aug", 27, 34, 80), ("Sep", 25, 34, 70), ("Oct", 19, 33, 50)]


@dataclass
class RoomSpec:
    cfg: RoomConfig
    n_ac: int
    people: int          # headcount when occupied
    p_occupied: float    # long-run share of open hours the room is in use
    light_kw: float
    window: float        # daylight factor 0..1
    volume_m3: float


ROOMS = [
    RoomSpec(RoomConfig("reception", "Reception"), 2, 2, 0.95, 0.45, 0.8, 120),
    RoomSpec(RoomConfig("waiting", "Waiting area"), 2, 5, 0.85, 0.50, 0.3, 130),
    RoomSpec(RoomConfig("consult1", "Consult 1"), 1, 2, 0.70, 0.30, 0.7, 75),
    RoomSpec(RoomConfig("consult2", "Consult 2"), 1, 2, 0.70, 0.30, 0.1, 75),
    RoomSpec(RoomConfig("meeting", "Meeting room 1"), 1, 4, 0.35, 0.35, 0.8, 90),
    RoomSpec(RoomConfig("pharmacy", "Pharmacy", exempt=True), 1, 1, 0.90, 0.33, 0.1, 60),
]
UA_PER_AC = 0.16        # kW/K envelope conductance per AC-served zone (calibrated to ~16,600 kWh baseline)
C_PER_AC = 0.8          # kWh/K thermal capacitance
AC_CAPACITY = 5.3       # kW thermal per 1.5 TR unit
FAN_KW = 0.06
DEGRADING_ROOM = "consult1"   # its AC filter clogs over the season (to demo AC-health detection)


def t_out(tmin, tmax, hour):
    """Sinusoidal day: minimum ~05:00, maximum ~15:00."""
    return (tmin + tmax) / 2 - (tmax - tmin) / 2 * math.cos(math.pi * (hour - 5) / 10 if hour <= 15
                                                           else math.pi * (1 + (hour - 15) / 14))


def cop(tout):
    return max(2.0, 3.2 - 0.05 * (tout - 35))


@dataclass
class Clock:
    month: int = 0
    day: int = 0
    tick: int = 0

    @property
    def hour(self):
        return OPEN_H + self.tick * DT

    def advance(self):
        self.tick += 1
        if self.tick >= TICKS_PER_DAY:
            self.tick, self.day = 0, self.day + 1
            if self.day >= DAYS_PER_MONTH:
                self.day, self.month = 0, (self.month + 1) % len(WEATHER)
        return self.tick == 0

    def label(self):
        h = self.hour
        return f"{WEATHER[self.month][0]} day {self.day + 1}, {int(h):02d}:{int(h % 1 * 60):02d}"


class Occupants:
    """Shared by baseline and ComfortVote runs so both see the same people at the same time."""

    def __init__(self, seed):
        self.rng = random.Random(seed)
        self.state = {s.cfg.id: self.rng.random() < s.p_occupied for s in ROOMS}
        # each room has a pool of people with personal neutral temperatures (°C, incl. clothing)
        self.prefs = {s.cfg.id: [self.rng.gauss(24.5, 1.3) for _ in range(s.people * 3)] for s in ROOMS}

    def step(self):
        out = {}
        for s in ROOMS:
            occ = self.state[s.cfg.id]
            # sticky two-state Markov chain whose long-run occupied share is p_occupied
            stay = max(0.8, s.p_occupied)
            p_on = min(1.0, (1 - stay) * s.p_occupied / (1 - s.p_occupied))
            occ = self.rng.random() < (stay if occ else p_on)
            self.state[s.cfg.id] = occ
            n = s.people if occ else 0
            out[s.cfg.id] = self.rng.sample(self.prefs[s.cfg.id], n)
        return out


@dataclass
class RoomSim:
    spec: RoomSpec
    ctrl: RoomControl = field(default_factory=RoomControl)
    temp: float = 30.0
    rh: float = 50.0
    co2: float = 450.0
    vent_ticks: int = 0
    decision: Decision | None = None
    reading: Reading | None = None
    votes: dict = field(default_factory=dict)
    kwh_today: float = 0.0
    cooling_dh_today: float = 0.0
    health_index: list = field(default_factory=list)
    kw: float = 0.0


class Building:
    """mode: 'baseline' (fixed setpoint, manual on all day) or 'comfortvote'."""

    def __init__(self, mode, seed=7, baseline_setpoint=BASELINE_SETPOINT, policy="votes"):
        # policy (comfortvote mode only): "votes" = the product; "silent" = same engine, votes ignored;
        # "fixed" = same automation held at 24°C, votes ignored. The last two isolate what voting adds.
        self.mode, self.baseline_setpoint, self.policy = mode, baseline_setpoint, policy
        self.rng = random.Random(seed + (0 if mode == "baseline" else 1000))
        self.rooms = {s.cfg.id: RoomSim(s) for s in ROOMS}
        self.season_day = 0
        self.totals = dict(ac=0.0, light=0.0, fan=0.0, plug=0.0, person_ticks=0, comfy_ticks=0,
                           occ_room_ticks=0, good_air_ticks=0, hot=0, ok=0, cold=0)
        self.alerts = {}

    def start_day(self, clock):
        tmin, tmax, rh_out = WEATHER[clock.month][1:]
        for rs in self.rooms.values():
            if rs.kwh_today and rs.cooling_dh_today > 1:
                rs.health_index.append(rs.kwh_today / rs.cooling_dh_today)
                rs.health_index = rs.health_index[-14:]
            rs.kwh_today = rs.cooling_dh_today = 0
            rs.temp = t_out(tmin, tmax, OPEN_H) + 1.5      # free-floated overnight
            rs.co2, rs.rh = 450, rh_out * 0.9
        self.season_day += 1

    def step(self, clock, people, grid="normal", extra_votes=None, sensor_override=None):
        """Advance one tick. people: {room_id: [prefs...]}; extra_votes: {room_id: {kind: n}} from real phones."""
        name, tmin, tmax, rh_out = WEATHER[clock.month]
        hour = clock.hour + DT / 2
        tout = t_out(tmin, tmax, hour)
        t_rm = (tmin + tmax) / 2
        sun = max(0.0, math.sin(math.pi * (hour - 6) / 12))
        building_kw = PLUG_KW
        for rid, rs in self.rooms.items():
            s, prefs = rs.spec, people[rid]
            occupied = bool(prefs)
            lux = 700 * sun * s.window
            rs.reading = Reading(rs.temp, rs.rh, rs.co2, lux, occupied)
            if sensor_override and rid in sensor_override:      # real sensor node replaces the model
                rs.reading = sensor_override[rid]
            r = rs.reading

            # --- control ---
            votes = rs.votes = self._votes(rs, prefs)
            for k, n in (extra_votes or {}).get(rid, {}).items():
                votes[k] = votes.get(k, 0) + n
            if self.mode == "baseline":
                d = Decision(self.baseline_setpoint, True, False, True, "Baseline: fixed 22°C, always on")
            else:
                if self.policy == "fixed":
                    rs.ctrl.setpoint = rs.ctrl.ceiling = 24.0
                    rs.ctrl.ticks_since_hot = 0
                d = decide(s.cfg, rs.ctrl, r, votes if self.policy == "votes" else {}, t_rm, grid)
                if r.co2 > 1000 and self.rng.random() < 0.6:
                    rs.vent_ticks = 4                          # occupants follow the fresh-air prompt
            rs.decision = d

            # --- physics ---
            gains = 0.1 * len(prefs) + (s.light_kw if d.lights_on else 0) + 0.15 + 0.35 * sun * s.window
            ach = 3.0 if rs.vent_ticks > 0 else 0.5
            rs.vent_ticks = max(0, rs.vent_ticks - 1)
            ua, c = UA_PER_AC * s.n_ac + 0.33 * ach * s.volume_m3 / 1000, C_PER_AC * s.n_ac
            if d.ac_on:
                t_new = d.setpoint + (rs.temp - d.setpoint) * math.exp(-DT / 0.25)
                q = ua * (tout - t_new) + gains + c * (rs.temp - t_new) / DT
                cap = AC_CAPACITY * s.n_ac
                if q > cap:
                    q, t_new = cap, rs.temp + (gains + ua * (tout - rs.temp) - cap) * DT / c
                q = max(q, 0.0)
                degrade = 1 + 0.4 * min(1, self.season_day / 60) if rid == DEGRADING_ROOM else 1
                ac_kw = q / cop(tout) * degrade
                rs.cooling_dh_today += max(0.0, tout - t_new) * DT
                rs.rh = min(90, 50 + 0.3 * (rh_out - 50) + 1.5 * max(0, d.setpoint - 24))
            else:
                t_free = tout - 1 + gains / ua
                t_new = t_free + (rs.temp - t_free) * math.exp(-DT * ua / c)
                ac_kw = 0.0
                rs.rh = rh_out * 0.9
            rs.temp = t_new
            gen = len(prefs) * 0.018 / s.volume_m3 * 1e6        # ppm/h from occupants
            rs.co2 = 420 + (rs.co2 - 420) * math.exp(-ach * DT) + gen / ach * (1 - math.exp(-ach * DT))
            fan_kw = FAN_KW if d.fan_on else 0.0
            light_kw = s.light_kw if d.lights_on else 0.0
            rs.kw = ac_kw + fan_kw + light_kw
            rs.kwh_today += ac_kw * DT
            building_kw += rs.kw

            # --- metrics ---
            t = self.totals
            t["ac"] += ac_kw * DT
            t["fan"] += fan_kw * DT
            t["light"] += light_kw * DT
            for p in prefs:
                t["person_ticks"] += 1
                t["comfy_ticks"] += abs(self._t_eff(rs, d) - p) <= 1.5
            if occupied:
                t["occ_room_ticks"] += 1
                t["good_air_ticks"] += rs.co2 < 1000
            for k in ("hot", "ok", "cold"):
                t[k] += votes.get(k, 0)
            msg = ac_health_alert(rs.health_index) if self.mode == "comfortvote" else None
            self.alerts[rid] = (d.alerts if self.mode == "comfortvote" else []) + ([msg] if msg else [])
        self.totals["plug"] += PLUG_KW * DT
        return building_kw

    def _t_eff(self, rs, d):
        return rs.temp + 0.05 * (rs.rh - 50) - (1.2 if d and d.fan_on else 0)

    def _votes(self, rs, prefs):
        """Simulated occupants: uncomfortable people vote more often than comfortable ones."""
        v = {}
        t_eff = self._t_eff(rs, rs.decision)
        for p in prefs:
            diff = t_eff - p
            if diff > 1.5 and self.rng.random() < 0.15:
                v["hot"] = v.get("hot", 0) + 1
            elif diff < -1.5 and self.rng.random() < 0.15:
                v["cold"] = v.get("cold", 0) + 1
            elif abs(diff) <= 1.5 and self.rng.random() < 0.03:
                v["ok"] = v.get("ok", 0) + 1
        return v

    def summary(self):
        t = self.totals
        total = t["ac"] + t["light"] + t["fan"] + t["plug"]
        votes = t["hot"] + t["ok"] + t["cold"]
        return dict(ac_kwh=t["ac"], light_kwh=t["light"], fan_kwh=t["fan"], plug_kwh=t["plug"],
                    total_kwh=total, eui=total / AREA_M2,
                    comfort_pct=100 * t["comfy_ticks"] / max(1, t["person_ticks"]),
                    ok_vote_pct=100 * t["ok"] / max(1, votes),
                    good_air_pct=100 * t["good_air_ticks"] / max(1, t["occ_room_ticks"]))


def dr_window(clock):
    """Demand-response events on alternate days of the two hottest months, 15:00–17:00."""
    if WEATHER[clock.month][0] not in ("May", "Jun") or clock.day % 2:
        return "normal"
    h = clock.hour
    return "precool" if 14 <= h < 15 else "peak" if 15 <= h < 17 else "normal"


def run_season(baseline_setpoint=BASELINE_SETPOINT, seed=7, dr=True, policy="votes"):
    """Full 8-month season, baseline and ComfortVote side by side with identical occupants."""
    occ = Occupants(seed)
    base, cv = Building("baseline", seed, baseline_setpoint), Building("comfortvote", seed, policy=policy)
    clock = Clock()
    peak_base = peak_cv = peak_ticks = 0.0
    for _ in range(len(WEATHER) * DAYS_PER_MONTH):
        base.start_day(clock)
        cv.start_day(clock)
        for _ in range(TICKS_PER_DAY):
            people = occ.step()
            window = dr_window(clock)
            kb, kc = base.step(clock, people), cv.step(clock, people, window if dr else "normal")
            if window == "peak":                     # measured in the DR window even when dr=False
                peak_base, peak_cv, peak_ticks = peak_base + kb, peak_cv + kc, peak_ticks + 1
            clock.advance()
    b, c = base.summary(), cv.summary()
    saved = b["total_kwh"] - c["total_kwh"]
    return dict(baseline=b, comfortvote=c, saved_kwh=saved, saved_pct=100 * saved / b["total_kwh"],
                saved_rupees=saved * TARIFF, co2_t=saved * GRID_KG_PER_KWH / 1000,
                peak_kw_baseline=peak_base / max(1, peak_ticks), peak_kw_cv=peak_cv / max(1, peak_ticks),
                baseline_setpoint=baseline_setpoint,
                ac_health_alerts=[a for rid, al in cv.alerts.items() for a in al if "AC using" in a])
