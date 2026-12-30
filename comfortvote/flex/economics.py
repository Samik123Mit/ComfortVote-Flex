"""Retrofit calculator. Simple, visible arithmetic. Demand-response income is left out on purpose.

SIMULATED: load per ton comes from the simulated reference clinic at a fixed 22 C (15,823 kWh a year for 12 tons over
2,080 hours). ASSUMED: every price below. Nothing here is a measured result or a quotation.
"""
KWH_PER_TON_HOUR = 15823 / (12 * 2080)
OTHER_KWH_PER_ROOM_HOUR = (4638 + 3000) / (6 * 2080)

DEFAULTS = dict(rooms=6, ac_count=8, ac_tons=1.5, hours=10, days=208, tariff=9.0, hardware=48200, install=6000,
                maintenance=2000, subscription=600, savings_pct=16.0, life=7)
LIMITS = dict(rooms=(1, 2000), ac_count=(1, 5000), ac_tons=(0.5, 20), hours=(1, 24), days=(30, 365), tariff=(1, 30), hardware=(0, 1e9),
              install=(0, 1e9), maintenance=(0, 1e8), subscription=(0, 1e7), savings_pct=(0, 60), life=(1, 20))


def calculate(given=None):
    from .session import number
    x = DEFAULTS | {k: number(v, *LIMITS[k], k) for k, v in (given or {}).items() if k in LIMITS}
    hours = x["hours"] * x["days"]
    kwh = x["ac_count"] * x["ac_tons"] * KWH_PER_TON_HOUR * hours + x["rooms"] * OTHER_KWH_PER_ROOM_HOUR * hours
    running = x["maintenance"] + 12 * x["subscription"]
    invest = x["hardware"] + x["install"]

    def net(tariff, pct):
        return kwh * pct / 100 * tariff - running

    def payback(n):
        return round(12 * invest / n, 1) if n > 0 else None
    n = net(x["tariff"], x["savings_pct"])
    tariffs = [round(x["tariff"] * f, 1) for f in (0.7, 1.0, 1.3)]
    savings = [round(x["savings_pct"] * f, 1) for f in (0.5, 0.75, 1.0, 1.25)]
    return dict(inputs=x, baseline_kwh=round(kwh), saved_kwh=round(kwh * x["savings_pct"] / 100), investment=round(invest),
                gross=round(kwh * x["savings_pct"] / 100 * x["tariff"]), running=round(running), net=round(n), payback_months=payback(n),
                cash=[round(-invest + n * y) for y in range(6)], lifetime=round(-invest + n * x["life"]),
                sensitivity=dict(tariffs=tariffs, savings=savings, months=[[payback(net(t, s)) for t in tariffs] for s in savings]))
