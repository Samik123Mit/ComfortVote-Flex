# Validation results

Simulation, not field data. 30 paired seeds. Every strategy faces the same people, building and weather. 8 cooling months x 26 days. Brackets are 95% confidence intervals across seeds: they cover luck in the simulation, not errors in the model itself.

| | Strategy | kWh a season | EUI | Saved vs 22°C | Saved vs 24°C | Comfortable time | Discomfort degree-hours | Good air | Peak kW | Switches a day |
|---|---|---|---|---|---|---|---|---|---|---|
| A | Fixed 22°C, always on | 23,611 | 126.9 | 0.0% (0.0 to 0.0) | -9.3% (-9.3 to -9.2) | 22.5% (21.2 to 23.8) | 30,597 | 57% | 17.0 | 0.0 |
| B | Fixed 24°C, always on | 21,603 | 116.1 | 8.5% (8.5 to 8.5) | 0.0% (0.0 to 0.0) | 60.3% (58.0 to 62.6) | 12,009 | 57% | 16.8 | 0.0 |
| C | Fixed 26°C, always on | 19,563 | 105.2 | 17.1% (17.1 to 17.2) | 9.4% (9.4 to 9.5) | 42.5% (40.2 to 44.8) | 18,593 | 57% | 16.6 | 0.0 |
| D | 24°C + empty-room and daylight automation | 17,935 | 96.4 | 24.0% (23.9 to 24.1) | 17.0% (16.9 to 17.1) | 57.4% (55.2 to 59.6) | 15,651 | 57% | 16.3 | 18.7 |
| E | Original engine, votes ignored | 15,962 | 85.8 | 32.4% (32.3 to 32.5) | 26.1% (26.0 to 26.2) | 44.2% (42.0 to 46.3) | 19,458 | 90% | 16.6 | 37.4 |
| F | Original ComfortVote | 17,707 | 95.2 | 25.0% (24.8 to 25.2) | 18.0% (17.8 to 18.3) | 61.6% (59.6 to 63.6) | 13,791 | 90% | 16.6 | 41.6 |
| G | ComfortVote Flex | 17,437 | 93.7 | 26.1% (25.9 to 26.4) | 19.3% (19.0 to 19.6) | 64.9% (62.8 to 66.9) | 12,459 | 90% | 16.4 | 34.4 |
| H | ComfortVote Flex, votes ignored | 17,994 | 96.7 | 23.8% (23.7 to 23.9) | 16.7% (16.6 to 16.8) | 57.4% (55.2 to 59.5) | 14,969 | 90% | 16.4 | 21.1 |

## Comfort-preservation test

Rule set in advance: Flex passes if the lower end of the 95% interval of (Flex minus fixed 24°C) is no worse than -2 points.

Result: 4.6 points (3.2 to 5.9). **Pass.**

## What voting adds, apart from automation

| Comparison | Comfort | Energy, share of the 22°C baseline |
|---|---|---|
| Flex with votes minus Flex without | 7.5 points (6.2 to 8.8) | 2.4 points (2.0 to 2.7) |
| Original with votes minus original without | 17.4 points (14.7 to 20.2) | -7.4 points (-7.6 to -7.2) |
| Flex minus original ComfortVote | 3.3 points (2.6 to 3.9) | 1.1 points (0.9 to 1.4) |

## Climates (10 seeds, 10 days a month)

| City | Zone | Saved vs 22°C | Saved vs 24°C | Comfort: 24°C → Flex | Difference |
|---|---|---|---|---|---|
| Delhi | Composite | 26.2% (25.8 to 26.7) | 19.4% (18.9 to 19.9) | 62% → 66% | 4.4 points (1.5 to 7.2) |
| Jaipur | Hot and dry | 26.4% (25.9 to 26.9) | 19.7% (19.2 to 20.3) | 60% → 67% | 6.6 points (3.4 to 9.9) |
| Mumbai | Warm and humid | 25.1% (24.6 to 25.6) | 17.8% (17.2 to 18.4) | 65% → 67% | 2.0 points (0.1 to 3.8) |
| Bengaluru | Temperate | 32.8% (32.2 to 33.4) | 24.3% (23.6 to 25.0) | 68% → 73% | 4.9 points (2.3 to 7.5) |
| Shimla | Cold | 33.2% (33.0 to 33.5) | 28.7% (28.5 to 29.0) | 21% → 17% | -3.8 points (-4.3 to -3.3) |

## How many people must vote

| Voting rate | Votes a day, whole clinic | Comfort | Saved vs 22°C |
|---|---|---|---|
| 0x | 0.0 | 58.7% (55.5 to 62.0) | 23.7% (23.6 to 23.9) |
| 0.25x | 8.0 | 64.7% (61.7 to 67.7) | 26.2% (25.8 to 26.6) |
| 0.5x | 15.9 | 65.5% (62.7 to 68.2) | 26.3% (25.9 to 26.7) |
| 1x | 31.8 | 66.0% (63.1 to 68.8) | 26.2% (25.8 to 26.7) |
| 2x | 63.8 | 66.6% (63.7 to 69.4) | 26.1% (25.6 to 26.6) |

## Grid events (simulated requests at 15:00 in May and June)

| Request | Met in full | Promised kW | Delivered kW, average | Promise covered | Worst case | Shed kWh | Rebound kWh in the next hour | Comfort: event / no event |
|---|---|---|---|---|---|---|---|---|
| 2 kW, 15 min | 29 of 30 | 2.0 (1.9 to 2.0) | 2.2 (2.1 to 2.3) | 99.3% (98.8 to 99.8) | 94% | 0.55 | 0.65 | 59% / 59% |
| 3 kW, 30 min | 14 of 30 | 2.4 (2.1 to 2.7) | 2.5 (2.2 to 2.9) | 93.0% (89.4 to 96.5) | 58% | 1.27 | 1.12 | 58% / 60% |
| 3 kW, 60 min | 0 of 30 | 1.1 (0.9 to 1.3) | 1.3 (1.0 to 1.5) | 76.3% (68.4 to 84.2) | 25% | 1.27 | 1.10 | 61% / 61% |
