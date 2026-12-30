# ComfortVote Flex

**Every building has flexibility. Every occupant has a voice.**

Yuva Yodha Energy Tech Hackathon 2026, Challenge 02: Smart Buildings. Team: Rupangkan Mazumdar and Samiksha Mitra, IIT Guwahati.

People scan a QR code and say how a room feels. ComfortVote Flex runs the existing split ACs, fans and lights at the lowest cost it
predicts to be as comfortable as 24°C, and works out how much power the building can give up for a grid request, for how long, and what
people will feel.

> Everything here runs against a **simulated** 186 m² clinic. No hardware has been built, no utility is connected, and there is no
> partnership with Schneider Electric or Zenatix.

![Live building](docs/screenshots/flex/live-power.png)

## Run it

```bash
pip install -r requirements.txt
python -m uvicorn comfortvote.app:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000 and press **Judge Mode**. Phones on the same Wi-Fi can scan the QR code. The app needs no internet once installed.

| Address | What it is |
|---|---|
| `/` | ComfortVote Flex |
| `/v/<session>/<room>?k=...` | Phone vote page (from the QR code) |
| `/classic`, `/manager`, `/qr` | The original ComfortVote prototype, kept working |

**Put it online:** push to GitHub, create a Blueprint on [Render](https://render.com) from `render.yaml`, and set a `COMFORTVOTE_PIN` of 6 or more digits.
Use one server process: sessions live in memory. Free servers sleep, so open the link a few minutes before showing it.

**No server:** `python scripts/build_preview.py` makes `preview/dist`, the same app and the same Python engine running in the browser
(downloads about 10 MB once from a CDN; phone voting does not work there).

## Results (simulation, 30 paired seasons)

| | Fixed 24°C | Original ComfortVote | **ComfortVote Flex** |
|---|---|---|---|
| Energy saved against fixed 22°C | 8.5% | 25.0% | **26.1%** |
| Energy saved against fixed 24°C | 0 | 18.0% | **19.3%** (19.0 to 19.6) |
| People comfortable | 60.3% | 61.6% | **64.9%** |

- Comfort test, rule set before the run: Flex minus fixed 24°C is **+4.6 points** (3.2 to 5.9). Passed.
- What voting adds on top of automation: **+7.5 points of comfort and 2.4 points of energy**.
- Grid promises covered: **99%** for 15 minutes, **93%** for 30, **76%** for 60.
- Not good: Flex has slightly more discomfort degree-hours than fixed 24°C (12,459 against 12,009), it is worse in cold Shimla, and a grid event moves energy rather than saving it.

Full tables: [docs/validation.md](docs/validation.md). Every run: `docs/validation_runs.csv`. Repeat with `python scripts/validate.py` (about 20 minutes on 2 cores).

## Where things are

| Path | What it does |
|---|---|
| `comfortvote/flex/comfort.py` | Comfort engine: votes, belief, uncertainty, cooldowns, protected rooms |
| `comfortvote/flex/flexibility.py` | Heat forecast, room offers, search, promise with safety margin |
| `comfortvote/flex/plant.py`, `climate.py` | Simulated building, weather and sun |
| `comfortvote/flex/session.py`, `scenarios.py` | One live demo: time, votes, grid events, twin building |
| `comfortvote/flex/gateway.py`, `scripts/mqtt_bridge.py` | Open adapter for REST and MQTT |
| `comfortvote/flex/economics.py` | Retrofit calculator |
| `comfortvote/flex_api.py` | Web API and live stream |
| `comfortvote/static/flex/` | Interface: `twin.js` (3D), `pages.js`, `judge.js`, `voteui.js` |
| `comfortvote/engine.py`, `sim.py`, `demo.py` | Original prototype. The vote-order bug is fixed in `engine.py` |
| `comfortvote/legacy_engine.py` | The original engine, frozen, so the comparison is fair |

![Architecture](docs/architecture-flex.png)

## Test it

```bash
python -m pytest -q                            # 65 tests
python scripts/mqtt_bridge.py --selftest       # needs requirements-mqtt.txt
python tests/browser_check.py                  # 20 checks in Chromium, needs playwright
```

## Read next

[Assumptions](docs/ASSUMPTIONS.md) · [Limitations](docs/LIMITATIONS.md) · [Integration](docs/INTEGRATION.md) · [Judge Q&A](docs/JUDGE_QA.md) · [Demo script](docs/DEMO_SCRIPT.md) · [Checklist and test results](docs/CHECKLIST.md) · [Licences](docs/LICENSES.md)
