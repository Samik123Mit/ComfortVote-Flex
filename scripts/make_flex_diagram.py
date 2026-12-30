"""Draws docs/architecture-flex.png. Colours show what is real: green runs, blue is tested locally, amber is simulated, grey is proposed."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

GREEN, BLUE, AMBER, GREY = "#3dcd58", "#42d9f5", "#ffb547", "#8aa39a"
fig, ax = plt.subplots(figsize=(16, 9), dpi=120, facecolor="#081512")
ax.set_xlim(0, 16)
ax.set_ylim(0, 9)
ax.axis("off")


def box(x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=.12", fc="#10251f", ec=color, lw=2.4))
    ax.text(x + .2, y + h - .36, title, color="#f3faf7", fontsize=13, weight="bold", va="center")
    ax.text(x + .2, y + h - .68, "\n".join(lines), color="#a9c2b8", fontsize=10.5, va="top", linespacing=1.45)


def arrow(a, b, text="", dx=0, dy=.17, both=False):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<|-|>" if both else "-|>", mutation_scale=16, color="#a7f3d0", lw=1.8))
    if text:
        ax.text((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy, text, color="#a7f3d0", fontsize=10, ha="center")


ax.text(.4, 8.55, "ComfortVote Flex: how the parts connect", color="#f3faf7", fontsize=20, weight="bold")
box(.4, 5.7, 3.3, 2.1, "People", ["QR code, phone page", "English and Hindi", "Comfort vote", "Separate opt-in for grid events"], GREEN)
box(.4, 3.1, 3.3, 2.2, "Rooms", ["Temperature, humidity, CO₂", "Light and occupancy", "Split AC by infrared", "Fan and light relay"], AMBER)
box(.4, 1.1, 3.3, 1.6, "Electrical panel", ["Clamp meter (simulated)", "PowerTag through Panel Server", "is proposed"], AMBER)
box(5.1, 5.35, 4.6, 2.45, "Comfort engine", ["Balanced votes, freshness, coverage", "Belief about each room, with uncertainty", "Never less comfortable than fixed 24°C,", "as predicted", "Cooldowns, protected rooms, manual hold"], GREEN)
box(5.1, 2.75, 4.6, 2.25, "Flexibility engine", ["Heat model forecast for each room", "Rooms take turns, solved every 5 minutes", "Promise kept below the forecast", "Partial offer or refusal, with reasons"], GREEN)
box(5.1, 1.1, 4.6, 1.3, "Equipment health", ["Metered power against the AC's", "own reference"], GREEN)
box(11.1, 5.7, 4.5, 2.1, "Manager's screen", ["3D building, scenario lab, analytics", "Live stream from the server (SSE)", "Token needed to change anything"], GREEN)
box(11.1, 3.45, 4.5, 1.9, "Open adapter", ["One JSON envelope, every field checked", "REST gateway", "MQTT bridge, tested with a local broker"], BLUE)
box(11.1, 1.1, 2.15, 2.0, "Existing BMS", ["Such as EcoStruxure", "Building Activate", "or Zenatix.", "Needs vendor access"], GREY)
box(13.45, 1.1, 2.15, 2.0, "DISCOM", ["Requests are", "simulated.", "OpenADR is not", "implemented"], AMBER)
arrow((3.7, 6.75), (5.1, 6.75), "votes")
arrow((3.7, 4.2), (5.1, 5.6), "readings,\ncommands", dx=-.12, dy=.12, both=True)
arrow((3.7, 1.8), (5.1, 1.8), "power")
arrow((7.4, 5.35), (7.4, 5.0), both=True)
arrow((9.7, 6.75), (11.1, 6.75), both=True)
arrow((9.7, 4.0), (11.1, 4.4), both=True)
arrow((12.2, 3.45), (12.2, 3.1), both=True)
arrow((14.5, 3.1), (14.5, 3.45), both=True)
for i, (c, t) in enumerate(((GREEN, "Runs in this prototype"), (BLUE, "Tested on one computer"), (AMBER, "Simulated"), (GREY, "Proposed, not built"))):
    ax.add_patch(FancyBboxPatch((.4 + i * 3.4, .32), .3, .22, boxstyle="round,pad=0,rounding_size=.05", fc=c, ec=c))
    ax.text(.85 + i * 3.4, .43, t, color="#f3faf7", fontsize=11.5, va="center")
out = Path(__file__).resolve().parents[1] / "docs" / "architecture-flex.png"
fig.savefig(out, facecolor=fig.get_facecolor(), bbox_inches="tight", pad_inches=.15)
print("Wrote", out)
