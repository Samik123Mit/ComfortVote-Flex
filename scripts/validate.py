"""Paired validation of ComfortVote Flex. Writes docs/validation.{json,md} and docs/validation_runs.csv.

    python scripts/validate.py              # 30 seeds, about 15 minutes on 2 cores
    python scripts/validate.py --events     # redo only the grid events and keep the stored seasons
    python scripts/validate.py --quick      # 6 seeds, short months, for a sanity check (writes to a temp folder)

Tuning used seeds 100-129 only. The seeds reported here (7-36) were not used to choose any constant.
"""
import csv
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comfortvote.flex.climate import CITIES  # noqa: E402
from comfortvote.flex.plant import AREA_M2, TARIFF  # noqa: E402
from comfortvote.flex.session import FlexSession  # noqa: E402
from comfortvote.flex.strategies import NAMES, run  # noqa: E402

MARGIN = 2.0        # points of comfort Flex may lose against fixed 24 C and still pass
T95 = {5: 2.571, 9: 2.262, 29: 2.045}


def season(job):
    return job, run(**dict(job))


def grid(job):
    seed, month, kw, minutes = job
    s = FlexSession("normal", seed)
    s.load("normal", dict(month=month), 15.0)
    s.request(kw, minutes)
    if s.event["offer_kw"] <= 0.05:
        return dict(seed=seed, month=month, asked=kw, minutes=minutes, promised=0)
    s.accept()
    while s.event["phase"] != "done":
        s.step()
    return dict(seed=seed, month=month) | s.event["report"]


def ci(xs):
    m, n = mean(xs), len(xs)
    h = T95.get(n - 1, 2.1) * stdev(xs) / n ** 0.5
    return [round(m, 2), round(m - h, 2), round(m + h, 2)]


def summarise(dr):
    events = []
    for kw, m in ((2, 15), (3, 30), (3, 60)):
        g = [x for x in dr if x["asked"] == kw and x["minutes"] == m]
        ok = [x for x in g if x["promised"] > 0]
        events.append(dict(asked=kw, minutes=m, events=len(g), full=sum(x["promised"] >= kw - 0.01 for x in ok), none=len(g) - len(ok)) |
                      {f: ci([x[f] for x in ok]) for f in ("promised", "delivered", "covered", "shed_kwh", "rebound_kwh", "rebound_peak", "truth", "truth_cf")} |
                      dict(worst=min(x["covered"] for x in ok)))
    return events


