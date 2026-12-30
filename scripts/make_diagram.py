"""Draws docs/architecture.png and docs/architecture.pdf (solution architecture for the Phase 2 form)."""
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

out = Path(__file__).resolve().parents[1] / "docs"
out.mkdir(exist_ok=True)
fig, ax = plt.subplots(figsize=(14, 7.6))
ax.set_xlim(0, 14)
ax.set_ylim(0, 7.6)
ax.axis("off")
GREEN, BLUE, GREY, ORANGE, INK = "#d3f9d8", "#d0ebff", "#f1f3f5", "#ffe8cc", "#15231c"


def box(x, y, w, h, title, body, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.04,rounding_size=0.15", fc=color, ec=INK, lw=1.2))
    ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="top", fontsize=11.5, weight="bold", color=INK)
    ax.text(x + w / 2, y + h - 0.68, body, ha="center", va="top", fontsize=9, color=INK, linespacing=1.4)


def arrow(a, b, label="", rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, lw=1.3, color=INK,
                                 connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.12, label, ha="center", fontsize=8.5, color="#495057",
                bbox=dict(fc="white", ec="none", pad=1))


ax.text(7, 7.35, "ComfortVote: solution architecture", ha="center", fontsize=16, weight="bold", color=INK)
ax.add_patch(FancyBboxPatch((0.2, 0.25), 9.0, 6.6, boxstyle="round,pad=0.02", fc="none", ec="#adb5bd", ls="--"))
ax.text(0.4, 6.65, "IN THE BUILDING (works offline)", fontsize=9, color="#868e96", weight="bold")

box(0.5, 4.6, 2.6, 1.8, "Occupant phone", "Scan room QR sticker\n(permanent room code)\nToo hot · OK · Too cold\nToo dark · Glare\nno app, no login", GREEN)
box(0.5, 2.3, 2.6, 1.8, "Room sensor node", "Temperature · RH\nCO₂ (NDIR) · light\nPIR/mmWave occupancy\nCT clamp: AC + light kWh", BLUE)
box(3.7, 2.3, 2.9, 4.1, "Edge gateway", "Vote service\n(hashed device ID,\n1 vote / 30 min,\noccupied rooms only)\n\nComfort engine\nIMAC band ∩ 23–27 °C\n±0.5 °C steps, fan first\nhold warmest ≥80% OK\nvacancy · CO₂ · RH rules\noverride & exempt rooms\n\nAC-health check", ORANGE)
box(7.2, 4.9, 1.8, 1.5, "Split AC", "IR blaster\nsetpoint / on-off", GREY)
box(7.2, 2.3, 1.8, 1.5, "Fan + lights", "smart switch\nrelay", GREY)
box(0.5, 0.5, 8.5, 1.0, "Existing BMS (optional)", "Buildings that already have a BMS connect over BACnet / Modbus instead of IR + relays", GREY)

box(10.0, 4.6, 3.7, 1.8, "Cloud (learning & reporting)", "Measured savings vs baseline\nkWh · ₹ · CO₂ · comfort · good-air hours\nmulti-site fleet view", GREEN)
box(10.0, 2.3, 3.7, 1.8, "Manager dashboard", "Live rooms, decisions, alerts\noverride, QR stickers\nAC filter / service alerts", BLUE)
box(10.0, 0.5, 3.7, 1.3, "DISCOM / aggregator", "ToD tariff + OpenADR DR signal\n~1 kW shed per site", ORANGE)

arrow((3.1, 5.5), (3.7, 5.5), "votes")
arrow((3.1, 3.2), (3.7, 3.2), "readings")
arrow((6.6, 5.6), (7.2, 5.6), "IR")
arrow((6.6, 3.0), (7.2, 3.0), "relay")
arrow((5.15, 6.4), (10.0, 6.2), rad=-0.18)
ax.text(7.6, 6.98, "summaries (no personal data)", ha="center", fontsize=8.5, color="#495057")
arrow((10.0, 3.9), (6.6, 4.35))
ax.text(8.1, 4.4, "overrides", ha="center", fontsize=8.5, color="#495057")
arrow((11.85, 4.6), (11.85, 4.1))
arrow((10.0, 1.65), (6.0, 2.3))
ax.text(8.4, 1.92, "DR: pre-cool / +1 °C", ha="center", va="center", fontsize=8.5, color="#495057",
        bbox=dict(fc="white", ec="none", pad=1))
fig.savefig(out / "architecture.png", dpi=160, bbox_inches="tight")
fig.savefig(out / "architecture.pdf", bbox_inches="tight")
print("wrote", out / "architecture.png")
