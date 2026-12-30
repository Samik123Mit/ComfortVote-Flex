"""One-room demo: the real engine and room model, advanced by events instead of a clock, so every tap has a visible result."""
from .engine import ac_health_alert, imac_band
from .sim import WEATHER, Building, Clock

ROOM = "meeting"
VOTES = {"hot": "Too hot", "ok": "OK", "cold": "Too cold", "dark": "Too dark", "glare": "Glare"}
EVENTS = {"empty": "Everyone leaves", "return": "People come back", "peak": "Grid asks for less power",
          "normal": "Grid back to normal", "filter": "AC filter gets dirty"}


class _OneRoom(Building):
    def __init__(self, mode):
        super().__init__(mode)
        self.rooms = {ROOM: self.rooms[ROOM]}

    def _votes(self, rs, prefs):
        return {}                               # only the visitor votes here


class DemoRoom:
    def __init__(self):
        self.clock = Clock(month=7, tick=20)    # an October afternoon; held at 14:00 so power figures compare like for like
        self.cv, self.base = _OneRoom("comfortvote"), _OneRoom("baseline")
        self.people, self.grid, self.health = [24.5] * 4, "normal", None
        self.voted = {}                         # hashed phone -> time of last vote
        self.rs = self.cv.rooms[ROOM]
        for b, temp in ((self.cv, 23.5), (self.base, 22.0)):
            b.start_day(self.clock)
            b.rooms[ROOM].temp, b.rooms[ROOM].co2 = temp, 700
        self.rs.ctrl.setpoint = 23.5
        self._hour()
        self.seq, self.last = 0, None

    def _tick(self, votes=None):
        """15 minutes. Without a temperature vote the setpoint is held, so each event shows only its own effect."""
        ctrl, ceiling = self.rs.ctrl, self.rs.ctrl.ceiling
        hold = not (votes and votes.keys() & {"hot", "ok", "cold"})
        if hold:
            ctrl.ceiling = min(ceiling, ctrl.setpoint)
        for b in (self.base, self.cv):          # door open in both, so air changes don't mask the effect of a vote
            b.rooms[ROOM].vent_ticks = 2
        self.base.step(self.clock, {ROOM: self.people})
        self.cv.step(self.clock, {ROOM: self.people}, self.grid, {ROOM: votes or {}})
        if hold:
            ctrl.ceiling = ceiling

    def _hour(self, votes=None):
        """The decision, then time for the room to settle; returns the engine's reason for the decision."""
        self._tick(votes)
        reason = self.rs.decision.reason
        for _ in range(3):
            self._tick()
        return reason

    def room(self):
        rs, d = self.rs, self.rs.decision
        return dict(name="Meeting room", temp=round(rs.temp, 1), rh=round(rs.rh), co2=round(rs.co2),
                    air="Good" if rs.co2 < 1000 else "Stuffy", people=len(self.people), occupied=bool(self.people),
                    setpoint=d.setpoint, ac_on=d.ac_on, fan_on=d.fan_on, lights_on=d.lights_on, grid=self.grid,
                    kw=round(rs.kw, 2), baseline_kw=round(self.base.rooms[ROOM].kw, 2),
                    alerts=d.alerts + ([self.health] if self.health else []))

    def event(self, kind, source="screen"):
        """Apply a vote or scenario; returns (accepted, message) and records the four steps the page plays back."""
        before = self.room()
        lo, hi = imac_band(sum(WEATHER[self.clock.month][1:3]) / 2)
        title = VOTES.get(kind) or EVENTS[kind]
        accepted = not (kind in VOTES and not self.people)
        if kind in VOTES:
            signal = f"“{title}” from {'a phone' if source == 'phone' else 'this screen'}"
            check = (f"{len(self.people)} people in the room, so the vote counts" if accepted
                     else "The room is empty, so the vote is not counted")
        else:
            signal, check = {
                "empty": ("The occupancy sensor sees nobody", "Still empty after 30 minutes"),
                "return": ("The occupancy sensor sees 4 people", "The room is in use again"),
                "peak": ("The electricity company signals peak demand", f"Room must stay within {lo:g}–{hi:g}°C"),
                "normal": ("The peak has ended", "No limit on power now"),
                "filter": ("The meter shows more power for the same cooling", "Compared with the AC's own first days"),
            }[kind]
        if kind in ("empty", "return"):
            self.people = [] if kind == "empty" else [24.5] * 4
        elif kind in ("peak", "normal"):
            self.grid = kind

        if not accepted:
            decision = "Nothing changes"
        elif kind == "filter":
            self.health = ac_health_alert([1.0, 1.0, 1.0, 1.25, 1.25, 1.25])   # sample daily readings
            decision = "The manager should have this AC serviced"
        else:
            reason = self._hour({kind: 1} if kind in VOTES else None)
            decision = {"dark": "Lights on for the next hour", "glare": "Ask the manager to adjust the blinds",
                        "empty": "Switch off the AC, fan and lights", "peak": "Ease off by up to 1°C until the peak ends",
                        "return": "Switch back on at the last accepted setting",
                        "normal": "Return to the setting people accepted"}.get(kind, reason)
        after = self.room()
        result = self._changes(before, after) if accepted else "Same as before"
        if kind == "filter":
            result = self.health
        self.seq += 1
        self.last = dict(title=title, accepted=accepted, before=before,
                         steps=[signal, check, f"{decision}. Safe range today: {lo:g}–{hi:g}°C"
                                if kind in ("hot", "ok", "cold") and accepted else decision, result])
        return accepted, (f"{decision}. {result}." if accepted else f"{check}.")

    @staticmethod
    def _changes(b, a):
        out = []
        if a["ac_on"] != b["ac_on"]:
            out.append(f"AC on at {a['setpoint']:g}°C" if a["ac_on"] else "AC off")
        elif a["ac_on"] and a["setpoint"] != b["setpoint"]:
            out.append(f"AC {b['setpoint']:g} → {a['setpoint']:g}°C")
        for key, name in (("fan_on", "fan"), ("lights_on", "lights")):
            if a[key] != b[key]:
                out.append(f"{name} {'on' if a[key] else 'off'}")
        text = ", ".join(out) or "No device needs to change"
        return text[0].upper() + text[1:]

    def state(self):
        return dict(seq=self.seq, room=self.room(), last=self.last)
