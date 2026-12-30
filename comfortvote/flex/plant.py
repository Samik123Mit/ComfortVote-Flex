"""The simulated clinic: 186 m2, six rooms, eight split ACs, stepped every 5 minutes.

One thermal resistance and one capacitance per room (1R1C). Same envelope, AC, lighting and people as the original
simulator (sim.py), with three changes: 5-minute steps, sun through real window areas, and a room whose setpoint is
raised now coasts up physically (the original let it jump to the new setpoint).
Nothing here is visible to the controller except what `readings()` returns.
"""
import math
import random
from dataclasses import dataclass, field

DT = 1 / 12                             # hours per step (5 min)
OPEN_H, CLOSE_H = 9, 19
STEPS = int((CLOSE_H - OPEN_H) / DT)    # 120 steps a day
DAYS_PER_MONTH = 26
AREA_M2 = 186
TARIFF, GRID_KG_PER_KWH = 9.0, 0.71
PLUG_KW = 3000 / (8 * DAYS_PER_MONTH * 10)
UA_PER_AC, C_PER_AC = 0.16, 0.8         # kW/K and kWh/K, from sim.py
AC_CAPACITY, FAN_KW, SHGC = 5.3, 0.06, 0.6
AC_TAU = 0.25                           # h, how fast an AC pulls a room to its setpoint
VENT_ACH, BASE_ACH = 3.0, 0.5
TRUE_FAN_EFFECT, TRUE_RH_EFFECT = 1.2, 0.05     # hidden from the controller, which assumes its own values
COMFORT_HALF_WIDTH = 1.5


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    x: float                            # plan position and size in metres (origin north-west)
    z: float
    w: float
    d: float
    n_ac: int
    people: int
    p_occupied: float
    light_kw: float
    daylight: float                     # 0..1
    volume: float
    window_m2: float
    azimuth: float                      # direction the window faces, degrees from north
    shade: float                        # share of sun that gets past overhang and blinds
    protected: bool = False


ROOMS = [
    Room("reception", "Reception", 10.0, 0.0, 5.5, 5.2, 2, 2, 0.95, 0.45, 0.8, 120, 4.0, 90, 0.7),
    Room("waiting", "Waiting area", 4.0, 0.0, 6.0, 5.2, 2, 5, 0.85, 0.50, 0.3, 130, 1.8, 0, 0.8),
    Room("consult1", "Consult 1", 11.0, 6.8, 4.5, 5.2, 1, 2, 0.70, 0.30, 0.7, 75, 2.6, 90, 0.7),
    Room("consult2", "Consult 2", 6.5, 6.8, 4.5, 5.2, 1, 2, 0.70, 0.30, 0.1, 75, 0.8, 180, 0.7),
    Room("meeting", "Meeting room", 0.0, 6.8, 6.5, 5.2, 1, 4, 0.35, 0.35, 0.8, 90, 3.4, 270, 0.7),
    Room("pharmacy", "Pharmacy", 0.0, 0.0, 4.0, 5.2, 1, 1, 0.90, 0.33, 0.1, 60, 0.6, 0, 0.8, True),
]
BY_ID = {r.id: r for r in ROOMS}


def cop(tout):
    return max(2.0, 3.2 - 0.05 * (tout - 35))


@dataclass
class Params:
    """Scenario Lab settings. Defaults are the reference clinic."""
    city: str = "delhi"
    month: int = 4                      # 0 = January
    d_temp: float = 0.0
    d_rh: float = 0.0
    solar: float = 1.0
    occupancy: float = 1.0
    participation: float = 1.0          # 1 = the reference voting rate, 0 = nobody votes
    rotate: float = 0.0                 # turns the building, degrees
    ac_efficiency: float = 1.0
    tariff: float = TARIFF


