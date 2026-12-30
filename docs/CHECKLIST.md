# Checklist and test results (30 December 2026)

| Deliverable | State |
|---|---|
| Fixed control logic, regression tests | Done |
| Flexibility engine, partial offers, refusal with reasons | Done |
| Grid event simulator, recovery, report | Done |
| 3D twin: 8 layers, exploded, roof, compare, 2D fallback | Done |
| Phone voting, English and Hindi, separate opt-in | Done. Hindi needs a native check |
| Scenario lab: 12 scenarios, 5 climates, 10 controls | Done |
| Validation: 8 strategies, 30 paired seeds, CSV | Done |
| Integration sandbox: REST and MQTT | Done, locally tested |
| Cost calculator, parts list, roll-out | Done, prices assumed |
| Judge Mode | Done, about 2 min 50 s |
| Solar gain in the forecast | Done, clear-sky estimate |
| SunSpot reuse | Not done: the project was not in this repository |
| Room orientation | Whole building turns, not one room at a time |
| Real-hardware pilot, user trial | **Not done** |

| Test | Result |
|---|---|
| `pytest -q` | 65 passed (18 original, 47 new) |
| `tests/browser_check.py` | 20 of 20, at 1366×768, 1920×1080, 820×1180, 390×844 |
| `scripts/mqtt_bridge.py --selftest` | 4 of 4 |
| `scripts/validate.py` | See validation.md |
