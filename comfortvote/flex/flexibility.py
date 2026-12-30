"""How much power can this clinic give up, for how long, and what will people feel?

Forecast: the same 1R1C room model, with datasheet values (the simulated building differs by up to ~15% per room).
Choice: each room has a menu of setpoint staircases. Rooms are improved one at a time, then two at a time, until no such
change lowers the total cost (local search: a good plan, not a proven global optimum; tests compare it with full search). It is solved again
every 5 minutes with fresh readings (receding horizon), so a complaint, a hot room or a forecast error changes the plan.
Limits that can never be traded away: protected rooms, 27 C, manual holds, missing sensors, no opt-in, comfort floor, drift.
"""
import math
from dataclasses import dataclass, field

from . import comfort
from .plant import (AC_CAPACITY, AC_TAU, BASE_ACH, C_PER_AC, DT, FAN_KW, ROOMS, UA_PER_AC, VENT_ACH, cop, solar_gain)

MAX_DROP = 0.15                         # predicted comfort may fall by at most 15 points in any room during an event
OFFSETS = (0.5, 1.0, 1.5, 2.0)          # setpoint moves offered per room
DRIFT = ((3, 1.1), (6, 1.7), (12, 2.2), (24, 2.8))      # C allowed within 15, 30, 60, 120 min (ASHRAE 55 style limits)
DELIVERY = 0.95                         # a promise must be covered at least this well by the forecast
COST_COMFORT, COST_REBOUND, COST_SWITCH, COST_UNMET, COST_OVER = 12.0, 9.0, 0.4, 200.0, 4.0    # Rs per person-hour, kWh, move, kWh, kWh
def margin(steps):
    """Promise less than the forecast says, and less still for longer events: 85% at 15 min, 80% at 30, 70% at 60."""
    return 0.9 - 0.2 * steps * DT
RECOVERY_STEPS = 12


class Horizon:
    """Weather, sun and people for one room over the next steps, worked out once and reused for every candidate plan."""

    def __init__(self, room, steps, hour, weather, people, lights, rotate=0.0, wear=1.0, eff=1.0, vent=False):
        self.ua = UA_PER_AC * room.n_ac + 0.33 * (VENT_ACH if vent else BASE_ACH) * room.volume / 1000
        c = C_PER_AC * room.n_ac
        self.decay, self.cap = math.exp(-DT * self.ua / c), AC_CAPACITY * room.n_ac
        self.eq, self.per_kw = [], []
        for i in range(steps):
            h = hour + (i + 0.5) * DT
            tout = weather.temp(h)
            gains = 0.1 * people + (room.light_kw if lights else 0) + 0.15 + solar_gain(room, weather, h, rotate)
            self.eq.append(tout + gains / self.ua)
            self.per_kw.append(wear / (cop(tout) * eff))

    def run(self, temp, setpoints, fan, start=0):
        kws, temps, extra = [], [], FAN_KW if fan else 0
        decay, k = self.decay, self.ua / (1 - self.decay)
        for i, sp in enumerate(setpoints, start):
            free = self.eq[i] + (temp - self.eq[i]) * decay
            q = 0.0
            if sp is not None and free > sp:
                q = min(self.cap, max(0.0, (free - sp - max(0.0, temp - sp) * PULL) * k))
            temp = free - q / k
            kws.append(q * self.per_kw[i] + extra)
            temps.append(temp)
        return kws, temps


PULL = math.exp(-DT / AC_TAU)


def forecast(room, temp, rh, setpoints, hour, weather, people, lights, fan, rotate=0.0, wear=1.0, eff=1.0, vent=False):
    """Predicted (kW, temperature) per 5-minute step for a list of setpoints. None in the list = AC off."""
    return Horizon(room, len(setpoints), hour, weather, people, lights, rotate, wear, eff, vent).run(temp, setpoints, fan)