class People:
    """Who is where, and how warm each person likes it. Shared by every strategy so comparisons are paired."""

    def __init__(self, seed, occupancy=1.0):
        self.rng, self.occupancy = random.Random(seed), occupancy
        self.on = {r.id: self.rng.random() < r.p_occupied for r in ROOMS}
        self.pool = {r.id: [self.rng.gauss(24.5, 1.3) for _ in range(r.people * 3)] for r in ROOMS}
        self.here = {r.id: [] for r in ROOMS}
        self.forced = {}                # room -> headcount fixed by a scenario
        self.k = 0

    def step(self):
        if self.k % 3 == 0:                                         # people come and go every 15 minutes
            for r in ROOMS:
                p = min(0.97, r.p_occupied * min(1.25, self.occupancy))
                stay = max(0.8, p)
                was = self.on[r.id]
                self.on[r.id] = self.rng.random() < (stay if was else min(1.0, (1 - stay) * p / (1 - p)))
                fresh = self.rng.sample(self.pool[r.id], r.people)
                if not was or self.k % 12 == 0 or not self.here[r.id]:
                    self.here[r.id] = fresh                         # a new group each hour, or on arrival
        self.k += 1
        out = {}
        for r in ROOMS:
            n = self.forced.get(r.id)
            if n is None:
                n = max(1, round(r.people * self.occupancy)) if self.on[r.id] else 0
            group = self.here[r.id] or self.pool[r.id]
            out[r.id] = [(group + self.pool[r.id] * 9)[i] for i in range(n)]
        return out


@dataclass
class Action:
    """What the gateway sends to one room."""
    ac: bool = True
    setpoint: float = 22.0
    fan: bool = False
    lights: bool = True


@dataclass
class RoomState:
    room: Room
    temp: float = 30.0
    rh: float = 50.0
    co2: float = 450.0
    vent: int = 0
    wear: float = 1.0                   # 1.3 = this AC needs 30% more electricity for the same cooling
    action: Action = field(default_factory=Action)
    ac_kw: float = 0.0
    kw: float = 0.0
    q: float = 0.0                      # cooling delivered, kW thermal
    sun_kw: float = 0.0
    lux: float = 0.0


def solar_gain(room, weather, hour, rotate=0.0):
    return room.window_m2 * SHGC * room.shade * weather.on_window(hour, room.azimuth + rotate) / 1000


