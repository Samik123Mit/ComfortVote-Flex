> **Out of date.** These answers describe the original prototype. For ComfortVote Flex use the numbers in README.md and docs/validation.md.

# Phase 2 form: drafted answers

Paste these into the portal and edit as needed. Items marked **[YOU]** need something only you can do.

---

**Project Name**
ComfortVote: Occupant-Led Building Energy Management

**Prototype stage**
Working software prototype: comfort engine, QR voting, interactive demo room, manager dashboard and gateway/sensor APIs, tested end to end against a simulated 186 m² Delhi clinic over full cooling seasons. Hardware kit integration points (telemetry in, IR/relay commands out) are built; physical sensor pilot is the next step.

**What the prototype does, with the key features built**
ComfortVote lets occupants define comfort and then delivers it at the lowest energy cost.
- Interactive demo: a live room anyone can try in the browser or by phone. It shows each step from vote to check to decision to AC, fan and light response, with a one-minute guided tour.
- No-app QR voting: each room has a permanent printed QR code; one tap sends Too hot / OK / Too cold / Too dark / Glare. Each phone gets one vote per 30 minutes, votes count only while the room is occupied, and only a salted hash of a random browser ID is stored (no personal data).
- Comfort engine (plain Python with no internet dependency, designed to run on an edge gateway): keeps every setpoint inside the IMAC adaptive comfort band (CEPT) and 23–27 °C safety limits; moves in 0.5 °C steps; turns the fan on before cooling harder and off before warming; holds the warmest setpoint that at least 80% of votes accept; treats silence as weak acceptance only when occupancy is confirmed.
- Waste control: AC, fan and lights off after 30 minutes of confirmed vacancy; daylight-linked lighting; fresh-air prompt above 1,000 ppm CO₂; humidity-first mode above 65% RH; exempt rooms (pharmacy) at a fixed setpoint; manual override always wins.
- Grid services: pre-cools before a DISCOM demand-response (DR) event and raises the setpoint 1 °C during it.
- AC health: flags an AC using more kWh for the same cooling job (dirty filter / low gas) from metered data.
- Manager dashboard: what needs attention, ₹ / kWh / CO₂ saved against a baseline building, comfort and fresh air, each room with the reason for its setting, power chart, full-season results. Overrides, grid signal and QR stickers need a manager PIN.
- Building simulator: thermal model of 6 rooms and 8 split ACs, Delhi weather, occupancy, simulated occupants who vote, CO₂ and daylight, so the whole system can be tested without hardware.

**Solution architecture or flow diagram**
Upload `docs/architecture.png` (or `docs/architecture.pdf`).

**Technologies used**
Python 3, FastAPI, Uvicorn, Pydantic (gateway/cloud API and comfort engine); HTML/CSS/JavaScript and SVG with qrcode-generator (demo, vote page, dashboard, QR stickers); pytest (18 automated tests); matplotlib (diagram). Comfort model: IMAC (CEPT University). Rule-based control with vote-driven learning of the comfort ceiling, no black-box ML. Target hardware: ESP32 sensor node (SCD40 CO₂/T/RH, PIR/mmWave occupancy, light sensor), IR blaster, relay/BLDC fan switch, CT clamp meter, Wi-Fi/4G edge gateway (Raspberry Pi class).

**Third-party integrations or APIs used**
None at runtime beyond the open-source qrcode-generator library and Google Fonts. Designed integration points: BACnet / Modbus for buildings with a BMS, OpenADR for DISCOM DR signals, WhatsApp voting as an alternative to QR (planned).

**Data used**
Simulated. Building: the Phase 1 reference clinic (186 m², 6 rooms, 8 × 1.5 TR split ACs, 10 h/day, 26 days/month, 8 cooling months; baseline 22 °C fixed, always on). The simulator's baseline AC energy calibrates to ~15,800 kWh vs 16,640 kWh in the reference. Weather: Delhi monthly climate normals (synthetic daily profile). Occupants: simulated with personal comfort temperatures (mean 24.5 °C, SD 1.3 °C). Votes from real phones are live data and are saved anonymously for the user trial.

**Demo video link, 3–5 minutes**  **[YOU]**
Record using the script at the end of this file and upload to YouTube (unlisted) or Drive.

**Live demo, app or website link**  **[YOU, optional]**
Deploy with `render.yaml` (see README) and paste the public link. Judges need no login: `/` is the interactive demo, `/manager` is the dashboard.

**Source code repository link**  **[YOU]**
Push this folder to a GitHub repository and paste the link (the folder is already a git repository with an initial commit).

**Presentation deck upload (PDF, max 15 slides)**  **[YOU]**
Update the Phase 1 deck: add the architecture diagram, dashboard and vote-page screenshots, and the results table below.

**Screenshots or photos (zip)**
Upload `docs/screenshots.zip` (demo, dashboard, vote page, QR stickers, architecture).

**The problem today, with numbers or evidence where possible**
Buildings use about a third of India's electricity, and cooling is the fastest-growing part. Small and mid-size commercial buildings (clinics, offices, coaching centres, bank branches, shops) run split ACs at 20–22 °C out of habit, against BEE's 24 °C default, and each degree lower costs roughly 5–6% more AC energy. ACs and lights run in empty rooms, filters clog unnoticed, and CO₂ builds up in sealed rooms. These buildings have no BMS, no sub-metering and no occupancy data; the owner sees only the monthly bill, and occupants have no say. In our reference clinic, AC is 69% of energy use. In the simulated 22 °C baseline, only 24% of occupant-time is thermally comfortable (most people are too cold) and only 55% of occupied hours have CO₂ below 1,000 ppm.