def staircases(steps):
    """Every offered shape: wait, then climb to a final offset, at once or half a degree at a time.
    Waiting matters: a room that coasts gives power for only 10-20 minutes, so rooms have to take turns."""
    out = set()
    waits = range(0, steps, 1 if steps <= 6 else 2)
    for top in OFFSETS:
        for wait in waits:
            for gap in (0, 1, 2, 3, 6):
                out.add(tuple(0.0 if i < wait else top if not gap else min(top, 0.5 * (1 + (i - wait) // gap)) for i in range(steps)))
    return sorted(out)


@dataclass
class RoomPlan:
    """One way to run one room through the event."""
    offset: float                       # largest move in the plan
    setpoints: list
    kw: list
    temps: list
    shed: list
    comfort: float                      # lowest predicted comfort in the window, 0..1
    drop: float
    cost: float
    rebound_kwh: float


@dataclass
class RoomOffer:
    room_id: str
    included: bool
    reason: str
    base_kw: float
    plans: list = field(default_factory=list)
    holding: bool = False               # already moved in this event: it may hold or climb, not drop back and waste the coast


def eligibility(room, view):
    """Hard exclusions. `view` is the session's live record of the room."""
    if room.protected:
        return "Protected: medicines must stay at 22°C"
    if not view["opt_in"]:
        return "Not opted in to grid events"
    if view["override"]:
        return "Set by hand: manual control wins"
    if view["occupied"] is None:
        return "Sensor not reporting: no promise without data"
    if not view["ac"]:
        return "AC already off: nothing left to reduce"
    if view["event_temp"] is None and view["temp"] > view["setpoint"] + 1.0:
        return "Still cooling down: not comfortable yet, so nothing to give"
    if view["released"]:
        return "Released: someone here said too hot during this event"
    return ""


def room_offer(room, view, steps, weather, hour, rotate, eff, base_sp=None, base_temp=None):
    """All allowed plans for one room over `steps` five-minute steps."""
    why = eligibility(room, view)
    sp0 = base_sp if base_sp is not None else view["setpoint"]
    hz = Horizon(room, steps + RECOVERY_STEPS, hour, weather, view["people"], view["lights"], rotate, view["wear"], eff, view["vent"])
    start_temp = view["temp"] if base_temp is None else base_temp
    base, _ = hz.run(start_temp, [sp0 if view["ac"] else None] * steps, view["base_fan"])
    offer = RoomOffer(room.id, not why, why, base[0])
    if why:
        return offer
    belief, rh = view["belief"], view["rh"]
    normal = belief.comfort(comfort.feels_like(sp0, rh, view["base_fan"]))
    now = round((view["setpoint"] - sp0) * 2) / 2
    origin = view["event_temp"] if view["event_temp"] is not None else view["temp"]
    done = view["event_steps"]
    limit = [min((lim for n, lim in DRIFT if i + done < n), default=DRIFT[-1][1]) + 0.05 for i in range(steps)]
    after, _ = hz.run(sp0, [sp0] * RECOVERY_STEPS, view["base_fan"], steps)
    fan = True                                                  # moving air first, so warmer air is easier to accept
    offer.holding = now > 0
    for shape in sorted({tuple(max(now, o) for o in shape) for shape in staircases(steps)} | ({(now,) * steps} if now else set())):
        if sp0 + shape[-1] > comfort.SP_MAX + 1e-9:
            continue
        sps = [sp0 + o for o in shape]
        kw, temps = hz.run(view["temp"], sps, fan)
        if any(t - origin > lim for t, lim in zip(temps, limit)):
            continue
        fine = [belief.comfort(comfort.feels_like(t, rh, fan)) for t in temps]
        low = min(fine)
        if normal - low > MAX_DROP:
            continue
        back = [max(sp0, sps[-1] - 0.5 * (1 + i // 2)) for i in range(RECOVERY_STEPS)]
        rk, _ = hz.run(temps[-1], back, view["base_fan"], steps)
        rebound = max(0.0, (sum(rk) - sum(after)) * DT)
        lost = sum(max(0.0, normal - c) for c in fine) * DT * view["people"]
        cost = COST_COMFORT * lost + COST_REBOUND * rebound + COST_SWITCH * (shape[0] != now)
        offer.plans.append(RoomPlan(shape[-1], sps, kw, temps, [b - x for b, x in zip(base, kw)], low, normal - low, cost, rebound))
    if not offer.plans:
        offer.included, offer.reason = False, "Any change would break the comfort or drift limit"
    else:
        offer.reason = "Can ease off within comfort limits"
    return offer


def _covered(shed, target):
    """Share of the requested energy covered. Extra shed in one step cannot pay for a miss in another."""
    return sum(min(target, max(0.0, s)) for s in shed) / (target * len(shed)) if target > 0 else 1.0


def _price(shed, cost, target):
    return cost + COST_UNMET * DT * sum(max(0.0, target - s) for s in shed) + COST_OVER * DT * sum(max(0.0, s - target) for s in shed)


def _improve_pair(menus, pick, target):
    """Escape a dead end by changing two rooms at once. Changes `pick` and returns True if that helps."""
    used = [p for p in pick if p]
    steps = len(next((p.shed for m in menus for p in m if p), []))
    total, cost = [sum(p.shed[i] for p in used) for i in range(steps)], sum(p.cost for p in used)
    price, found = _price(total, cost, target) - 1e-6, None
    unmet, over = COST_UNMET * DT, COST_OVER * DT
    for i in range(len(menus)):
        for j in range(i + 1, len(menus)):
            gone = [p for p in (pick[i], pick[j]) if p]
            rest = [t - sum(p.shed[n] for p in gone) - target for n, t in enumerate(total)]
            left = cost - sum(p.cost for p in gone)
            for p in menus[i]:
                a, c = ([x + y for x, y in zip(rest, p.shed)], left + p.cost) if p else (rest, left)
                if c >= price:
                    continue
                for q in menus[j]:
                    v = c + q.cost if q else c
                    if v >= price:
                        continue
                    for x, y in zip(a, q.shed) if q else ((x, 0) for x in a):
                        d = x + y
                        v += d * over if d > 0 else -d * unmet
                    if v < price:
                        price, found = v, (i, j, p, q)
    if found:
        i, j, pick[i], pick[j] = found
    return bool(found)


def solve(offers, target, steps, start=None, thorough=False):
    """Cheapest plan found that meets `target` kW, or the closest one to it. See the module note on the method."""
    active = [o for o in offers if o.included]
    menus = [o.plans if o.holding else [None] + o.plans for o in active]
    zero = [0.0] * steps
    best, tried = None, 0
    orders = [list(range(len(active))), list(range(len(active)))[::-1]]
    for order in orders:
        pick = list(start) if start and len(start) == len(active) else [m[0] for m in menus]
        total = [sum(col) for col in zip(zero, *[p.shed for p in pick if p])]
        cost = sum(p.cost for p in pick if p)
        price = _price(total, cost, target)
        for _ in range(6):
            before = price
            for i in order:
                was = pick[i]
                rest = [a - b for a, b in zip(total, was.shed)] if was else total
                rest_cost = cost - (was.cost if was else 0)
                for p in menus[i]:
                    tried += 1
                    t = [a + b for a, b in zip(rest, p.shed)] if p else rest
                    c = rest_cost + (p.cost if p else 0)
                    v = _price(t, c, target)
                    if v < price - 1e-9:
                        price, pick[i], total, cost = v, p, t, c
            if before - price < 1e-6 and not (thorough and _improve_pair(menus, pick, target)):
                break
            if before - price < 1e-6:                           # a pair of rooms was changed together: carry on from there
                total = [sum(col) for col in zip(zero, *[p.shed for p in pick if p])]
                cost = sum(p.cost for p in pick if p)
                price = _price(total, cost, target)
        if best is None or price < best[0]:
            best = (price, total, list(pick))
    price, shed, pick = best
    return dict(shed=shed, cost=price, met=_covered(shed, target) >= DELIVERY - 1e-9, pick=pick, tried=tried,
                plans={o.room_id: p for o, p in zip(active, pick) if p})


def most(offers, steps):
    """Largest constant reduction the building can promise for this long, after a safety margin."""
    ceiling = sum(max((sum(p.shed) / steps for p in o.plans), default=0) for o in offers if o.included) / DELIVERY
    lo, hi, plan = 0.0, ceiling, None
    for _ in range(7):
        mid = (lo + hi) / 2
        if mid < 0.05:
            break
        s = solve(offers, mid, steps, plan["pick"] if plan else None)
        if s["met"]:
            lo, plan = mid, s
        else:
            hi = mid
    return dict(kw=lo * margin(steps), plans=plan["plans"] if plan else {}, shed=plan["shed"] if plan else [0.0] * steps)


def curve(make_offers, minutes=(15, 30, 45, 60)):
    """Flexibility against duration. `make_offers(steps)` builds the room offers for that horizon."""
    out = []
    for m in minutes:
        steps = m // 5
        offers = make_offers(steps)
        b = most(offers, steps)
        lows = [p.comfort for p in b["plans"].values()]
        out.append(dict(minutes=m, kw=round(b["kw"], 2), comfort=round(100 * min(lows)) if lows else None,
                        rebound_kwh=round(sum(p.rebound_kwh for p in b["plans"].values()), 2), rooms=len(b["plans"]),
                        excluded=sum(not o.included for o in offers)))
    return out


ROOM_BY_ID = {r.id: r for r in ROOMS}
