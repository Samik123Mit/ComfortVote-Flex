"""FROZEN COPY of the original engine, kept only so the validation can compare against it (strategies E and F).
Known defect, kept on purpose: "hot" is tested before "cold", so 1 hot + 3 cold votes switch the fan ON.
Do not use for control. See engine.py and flex/comfort.py.

Original description: ComfortVote comfort engine: turns sensor readings + occupant votes into AC / fan / light actions.

Runs on the edge gateway once per control tick (15 min). Pure Python, no network, so a room
stays controlled when the internet drops.
"""
import math
from dataclasses import dataclass, field

SAFETY_MIN, SAFETY_MAX = 23.0, 27.0   # hard setpoint limits for non-exempt rooms
STEP = 0.5                            # setpoint change per tick
ACCEPT_SHARE = 0.80                   # hold the warmest setpoint >= 80% of votes accept
CO2_LIMIT = 1000                      # ppm, fresh-air prompt
RH_LIMIT = 65                         # %, humidity-first mode
FAN_FROM = 25.0                       # run the ceiling fan at/above this setpoint
VACANT_TICKS = 2                      # 30 min of confirmed vacancy before switching off
CEILING_RELAX_TICKS = 32              # 8 h without "too hot" lets the engine try warmer again
DAYLIGHT_LUX = 300                    # lights stay off when daylight is above this
# IMAC mixed-mode (Manu et al., CEPT 2016): neutral = 0.28 * 30-day running mean outdoor + 17.87.
# shortcut: +/-2.4 K band is our reading of the 90% acceptability range; verify against the paper.
IMAC_SLOPE, IMAC_INTERCEPT, IMAC_HALF_BAND = 0.28, 17.87, 2.4


def imac_band(t_running_mean):
    """Allowed setpoint band: IMAC comfort band intersected with the safety limits."""
    neutral = IMAC_SLOPE * t_running_mean + IMAC_INTERCEPT
    # rounded inward to the 0.5°C steps a split-AC IR remote can actually set
    lo, hi = math.ceil(2 * (neutral - IMAC_HALF_BAND)) / 2, math.floor(2 * (neutral + IMAC_HALF_BAND)) / 2
    return max(SAFETY_MIN, lo), min(SAFETY_MAX, hi)


@dataclass
class RoomConfig:
    id: str
    name: str
    exempt: bool = False            # pharmacy / server room: fixed setpoint, never switched off
    exempt_setpoint: float = 22.0


@dataclass
class Reading:
    temp: float
    rh: float
    co2: float
    lux: float                      # daylight at the sensor
    occupied: bool


@dataclass
class RoomControl:
    """Per-room state the engine keeps between ticks."""
    setpoint: float = 24.0
    ceiling: float = SAFETY_MAX     # warmest setpoint occupants have accepted so far
    ticks_since_hot: int = 0
    vacant_ticks: int = 0
    fan_on: bool = False
    fan_off_ticks: int = 0          # fan kept off after "too cold" votes
    dark_ticks: int = 0             # "too dark" vote forces lights on for a while
    override_setpoint: float | None = None
    override_ticks: int = 0


@dataclass
class Decision:
    setpoint: float
    ac_on: bool
    fan_on: bool
    lights_on: bool
    reason: str
    alerts: list = field(default_factory=list)