**Results achieved or expected, and how they were measured**
Measured by full-season simulation (8 cooling months × 26 days × 40 fifteen-minute ticks) of the same building with identical occupants, once with baseline control and once with ComfortVote. Every figure is the mean of 10 seasons, each with a different set of occupants (`scripts/season_report.py`):

| Baseline setpoint | Energy saved | ₹/yr | CO₂ | EUI (kWh/m²/yr) | Comfortable occupant-time | CO₂ < 1000 ppm |
|---|---|---|---|---|---|---|
| 22 °C (habitual) | 5,703 kWh (24.3%) | ₹51,300 | 4.0 t | 126 → 95 | 24% → 66% | 55% → 90% |
| 23 °C | 4,561 kWh (20.4%) | ₹41,000 | 3.2 t | 120 → 95 | 48% → 66% | 55% → 90% |
| 24 °C (BEE default) | 3,410 kWh (16.1%) | ₹30,700 | 2.4 t | 114 → 95 | 68% → 66% | 55% → 90% |

What voting adds (22 °C baseline, same 10 seasons):

| Control | Energy saved | Comfortable occupant-time |
|---|---|---|
| Same engine, votes ignored | 31.8% | 45% |
| Same automation, fixed 24 °C, votes ignored | 22.7% | 62% |
| ComfortVote, with votes | 24.3% | 66% |

Without votes the engine saves more but makes rooms too warm. With votes it saves slightly more than a fixed 24 °C and keeps more people comfortable.

By end use (22 °C baseline): AC −24%, lighting −47%, fans +330 kWh (counted against savings). Demand response sheds 1.2 kW per site during 15:00–17:00 events. The AC-health check correctly flagged the one AC we degraded during the season (+23% energy for the same cooling). The simulated results are higher than our conservative Phase 1 estimate of 14%, mainly because the simulator also models daylight-linked lighting and vacancy shut-off; we keep 14% as the headline until pilot data confirms it. 18 automated tests check the engine's safety rules (band limits, 0.5 °C grid, override, exempt rooms, vacancy, CO₂/RH alerts), vote validation, PIN protection, the demo and the API. The user trial (10–15 people) is **[YOU: add results]**.

**Key success metric and the improvement shown**
Energy saved with comfort held: 24.3% less building energy against a 22 °C baseline while comfortable occupant-time rose from 24% to 66% (simulation, mean of 10 seasons). Even against a 24 °C baseline: 16.1% saved with comfort almost unchanged (68% → 66%). Good-air hours rose from 55% to 90%.

**Cost to build the prototype, and estimated cost to scale**
Prototype software: ₹0 (open-source tools, student laptops). One-room hardware pilot kit: about ₹13,700 (sensor node ₹4,500, IR blaster ₹1,000, fan switch ₹1,200, CT clamp ₹4,000, gateway ₹3,000). Per reference building (6 rooms): ₹48,200 lean / ₹61,200 realistic, plus ₹600/month software. Payback: about 25 months at our conservative 14% estimate; 13–25 months using the simulated savings (22 °C vs 24 °C baseline), all for the lean kit; faster at longer hours and higher tariffs. Per-site cost should fall with volume purchasing and a custom sensor board.

**Business model**
(1) Kit + subscription: hardware sale plus ₹600/month per site for the cloud dashboard, reports and AC-health alerts. (2) Zero upfront: lease the kit and take a share of measured savings, aimed at multi-site chains (clinic chains, bank branches, coaching chains). (3) Grid revenue: aggregate many small sites into flexible load (~1 kW per site, 1,000 sites ≈ 1 MW) and share DISCOM DR payments.

**Plan for next steps: who will use it and how it will be rolled out**
Users: occupants (vote), owners and facility managers (dashboard), multi-site chains (fleet view), DISCOMs (flexible load). Roll-out: 0–6 months, 5 pilots in Delhi and Chennai (hot-dry and warm-humid climates) with ESP32 sensor nodes, measuring savings against a 2-week baseline period; 6–18 months, 100–300 sites with one or two chain customers; 18–36 months, 1,000+ sites and a DISCOM DR programme. Climate variants: fans and pre-cooling in hot-dry, humidity first in warm-humid, seasonal switching in composite, fan-only plus CO₂ in temperate.

**Broader impact**
Environmental: about 2.4–4.0 t CO₂ avoided per building per year in simulation; 1,000 buildings ≈ 1 MW of peak relief for the grid. Social: occupants get a say in their own comfort and cleaner air (fewer drowsy, stuffy rooms), with no app and no personal data collected. Economic: lower bills for small businesses that cannot afford a BMS, early AC-fault detection, and new jobs for local installers (½-day install, no rewiring).

**Schneider Electric Talent Community Registration**  **[YOU]**
Both team members register at https://careers.se.com/event-5999/talentcommunity/form?lang=en-US

---

## Demo video script (about 4 minutes)

1. **0:00–0:20 Hook.** Film a person who is cold scanning the QR code on the demo page (`/`) and tapping *Too cold*.
2. **0:20–1:10 The response.** Same shot: the four steps light up, the AC display changes 23.5 → 24 °C. Tap *Too cold* on the phone again to show the one-vote-per-30-minutes limit.
3. **1:10–2:00 The guided tour.** Press *Start again*, then *Watch the one-minute tour*: fan first, peak demand, empty room, dirty filter.
4. **2:00–2:50 The manager.** Open `/manager`: what needs attention, money saved, click a room to see why, unlock with the PIN and hold a room at 21 °C, then return it to automatic.
5. **2:50–3:30 Evidence.** Results section: 24% saved and 66% comfortable with votes, against 45% comfortable when votes are ignored. Say clearly that this is simulation. Add the user-trial result.
6. **3:30–4:00 Cost and next steps.** The kit, payback, pilots, team.
