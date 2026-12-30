"""The eight strategies of the validation, all driving the same simulated clinic."""
from .. import legacy_engine as legacy
from . import comfort
from .plant import DT, OPEN_H, ROOMS, STEPS, Action, Building, Params, People

NAMES = {
    "A": "Fixed 22°C, always on", "B": "Fixed 24°C, always on", "C": "Fixed 26°C, always on",
    "D": "24°C + empty-room and daylight automation", "E": "Original engine, votes ignored",
    "F": "Original ComfortVote", "G": "ComfortVote Flex", "H": "ComfortVote Flex, votes ignored",
}


class Runner:
    def __init__(self, key):
        self.key = key
        self.flex = {r.id: comfort.RoomControl() for r in ROOMS}
        self.old = {r.id: legacy.RoomControl() for r in ROOMS}
        self.vacant = {r.id: 0 for r in ROOMS}
        self.actions, self.pending = {}, {r.id: {} for r in ROOMS}

    def new_day(self):
        for c in self.flex.values():
            c.belief.fade()
            c.log, c.moved_at, c.fan_at, c.acted_vote, c.nudge = [], -99, -99, -1, 0.0
            c.dark_until, c.nudge_until, c.fan_wish = -1, -1, None

    def act(self, b, people, votes, k, params):
        out, prompts = {}, set()
        key, hour = self.key, OPEN_H + k * DT
        for r in ROOMS:
            rs, here = b.rooms[r.id], bool(people[r.id])
            if key in "ABC":
                out[r.id] = Action(True, 22.0 if r.protected else {"A": 22.0, "B": 24.0, "C": 26.0}[key], False, True)
                continue
            if key == "D":
                self.vacant[r.id] = 0 if here else self.vacant[r.id] + 1
                off = self.vacant[r.id] >= comfort.VACANT_STEPS and not r.protected
                out[r.id] = Action(not off, 22.0 if r.protected else 24.0, False, here and rs.lux < comfort.DAYLIGHT_LUX)
                continue
            if rs.co2 > comfort.CO2_LIMIT and here:
                prompts.add(r.id)
            if key in "EF":                         # the original engine decided every 15 minutes
                for kind, n in votes[r.id].items():
                    self.pending[r.id][kind] = self.pending[r.id].get(kind, 0) + n
                if k % 3 == 0 or r.id not in self.actions:
                    d = legacy.decide(legacy.RoomConfig(r.id, r.name, r.protected), self.old[r.id],
                                      legacy.Reading(rs.temp, rs.rh, rs.co2, rs.lux, here),
                                      self.pending[r.id] if key == "F" else {}, b.weather.running_mean)
                    self.pending[r.id] = {}
                    out[r.id] = Action(d.ac_on, d.setpoint, d.fan_on, d.lights_on)
                else:
                    out[r.id] = self.actions[r.id]
                continue
            reading = comfort.Reading(rs.temp, rs.rh, rs.co2, rs.lux, here)
            c = self.flex[r.id]
            if key == "G" and here and votes[r.id]:
                comfort.record_votes(c, k, votes[r.id], reading)
            out[r.id] = comfort.decide(r, c, reading, k, b.weather, hour, params.tariff, key == "G").action
        self.actions = out
        return out, prompts


def run(key, seed, city="delhi", participation=1.0, days_per_month=26, months=range(2, 10)):
    """One simulated season. Same seed = same people, same building, same weather for every strategy."""
    p = Params(city=city, participation=participation)
    b, people, runner = Building(seed, p), People(seed), Runner(key)
    for month in months:
        p.month = month
        for _ in range(days_per_month):
            b.start_day()
            runner.new_day()
            for k in range(STEPS):
                here = people.step()
                votes = b.votes(here) if k % 3 == 0 and k else {r.id: {} for r in ROOMS}
                actions, prompts = runner.act(b, here, votes, k, p)
                b.step(actions, here, prompts)
    return b.summary()
