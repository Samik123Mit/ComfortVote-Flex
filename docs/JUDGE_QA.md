# Judge Q&A

**Zenatix already automates small buildings for Schneider. Why you?** It automates equipment. In its public material we found no occupant voting and no comfort-checked grid response. We would like to be a module for it, not a rival.

**Is this real?** The software is real and tested. The building is simulated. No hardware yet, and no utility is connected.

**Do votes matter, or is it just automation?** We measured it. Same engine without votes: 23.8% saved, 57% comfortable. With votes: 26.1% and 65%. About 8 votes a day in the whole clinic gives most of the gain.

**Your first version lost comfort against 24°C.** Yes. We found the reason: it chased warm setpoints and mishandled mixed votes. Now the engine may not choose a setting it predicts to be worse than 24°C. Result: +4.6 points, range 3.2 to 5.9.

**Did you tune until it won?** Constants were set on other random seeds. The pass rule was written before the final run. We also show where we lose: cold climates, discomfort degree-hours, hour-long events.

**Did you leak the answer to the controller?** No. A test swaps everyone's hidden preferences, and without votes the controller behaves exactly the same.

**What happens if the grid asks for too much?** Ask for 15 kW and see. It says no, gives the most it can promise, and names what limits it.

**How do you know what was delivered?** In simulation we run a twin that nobody asked. On a real site that twin does not exist, so you need a baseline from similar days, which is less exact.

**Does demand response save energy?** Hardly. It moves it. For 3 kW over 30 minutes we shed 1.27 kWh and use 1.12 kWh afterwards.

**Who pays?** The owner, through energy savings. About 27 months at our assumed prices and 16% saved. We count no grid income.

**Infrared is one-way. Did the AC obey?** The meter would show it. That check is designed, not built.

**Is voting consent?** No. Joining grid events is a separate choice, and "too hot" takes a room out of the event.

**Can people cheat?** One phone, one vote per room every 30 minutes, only from the room's own code, only when occupied. A determined person could still cheat. A real site should watch for it.
