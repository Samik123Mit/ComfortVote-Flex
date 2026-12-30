"""ComfortVote Flex comfort controller.

What it may see: room sensors, votes, expected headcount, outdoor temperature. What it may not see: anyone's true
preference. Its assumptions about people (constants below) differ on purpose from the simulator's hidden values.

Two layers, so a manager can follow both:
1. A slow belief about each room's preferred "feels-like" temperature, updated by every vote (Bayes on a grid).
2. A fast, balanced reaction to what people said in the last 30 minutes.
Silence changes neither: it only means feedback coverage is low.
"""
import math
from dataclasses import dataclass, field

from .plant import FAN_KW, Action, cop

SP_MIN, SP_MAX, SP_STEP = 23.0, 27.0, 0.5
REFERENCE_SP = 24.0                     # BEE default setting; also the comfort level Flex must not fall below
PRIOR_MEAN, PRIOR_SD = 24.0, 1.5        # before any vote: centred on the BEE default, deliberately broad
PERSON_SD, HALF_WIDTH = 1.5, 1.5        # assumed spread between people, and how far off still feels fine
FAN_EFFECT, RH_EFFECT = 1.0, 0.04       # assumed: a ceiling fan feels 1 C cooler; +10% RH feels 0.4 C warmer
UNHAPPY_BIAS = 3.0                      # assumed: unhappy people are 3x as likely to vote, so OK votes count for more
FADE_DAYS = 15.0                        # old votes fade
FRESH_MIN, HALF_LIFE_MIN = 30, 20       # a vote is fresh for 30 min and loses half its weight every 20
MAJORITY, MIN_SHARE_OF_ROOM = 0.6, 0.25
MOVE_COOLDOWN, REVERSE_COOLDOWN, FAN_DWELL = 3, 6, 6        # steps of 5 min: 15, 30 and 30 min
NUDGE_STEPS, NUDGE_MAX = 12, 1.0        # a vote's direct effect lasts an hour
VACANT_STEPS = 6                        # 30 min of confirmed vacancy
CO2_LIMIT, RH_LIMIT, DAYLIGHT_LUX = 1000, 65, 300
DISCOMFORT_PRICE = 12.0                 # Rs per person-hour of predicted discomfort, tuned on seeds 100-107 only
IMAC_SLOPE, IMAC_INTERCEPT, IMAC_HALF_BAND = 0.28, 17.87, 2.4   # see docs/ASSUMPTIONS.md: band width NOT verified

GRID = [19 + 0.25 * i for i in range(45)]                     # possible room preferences, 19..30 C


def _phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


_N = 60                                                         # lookup of outcomes against (feels - preference)
_OK, _HOT = [], []
for _i in range(-_N * 4, _N * 4 + 1):
    _d = _i / 20
    _OK.append(_phi((_d + HALF_WIDTH) / PERSON_SD) - _phi((_d - HALF_WIDTH) / PERSON_SD))
    _HOT.append(_phi((_d - HALF_WIDTH) / PERSON_SD))


def _at(table, d):
    return table[max(0, min(len(table) - 1, round(d * 20) + _N * 4))]