class Building:
    def __init__(self, seed=7, params=None, mismatch=True):
        self.p = params or Params()
        self.rng = random.Random(seed + 5000)
        self.vote_rng = random.Random(seed + 9000)
        # The real building never matches the datasheet: each room's envelope, mass and gains are off by up to ~15%.
        def off():
            return self.rng.uniform(0.87, 1.15) if mismatch else 1.0
        self.true = {r.id: (off(), off(), off()) for r in ROOMS}
        self.rooms = {r.id: RoomState(r) for r in ROOMS}
        self.weather = None
        self.k = 0
        self.kwh = dict(ac=0.0, light=0.0, fan=0.0, plug=0.0)
        self.m = dict(person=0, comfy=0, ddh=0.0, occ=0, good=0, switches=0, hot=0, ok=0, cold=0)
        self.peak = self.kw = 0.0

    def refresh(self):
        p = self.p
        self.weather = Weather_(p.city, p.month, p.d_temp, p.d_rh, p.solar)

    def start_day(self):
        self.refresh()
        self.k = 0
        for rs in self.rooms.values():
            rs.temp = self.weather.temp(OPEN_H) + 1.5
            rs.co2, rs.rh = 450, self.weather.rh(OPEN_H) * 0.9

    @property
    def hour(self):
        return OPEN_H + self.k * DT

    def feels(self, rs):
        return rs.temp + TRUE_RH_EFFECT * (rs.rh - 50) - (TRUE_FAN_EFFECT if rs.action.fan else 0)

    def votes(self, people):
        """Simulated occupants, asked every 15 minutes. Uncomfortable people answer more often (15% vs 3%)."""
        out = {r.id: {} for r in ROOMS}
        for rid, prefs in people.items():
            t = self.feels(self.rooms[rid])
            for n in prefs:
                d, u = t - n, self.vote_rng.random()
                kind = "hot" if d > COMFORT_HALF_WIDTH else "cold" if d < -COMFORT_HALF_WIDTH else "ok"
                if u < (0.03 if kind == "ok" else 0.15) * self.p.participation:
                    out[rid][kind] = out[rid].get(kind, 0) + 1
                    self.m[kind] += 1
        return out

    def step(self, actions, people, follow_air_prompt=()):
        """Advance 5 minutes. `actions`: room id -> Action."""
        hour, w = self.hour + DT / 2, self.weather
        tout, rh_out = w.temp(hour), w.rh(hour)
        ghi = w.irradiance(hour)[0]
        total = PLUG_KW
        for rid, rs in self.rooms.items():
            r, a, prefs = rs.room, actions[rid], people[rid]
            ua_f, c_f, g_f = self.true[rid]
            self.m["switches"] += (a.ac != rs.action.ac) + (a.fan != rs.action.fan)
            rs.action = a
            if rid in follow_air_prompt and self.rng.random() < 0.6 / 3:
                rs.vent = 12
            ach = VENT_ACH if rs.vent > 0 else BASE_ACH
            rs.vent = max(0, rs.vent - 1)
            rs.sun_kw = solar_gain(r, w, hour, self.p.rotate)
            rs.lux = 900 * ghi / 1000 * r.daylight
            gains = 0.1 * len(prefs) + (r.light_kw if a.lights else 0) + 0.15 * g_f + rs.sun_kw
            ua = UA_PER_AC * r.n_ac * ua_f + 0.33 * ach * r.volume / 1000
            c = C_PER_AC * r.n_ac * c_f
            decay = math.exp(-DT * ua / c)
            t_eq = tout + gains / ua
            free = t_eq + (rs.temp - t_eq) * decay
            q = 0.0
            if a.ac and free > a.setpoint:
                goal = a.setpoint + max(0.0, rs.temp - a.setpoint) * math.exp(-DT / AC_TAU)
                q = min(AC_CAPACITY * r.n_ac, max(0.0, (free - goal) * ua / (1 - decay)))
            rs.temp = free - q / ua * (1 - decay)
            rs.q = q
            rs.ac_kw = q / (cop(tout) * self.p.ac_efficiency) * rs.wear
            target_rh = min(90, 50 + 0.3 * (rh_out - 50) + 1.5 * max(0, rs.temp - 24)) if a.ac else rh_out * 0.9
            rs.rh += (target_rh - rs.rh) * (1 - math.exp(-DT / 0.4))
            gen = len(prefs) * 0.018 / r.volume * 1e6
            rs.co2 = 420 + (rs.co2 - 420) * math.exp(-ach * DT) + gen / ach * (1 - math.exp(-ach * DT))
            fan, light = FAN_KW * a.fan, r.light_kw * a.lights
            rs.kw = rs.ac_kw + fan + light
            total += rs.kw
            self.kwh["ac"] += rs.ac_kw * DT
            self.kwh["fan"] += fan * DT
            self.kwh["light"] += light * DT
            t = self.feels(rs)
            for n in prefs:
                miss = abs(t - n) - COMFORT_HALF_WIDTH
                self.m["person"] += 1
                self.m["comfy"] += miss <= 0
                self.m["ddh"] += max(0.0, miss) * DT
            if prefs:
                self.m["occ"] += 1
                self.m["good"] += rs.co2 < 1000
        self.kwh["plug"] += PLUG_KW * DT
        self.kw = total
        self.peak = max(self.peak, total)
        self.k += 1
        return total

    def comfort_now(self, people):
        """Ground truth, for scoring only. The controller never sees this."""
        n = hit = 0
        for rid, prefs in people.items():
            t = self.feels(self.rooms[rid])
            n += len(prefs)
            hit += sum(abs(t - x) <= COMFORT_HALF_WIDTH for x in prefs)
        return 100 * hit / n if n else None

    def summary(self):
        m, total = self.m, sum(self.kwh.values())
        return dict(total_kwh=total, **{f"{k}_kwh": v for k, v in self.kwh.items()}, peak_kw=self.peak,
                    comfort_pct=100 * m["comfy"] / max(1, m["person"]), discomfort_dh=m["ddh"],
                    good_air_pct=100 * m["good"] / max(1, m["occ"]), switches=m["switches"],
                    votes=m["hot"] + m["ok"] + m["cold"])


from .climate import Weather as Weather_  # noqa: E402