def write(out, data):
    (out / "validation.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    voting, test = data["voting"], data["comfort_test"]["difference"]
    r = lambda v, u="": f"{v[0]:.1f}{u} ({v[1]:.1f} to {v[2]:.1f})"
    L = ["# Validation results", "", f"Simulation, not field data. {data['seeds']} paired seeds. Every strategy faces the same people, building and weather. "
         f"8 cooling months x {data['days_per_month']} days. Brackets are 95% confidence intervals across seeds: they cover luck in the simulation, not errors in the model itself.", "",
         "| | Strategy | kWh a season | EUI | Saved vs 22°C | Saved vs 24°C | Comfortable time | Discomfort degree-hours | Good air | Peak kW | Switches a day |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, t in data['strategies'].items():
        L.append(f"| {k} | {t['name']} | {t['kwh'][0]:,.0f} | {t['eui']} | {r(t['saved_vs_22'], '%')} | {r(t['saved_vs_24'], '%')} | {r(t['comfort'], '%')} | "
                 f"{t['discomfort_dh'][0]:,.0f} | {t['good_air'][0]:.0f}% | {t['peak_kw'][0]:.1f} | {t['switches_per_day']} |")
    L += ["", "## Comfort-preservation test", "", f"Rule set in advance: Flex passes if the lower end of the 95% interval of (Flex minus fixed 24°C) is no worse than -{MARGIN:g} points.",
          "", f"Result: {r(test, ' points')}. **{'Pass' if test[1] >= -MARGIN else 'Fail'}.**", "", "## What voting adds, apart from automation", "",
          "| Comparison | Comfort | Energy, share of the 22°C baseline |", "|---|---|---|",
          f"| Flex with votes minus Flex without | {r(voting['flex_comfort'], ' points')} | {r(voting['flex_energy'], ' points')} |",
          f"| Original with votes minus original without | {r(voting['old_comfort'], ' points')} | {r(voting['old_energy'], ' points')} |",
          f"| Flex minus original ComfortVote | {r(voting['flex_vs_original_comfort'], ' points')} | {r(voting['flex_vs_original_energy'], ' points')} |",
          "", f"## Climates ({data['side_seeds']} seeds, {data['side_days']} days a month)", "", "| City | Zone | Saved vs 22°C | Saved vs 24°C | Comfort: 24°C → Flex | Difference |", "|---|---|---|---|---|---|"]
    for c in data['cities'].values():
        L.append(f"| {c['name']} | {c['zone']} | {r(c['saved_vs_22'], '%')} | {r(c['saved_vs_24'], '%')} | {c['comfort']['B'][0]:.0f}% → {c['comfort']['G'][0]:.0f}% | {r(c['comfort_vs_24'], ' points')} |")
    L += ["", "## How many people must vote", "", "| Voting rate | Votes a day, whole clinic | Comfort | Saved vs 22°C |", "|---|---|---|---|"]
    L += [f"| {p['rate']:g}x | {p['votes_per_day']} | {r(p['comfort'], '%')} | {r(p['saved_vs_22'], '%')} |" for p in data['participation']]
    L += ["", "## Grid events (simulated requests at 15:00 in May and June)", "",
          "| Request | Met in full | Promised kW | Delivered kW, average | Promise covered | Worst case | Shed kWh | Rebound kWh in the next hour | Comfort: event / no event |", "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {e['asked']} kW, {e['minutes']} min | {e['full']} of {e['events']} | {r(e['promised'])} | {r(e['delivered'])} | {r(e['covered'], '%')} | {e['worst']}% | {e['shed_kwh'][0]:.2f} | {e['rebound_kwh'][0]:.2f} | {e['truth'][0]:.0f}% / {e['truth_cf'][0]:.0f}% |" for e in data['events']]
    (out / "validation.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("\nWritten to", out)


def main():
    quick = "--quick" in sys.argv
    out = Path(tempfile.mkdtemp()) if quick else ROOT / "docs"
    seeds, days = (range(7, 13), 4) if quick else (range(7, 37), 26)
    side, side_days = (range(7, 13), 3) if quick else (range(7, 17), 10)

    def job(**k):
        return tuple(sorted(k.items()))
    main_jobs = [job(key=k, seed=s, days_per_month=days) for k in NAMES for s in seeds]
    city_jobs = [job(key=k, seed=s, city=c, days_per_month=side_days) for c in CITIES for k in "ABFG" for s in side]
    part_jobs = [job(key="G", seed=s, participation=p, days_per_month=side_days) for p in (0.0, 0.25, 0.5, 1.0, 2.0) for s in side]
    dr_jobs = [(s, 4 + s % 2, kw, m) for kw, m in ((2, 15), (3, 30), (3, 60)) for s in seeds]
    if "--events" in sys.argv:
        with ProcessPoolExecutor(os.cpu_count() or 2) as pool:
            dr = list(pool.map(grid, dr_jobs, chunksize=4))
        data = json.loads((out / "validation.json").read_text(encoding="utf-8"))
        data["events"] = summarise(dr)
        return write(out, data)
    with ProcessPoolExecutor(os.cpu_count() or 2) as pool:
        res = dict(pool.map(season, dict.fromkeys(main_jobs + city_jobs + part_jobs), chunksize=2))
        dr = list(pool.map(grid, dr_jobs, chunksize=4))

    table, runs = {}, {k: [res[job(key=k, seed=s, days_per_month=days)] for s in seeds] for k in NAMES}
    full = 26 / days
    for k in NAMES:
        r, a, b = runs[k], runs["A"], runs["B"]
        table[k] = dict(name=NAMES[k], kwh=ci([x["total_kwh"] * full for x in r]), eui=round(mean(x["total_kwh"] for x in r) * full / AREA_M2, 1),
                        saved_vs_22=ci([100 * (1 - x["total_kwh"] / y["total_kwh"]) for x, y in zip(r, a)]),
                        saved_vs_24=ci([100 * (1 - x["total_kwh"] / y["total_kwh"]) for x, y in zip(r, b)]),
                        comfort=ci([x["comfort_pct"] for x in r]), discomfort_dh=ci([x["discomfort_dh"] * full for x in r]),
                        good_air=ci([x["good_air_pct"] for x in r]), peak_kw=ci([x["peak_kw"] for x in r]),
                        switches_per_day=round(mean(x["switches"] for x in r) / (8 * days), 1), cost_rs=round(mean(x["total_kwh"] for x in r) * full * TARIFF))
    pair = lambda p, q, f: ci([x[f] - y[f] for x, y in zip(runs[p], runs[q])])
    energy = lambda p, q: ci([100 * (y["total_kwh"] - x["total_kwh"]) / z["total_kwh"] for x, y, z in zip(runs[p], runs[q], runs["A"])])
    test = pair("G", "B", "comfort_pct")
    voting = dict(flex_comfort=pair("G", "H", "comfort_pct"), flex_energy=energy("G", "H"), old_comfort=pair("F", "E", "comfort_pct"), old_energy=energy("F", "E"),
                  flex_vs_original_comfort=pair("G", "F", "comfort_pct"), flex_vs_original_energy=energy("G", "F"))
    cities = {}
    for c in CITIES:
        r = {k: [res[job(key=k, seed=s, city=c, days_per_month=side_days)] for s in side] for k in "ABFG"}
        cities[c] = dict(name=CITIES[c]["name"], zone=CITIES[c]["zone"], comfort={k: ci([x["comfort_pct"] for x in v]) for k, v in r.items()},
                         saved_vs_24=ci([100 * (1 - x["total_kwh"] / y["total_kwh"]) for x, y in zip(r["G"], r["B"])]),
                         saved_vs_22=ci([100 * (1 - x["total_kwh"] / y["total_kwh"]) for x, y in zip(r["G"], r["A"])]),
                         comfort_vs_24=ci([x["comfort_pct"] - y["comfort_pct"] for x, y in zip(r["G"], r["B"])]))
    ref = [res[job(key="A", seed=s, city="delhi", days_per_month=side_days)] for s in side]
    part = []
    for p in (0.0, 0.25, 0.5, 1.0, 2.0):
        r = [res[job(key="G", seed=s, participation=p, days_per_month=side_days)] for s in side]
        part.append(dict(rate=p, votes_per_day=round(mean(x["votes"] for x in r) / (8 * side_days), 1), comfort=ci([x["comfort_pct"] for x in r]),
                         saved_vs_22=ci([100 * (1 - x["total_kwh"] / y["total_kwh"]) for x, y in zip(r, ref)])))
    events = summarise(dr)
    data = dict(seeds=len(seeds), first_seed=seeds[0], days_per_month=days, side_seeds=len(side), side_days=side_days, strategies=table, voting=voting,
                comfort_test=dict(margin=MARGIN, difference=test, passed=test[1] >= -MARGIN), cities=cities, participation=part, events=events)
    with (out / "validation_runs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        cols = list(runs["A"][0])
        w.writerow(["strategy", "name", "seed"] + cols)
        for k in NAMES:
            for s, x in zip(seeds, runs[k]):
                w.writerow([k, NAMES[k], s] + [round(x[c], 3) for c in cols])
    write(out, data)


if __name__ == "__main__":
    main()