def decide(cfg, ctrl, r, votes, t_running_mean, grid="normal"):
    """One control tick. `votes` = counts of hot/ok/cold/dark/glare from occupied, de-duplicated phones.
    `grid` is 'normal', 'precool' (before a tariff peak / DR event) or 'peak' (DR event running).
    Mutates `ctrl` and returns the Decision to send to the IR blaster, fan switch and lights."""
    alerts = []
    if r.co2 > CO2_LIMIT:
        alerts.append(f"CO2 {r.co2:.0f} ppm: open a window or door for fresh air")
    if votes.get("glare"):
        alerts.append("Glare reported: adjust blinds")
    if votes.get("dark"):
        ctrl.dark_ticks = 4
    lights = r.occupied and (r.lux < DAYLIGHT_LUX or ctrl.dark_ticks > 0)
    ctrl.dark_ticks = max(0, ctrl.dark_ticks - 1)

    # Manual override always wins (remote control / wall button), for its duration.
    if ctrl.override_ticks > 0 and ctrl.override_setpoint is not None:
        ctrl.override_ticks -= 1
        return Decision(ctrl.override_setpoint, True, ctrl.fan_on and r.occupied, lights,
                        "Manual override", alerts)

    if cfg.exempt:
        return Decision(cfg.exempt_setpoint, True, False, lights, "Exempt room: fixed temperature", alerts)

    ctrl.vacant_ticks = 0 if r.occupied else ctrl.vacant_ticks + 1
    if ctrl.vacant_ticks >= VACANT_TICKS:
        ctrl.fan_on = False
        return Decision(ctrl.setpoint, False, False, False, "Room empty: AC, fan and lights off", alerts)

    lo, hi = imac_band(t_running_mean)
    hot, ok, cold = votes.get("hot", 0), votes.get("ok", 0), votes.get("cold", 0)
    total = hot + ok + cold
    ctrl.ticks_since_hot = 0 if hot else ctrl.ticks_since_hot + 1
    if ctrl.ticks_since_hot >= CEILING_RELAX_TICKS and ctrl.ceiling < hi:
        ctrl.ceiling = min(hi, ctrl.ceiling + STEP)
        ctrl.ticks_since_hot = 0

    ctrl.fan_off_ticks = max(0, ctrl.fan_off_ticks - 1)
    complaint = round(1 - ACCEPT_SHARE, 6)  # float: 1 - 0.8 < 0.2                  # >20% of votes unhappy = act
    if total and hot / total > complaint:
        ctrl.fan_off_ticks = 0
        if not ctrl.fan_on:
            ctrl.fan_on = True
            ctrl.ceiling = max(lo, ctrl.setpoint)      # hold here; the fan should fix it
            reason = "Too hot votes: fan first"
        else:
            ctrl.setpoint -= STEP
            ctrl.ceiling = max(lo, ctrl.setpoint)      # the warmer setpoint was rejected
            reason = f"Too hot votes: {STEP}°C cooler"
    elif total and cold / total > complaint and ctrl.fan_on:
        ctrl.fan_on, ctrl.fan_off_ticks = False, 8     # draught first, then temperature
        reason = "Too cold votes: fan off first"
    elif total and (cold / total > complaint or ok / total >= ACCEPT_SHARE) or not total:
        # Cold votes, a clear OK majority, or silence while occupancy is confirmed (weak acceptance):
        # try half a degree warmer, but never past what occupants have accepted.
        if ctrl.setpoint + STEP <= min(hi, ctrl.ceiling):
            ctrl.setpoint += STEP
            reason = ("Too cold votes" if cold and cold / total > complaint else
                      "Occupants OK" if total else "No complaints") + f": {STEP}°C warmer"
        else:
            reason = "Keeping the warmest setting people accept"
    else:
        reason = "Mixed votes: no change"

    if r.rh > RH_LIMIT:
        ctrl.setpoint -= STEP
        alerts.append(f"RH {r.rh:.0f}%: humidity first, {STEP}°C cooler")
    ctrl.setpoint = min(max(ctrl.setpoint, lo), hi)
    if ctrl.setpoint >= FAN_FROM and not ctrl.fan_off_ticks:
        ctrl.fan_on = True

    out = ctrl.setpoint
    if grid == "peak":
        out = min(hi, out + 1.0)
    elif grid == "precool":
        out = max(lo, out - STEP)
    if out != ctrl.setpoint:
        reason += f". {'Peak demand' if grid == 'peak' else 'Cooling ahead of the peak'}: {out - ctrl.setpoint:+.1f}°C"
    return Decision(out, True, ctrl.fan_on, lights, reason, alerts)


def ac_health_alert(daily_index):
    """AC health from metered data. `daily_index` = AC kWh per cooling degree-hour, one value per day.
    A dirty filter or low refrigerant shows up as more kWh for the same cooling job."""
    if len(daily_index) < 6:
        return None
    first, last = sum(daily_index[:3]) / 3, sum(daily_index[-3:]) / 3
    rise = last / first - 1 if first else 0
    return f"AC using {rise:.0%} more energy for the same cooling: clean filter / service" if rise > 0.15 else None
