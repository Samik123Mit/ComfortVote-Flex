# Assumptions

**Sourced**
- Monthly temperature and 17:30 humidity: 1991 to 2020 normals from the Wikipedia climate tables of Delhi (IMD), Mumbai (IMD), Jaipur, Bengaluru and Shimla, read in December 2026. Check against IMD before publishing.
- The clinic (186 m², 6 rooms, 8 split ACs of 1.5 tons, 10 hours, 26 days, 8 months) is the team's Phase 1 reference.

**Synthetic**
- The hour-by-hour weather curve, clouds and sun strength. Sun position is astronomical; irradiance is a clear-sky estimate, not a forecast.
- People: preferred temperature averages 24.5°C with a spread of 1.3°C, comfortable within 1.5°C, unhappy people vote 5 times as often. These are the simulator's hidden truth.

**What the controller assumes about people** (different from the hidden truth on purpose)
- Starts from 24°C with a spread of 1.5°C, person-to-person spread 1.5°C, unhappy people 3 times as likely to vote, a fan feels 1.0°C cooler (truth 1.2), 10% humidity feels 0.4°C warmer (truth 0.5).
- It never receives a true preference. `test_controller_never_receives_true_preferences` checks this.

**Adaptive comfort**
- Neutral temperature 0.28 × outdoor mean + 17.87, used only as a warm limit. The ±2.4°C band is **not verified** against the IMAC paper. Do not claim IMAC compliance.

**Building model**
- One heat resistance and one heat store per room. Real rooms differ from the datasheet by up to about 15%, drawn at random for each seed, and the controller does not know by how much.
- ACs are treated as smoothly variable. Older fixed-speed ACs switch on and off, so real power will be jumpier.
- Protected pharmacy: 22°C in every strategy.

**Tuning**
- Constants were chosen on seeds 100 to 129. Reported results use seeds 7 to 36.
- Money: ₹9 per kWh, 0.71 kg CO₂ per kWh, all kit prices are the team's estimates.