class Belief:
    """What the controller thinks this room likes, from votes alone."""

    def __init__(self):
        self.prior = [-0.5 * ((g - PRIOR_MEAN) / PRIOR_SD) ** 2 for g in GRID]
        self.evidence = [0.0] * len(GRID)
        self.votes = 0.0
        self._norm()

    def _norm(self):
        lp = [a + b for a, b in zip(self.prior, self.evidence)]
        top = max(lp)
        w = [math.exp(v - top) for v in lp]
        s = sum(w)
        self.p = [v / s for v in w]
        self._memo = {}
        self.mean = sum(p * g for p, g in zip(self.p, GRID))
        self.sd = math.sqrt(sum(p * (g - self.mean) ** 2 for p, g in zip(self.p, GRID)))

    def learn(self, votes, feels):
        for kind, n in votes.items():
            if kind not in ("hot", "ok", "cold") or not n:
                continue
            for i, g in enumerate(GRID):
                ok, hot = _at(_OK, feels - g), _at(_HOT, feels - g)
                cold = max(0.0, 1 - ok - hot)
                total = ok + UNHAPPY_BIAS * (hot + cold)
                p = {"ok": ok, "hot": UNHAPPY_BIAS * hot, "cold": UNHAPPY_BIAS * cold}[kind] / total
                self.evidence[i] += n * math.log(max(p, 1e-4))
            self.votes += n
        self._norm()

    def fade(self, days=1.0):
        f = 0.5 ** (days / FADE_DAYS)
        self.evidence = [e * f for e in self.evidence]
        self.votes *= f
        self._norm()

    def comfort(self, feels):
        """Predicted share of people comfortable, 0..1."""
        key = round(feels * 20)
        if key not in self._memo:
            self._memo[key] = sum(p * _at(_OK, key / 20 - g) for p, g in zip(self.p, GRID) if p > 1e-4)
        return self._memo[key]

    def comfort_range(self, feels):
        """Mean and one-sigma spread of that prediction."""
        m = self.comfort(feels)
        v = sum(p * (_at(_OK, feels - g) - m) ** 2 for p, g in zip(self.p, GRID) if p > 1e-4)
        return m, math.sqrt(v)


def feels_like(temp, rh, fan):
    return temp + RH_EFFECT * (rh - 50) - (FAN_EFFECT if fan else 0)


@dataclass
class Reading:
    temp: float
    rh: float
    co2: float
    lux: float
    occupied: bool | None               # None = the occupancy sensor is not reporting
    age_min: float = 0.0


@dataclass
class Feedback:
    """The last 30 minutes, kept as four separate facts so none is mistaken for another."""
    state: str = "none"                 # none, stale, sparse, comfortable, majority_hot, majority_cold, split, mixed
    counts: dict = field(default_factory=dict)
    weight: float = 0.0
    needed: float = 1.0
    observed: float | None = None       # share of fresh voters who said OK; None when nobody voted
    coverage: float = 0.0               # fresh voters / people expected in the room
    repeated: bool = False


@dataclass
class RoomControl:
    setpoint: float = 24.0
    fan: bool = False
    belief: Belief = field(default_factory=Belief)
    log: list = field(default_factory=list)         # (step, kind, n, phone?)
    nudge: float = 0.0
    nudge_until: int = -1
    fan_wish: bool | None = None
    moved_at: int = -99
    moved_dir: int = 0
    fan_at: int = -99
    acted_vote: int = -1                            # newest vote already acted on
    vacant: int = 0
    dark_until: int = -1
    override: float | None = None
    override_until: int = -1
    splits: int = 0


@dataclass
class Decision:
    action: Action
    reason: str
    basis: str                          # belief, votes, sensors, vacant, manual, protected
    alerts: list
    feedback: Feedback
    predicted: float                    # 0..1
    spread: float
    confidence: str                     # low, medium, high


