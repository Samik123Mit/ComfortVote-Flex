"""Runs the full-season simulations and writes docs/results.json + docs/results.md (numbers for the submission)."""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from comfortvote import sim  # noqa: E402

SEEDS = range(7, 17)            # ten different sets of occupants
POLICIES = {"fixed": "Same automation, fixed 24°C, votes ignored", "silent": "Same engine, votes ignored",
            "votes": "ComfortVote, with votes"}


def job(args):
    return sim.run_season(**args)


def average(rs):
    """Mean of every number across runs, keeping the run_season() shape."""
    first = rs[0]
    if isinstance(first, dict):
        return {k: average([r[k] for r in rs]) for k in first}
    return mean(rs) if isinstance(first, (int, float)) else first      # alerts: first run's text


def main():
    cases = [dict(baseline_setpoint=sp) for sp in (22, 23, 24)] + [dict(baseline_setpoint=22, dr=False)]
    cases += [dict(baseline_setpoint=22, policy=p) for p in POLICIES if p != "votes"]
    jobs = [c | {"seed": s} for c in cases for s in SEEDS]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
        done = list(pool.map(job, jobs))
    groups = [done[i:i + len(SEEDS)] for i in range(0, len(done), len(SEEDS))]
    runs, no_dr = {sp: average(g) for sp, g in zip((22, 23, 24), groups)}, average(groups[3])
    by_policy = dict(zip(("fixed", "silent"), groups[4:])) | {"votes": groups[0]}
    dr_shed = no_dr["peak_kw_cv"] - runs[22]["peak_kw_cv"]     # what the DR event itself sheds, same building
    arms = {}
    for p, label in POLICIES.items():
        rs = by_policy[p]
        saved, comfort = [r["saved_pct"] for r in rs], [r["comfortvote"]["comfort_pct"] for r in rs]
        arms[p] = dict(label=label, seeds=len(rs), saved_pct=mean(saved), saved_min=min(saved), saved_max=max(saved),
                       comfort_pct=mean(comfort), comfort_min=min(comfort), comfort_max=max(comfort),
                       baseline_comfort_pct=mean(r["baseline"]["comfort_pct"] for r in rs))

    lines = [f"Every figure is the mean of {len(SEEDS)} simulated seasons, each with a different set of occupants.", "",
             "| Baseline setpoint | Baseline kWh | ComfortVote kWh | Saved | ₹/season | CO₂ | EUI | Comfortable | Good air |",
             "|---|---|---|---|---|---|---|---|---|"]
    for sp, r in runs.items():
        b, c = r["baseline"], r["comfortvote"]
        lines.append(f"| {sp}°C | {b['total_kwh']:,.0f} | {c['total_kwh']:,.0f} | {r['saved_kwh']:,.0f} ({r['saved_pct']:.1f}%) "
                     f"| ₹{r['saved_rupees']:,.0f} | {r['co2_t']:.1f} t | {b['eui']:.0f} → {c['eui']:.0f} "
                     f"| {b['comfort_pct']:.0f}% → {c['comfort_pct']:.0f}% | {b['good_air_pct']:.0f}% → {c['good_air_pct']:.0f}% |")
    lines += ["", f"What voting adds (22°C baseline, range across the {len(SEEDS)} seasons in brackets):", "",
              "| Control | Energy saved | Comfortable occupant-time |", "|---|---|---|"]
    lines += [f"| {a['label']} | {a['saved_pct']:.1f}% ({a['saved_min']:.1f}–{a['saved_max']:.1f}) "
              f"| {a['comfort_pct']:.0f}% ({a['comfort_min']:.0f}–{a['comfort_max']:.0f}) |" for a in arms.values()]
    b, c = runs[22]["baseline"], runs[22]["comfortvote"]
    lines += ["", "Savings by end use (22°C baseline):",
              f"- AC: {b['ac_kwh']:,.0f} → {c['ac_kwh']:,.0f} kWh ({100 * (1 - c['ac_kwh'] / b['ac_kwh']):.0f}% less)",
              f"- Lighting: {b['light_kwh']:,.0f} → {c['light_kwh']:,.0f} kWh ({100 * (1 - c['light_kwh'] / b['light_kwh']):.0f}% less)",
              f"- Fans added: +{c['fan_kwh']:,.0f} kWh (counted against savings)",
              f"- Plug loads unchanged: {c['plug_kwh']:,.0f} kWh",
              "", f"Demand response: the DR event itself sheds {dr_shed:.1f} kW per site during 15:00–17:00 "
                  f"(average building load {no_dr['peak_kw_cv']:.1f} → {runs[22]['peak_kw_cv']:.1f} kW); "
                  f"{runs[22]['peak_kw_baseline']:.1f} kW for the unmanaged baseline.",
              f"AC health: {'; '.join(runs[22]['ac_health_alerts']) or 'none'}"]
    out = Path(__file__).resolve().parents[1] / "docs"
    out.mkdir(exist_ok=True)
    (out / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "results.json").write_text(json.dumps({"runs": runs, "arms": arms, "dr_shed_kw": dr_shed}, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