def read_feedback(ctrl, k, headcount):
    fresh = [(kk, kind, n) for kk, kind, n, _ in ctrl.log if (k - kk) * 5 <= FRESH_MIN and kind in ("hot", "ok", "cold")]
    fb = Feedback(needed=max(1.0, MIN_SHARE_OF_ROOM * headcount))
    if not fresh:
        fb.state = "stale" if any(v[1] in ("hot", "ok", "cold") for v in ctrl.log) else "none"
        return fb
    w = dict(hot=0.0, ok=0.0, cold=0.0)
    c = dict(hot=0, ok=0, cold=0)
    for kk, kind, n in fresh:
        w[kind] += n * 0.5 ** ((k - kk) * 5 / HALF_LIFE_MIN)
        c[kind] += n
    total, count = sum(w.values()), sum(c.values())
    fb.counts, fb.weight = c, total
    fb.observed, fb.coverage = c["ok"] / count, min(1.0, count / max(1, headcount))
    for side in ("hot", "cold"):            # the same complaint in two separate 15-minute periods of the last hour
        when = {kk // 3 for kk, kind, n, _ in ctrl.log if kind == side and k - kk <= 12}
        if len(when) >= 2 and c[side] and not c["cold" if side == "hot" else "hot"]:
            fb.repeated = True
    if count < fb.needed - 1e-9 and not fb.repeated:
        fb.state = "sparse"
    elif w["hot"] / total >= MAJORITY:
        fb.state = "majority_hot"
    elif w["cold"] / total >= MAJORITY:
        fb.state = "majority_cold"
    elif min(w["hot"], w["cold"]) / total >= 0.3:
        fb.state = "split"
    elif w["ok"] / total >= MAJORITY:
        fb.state = "comfortable"
    else:
        fb.state = "mixed"
    return fb


def warm_limit(running_mean):
    """Upper setpoint: adaptive-comfort neutral plus band, never above 27. The band is a warm limit only, because votes
    may ask for cooler than an outdoor-based model expects."""
    return min(SP_MAX, max(SP_MIN + 1, math.floor(2 * (IMAC_SLOPE * running_mean + IMAC_INTERCEPT + IMAC_HALF_BAND)) / 2))


def best_target(belief, room, rh, tout, hi, headcount, tariff, use_votes=True):
    """Cheapest setpoint and fan state that is predicted to be at least as comfortable as 24 C without a fan."""
    ua = 0.16 * room.n_ac + 0.33 * 0.5 * room.volume / 1000
    floor = belief.comfort(feels_like(REFERENCE_SP, rh, False))
    best = None
    for i in range(int((hi - SP_MIN) / SP_STEP) + 1):
        sp = SP_MIN + i * SP_STEP
        for fan in (False, True):
            c = belief.comfort(feels_like(sp, rh, fan))
            if c < floor - 1e-9:
                continue
            kw = max(0.0, ua * (tout - sp)) / cop(tout) + FAN_KW * fan
            cost = kw * tariff + DISCOMFORT_PRICE * headcount * (1 - c)
            if best is None or cost < best[0] - 1e-9:
                best = (cost, sp, fan)
    return best[1], best[2]


def confidence(belief, reading):
    if reading.occupied is None or reading.age_min > 15:
        return "low"
    return "high" if belief.sd < 0.6 else "medium" if belief.sd < 1.0 else "low"


def record_votes(ctrl, k, votes, reading, phone=False):
    """Store votes and update the belief. Lighting votes never touch temperature."""
    for kind, n in votes.items():
        if n:
            ctrl.log.append((k, kind, n, phone))
    ctrl.log = ctrl.log[-60:]
    if votes.get("dark"):
        ctrl.dark_until = k + 12
    ctrl.belief.learn(votes, feels_like(reading.temp, reading.rh, ctrl.fan))


def decide(room, ctrl, reading, k, weather, hour, tariff=9.0, use_votes=True, headcount=None, hold=False):
    """One 5-minute control step for one room. Changes `ctrl`; returns a Decision.
    hold=True (during a grid event) pauses ordinary fine-tuning, so only votes, vacancy and safety move the room."""
    n = headcount or room.people
    fb = read_feedback(ctrl, k, n) if use_votes else Feedback()
    alerts = []
    if reading.co2 > CO2_LIMIT:
        alerts.append(f"CO2 {reading.co2:.0f} ppm: open a door or window")
    if any(kind == "glare" and k - kk <= 6 for kk, kind, *_ in ctrl.log):
        alerts.append("Glare reported: adjust the blinds")

    def out(action, reason, basis):
        t = feels_like(action.setpoint, reading.rh, action.fan)
        m, s = ctrl.belief.comfort_range(t)
        return Decision(action, reason, basis, alerts, fb, m, s, confidence(ctrl.belief, reading))

    occupied = reading.occupied
    lights = occupied is not False and (reading.lux < DAYLIGHT_LUX or k <= ctrl.dark_until)
    if room.protected:
        return out(Action(True, 22.0, False, lights), "Protected room: medicines stay at 22°C", "protected")
    if ctrl.override is not None and k < ctrl.override_until:
        return out(Action(True, ctrl.override, ctrl.fan and bool(occupied), lights), f"Set by hand to {ctrl.override:g}°C", "manual")
    ctrl.override = None

    if occupied is None or reading.age_min > 15:
        ctrl.vacant = 0
        ctrl.setpoint, ctrl.fan = REFERENCE_SP, False
        return out(Action(True, REFERENCE_SP, False, True), "Sensor not reporting: safe 24°C until it returns", "sensors")
    ctrl.vacant = 0 if occupied else ctrl.vacant + 1
    if ctrl.vacant >= VACANT_STEPS:
        ctrl.fan, ctrl.nudge = False, 0.0
        return out(Action(False, ctrl.setpoint, False, False), "Empty for 30 minutes: AC, fan and lights off", "vacant")

    hi = warm_limit(weather.running_mean)
    if reading.rh > RH_LIMIT:
        alerts.append(f"Humidity {reading.rh:.0f}%: counted as feeling warmer")
    if k >= ctrl.nudge_until:
        ctrl.nudge, ctrl.fan_wish = 0.0, None
    target, fan = best_target(ctrl.belief, room, reading.rh, weather.temp(hour), hi, n, tariff)
    reason, basis = "", "belief"

    newest = max((kk for kk, kind, *_ in ctrl.log if kind in ("hot", "ok", "cold")), default=-1)
    if fb.state in ("majority_hot", "majority_cold") and newest > ctrl.acted_vote:
        way = -1 if fb.state == "majority_hot" else 1
        wait = REVERSE_COOLDOWN if way == -ctrl.moved_dir else MOVE_COOLDOWN
        word = "too hot" if way < 0 else "too cold"
        if k - ctrl.moved_at < wait and k - ctrl.fan_at < wait:
            reason, basis = f"Most say {word}. Letting the last change settle first", "votes"
        else:
            ctrl.acted_vote = newest
            if ctrl.fan != (way < 0) and k - ctrl.fan_at >= MOVE_COOLDOWN:
                ctrl.fan_wish = way < 0
                target = ctrl.setpoint
                ctrl.nudge = 0.0
                reason = f"Most say {word}: fan {'on' if way < 0 else 'off'} first"
            else:
                ctrl.nudge = max(-NUDGE_MAX, min(NUDGE_MAX, ctrl.nudge + 0.5 * way))
                target = ctrl.setpoint + 0.5 * way
                reason = f"Most say {word}: 0.5°C {'cooler' if way < 0 else 'warmer'}"
            ctrl.nudge_until, basis = k + NUDGE_STEPS, "votes"
            ctrl.moved_at = min(ctrl.moved_at, k - MOVE_COOLDOWN)
    elif fb.state == "split":
        target, fan, basis = ctrl.setpoint, ctrl.fan, "votes"
        reason = "People disagree: holding steady. Offer seats nearer or further from the AC"
    if hold and basis != "votes":
        target, fan = ctrl.setpoint, ctrl.fan
    elif not reason and ctrl.nudge:
        target += ctrl.nudge
    if ctrl.fan_wish is not None:
        fan = ctrl.fan_wish
    target = max(SP_MIN, min(hi, target))

    if fan != ctrl.fan and k - ctrl.fan_at >= (0 if ctrl.fan_wish is not None else FAN_DWELL):
        ctrl.fan, ctrl.fan_at = fan, k
        reason = reason or f"Fan {'on: it feels cooler for less power' if fan else 'off: not needed'}"
    gap = target - ctrl.setpoint
    if abs(gap) >= SP_STEP - 1e-9:
        way = 1 if gap > 0 else -1
        wait = REVERSE_COOLDOWN if way == -ctrl.moved_dir and not reason else MOVE_COOLDOWN
        if k - ctrl.moved_at >= wait:
            ctrl.setpoint += SP_STEP * way
            ctrl.moved_at, ctrl.moved_dir = k, way
            reason = reason or (f"Moving to {target:g}°C, the cheapest setting predicted to be as comfortable as 24°C")
    ctrl.setpoint = max(SP_MIN, min(hi, ctrl.setpoint))
    if not reason:
        reason = {"sparse": "Vote noted. Not enough voices yet to change the room",
                  "comfortable": "People say it is comfortable: holding",
                  "mixed": "No clear majority: holding"}.get(fb.state) or (
            "Holding the cheapest setting predicted to be as comfortable as 24°C" if ctrl.belief.votes >= 3
            else "Little feedback so far: staying close to a 24°C feel. Votes welcome")
    return out(Action(True, ctrl.setpoint, ctrl.fan, lights), reason, basis)
