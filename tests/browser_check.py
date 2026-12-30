"""Drives the real app in Chromium: 3D, layers, phone vote, grid event, failure states. Saves pictures to docs/screenshots/flex.

    pip install playwright && playwright install chromium && python tests/browser_check.py
"""
import sys
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comfortvote.app import app  # noqa: E402

OUT, URL = ROOT / "docs" / "screenshots" / "flex", "http://127.0.0.1:8099"
OUT.mkdir(parents=True, exist_ok=True)
results = []


def check(name, ok, extra=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, extra)


def fits(pg):
    return pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")


def main():
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8099, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    time.sleep(1.5)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        errors, outside = [], []

        def page(w, h, **k):
            g = b.new_page(viewport=dict(width=w, height=h), **k)
            g.on("pageerror", lambda e: errors.append(str(e)))
            g.on("console", lambda m: errors.append(m.text) if m.type == "error" and "status of 4" not in m.text else None)
            g.on("request", lambda r: outside.append(r.url) if not r.url.startswith((URL, "data:", "blob:")) else None)
            return g
        g = page(1366, 768)
        g.goto(URL)
        g.wait_for_selector("#boot", state="detached", timeout=60000)
        check("3D canvas is running", g.evaluate("!!document.querySelector('#stage canvas')"))
        g.select_option("#scen", "grid")
        g.wait_for_timeout(5000)
        g.click("#play")
        for layer in ("comfort", "power", "air", "co2", "sun"):
            g.click(f"[data-layer={layer}]")
            g.wait_for_timeout(700)
            g.screenshot(path=OUT / f"live-{layer}.png")
        g.click("[data-cam=explode]")
        g.wait_for_timeout(4500)
        g.screenshot(path=OUT / "exploded.png")
        g.click("[data-cam=explode]")
        g.click("[data-cam=compare]")
        g.click("[data-layer=power]")
        g.wait_for_timeout(3000)
        g.screenshot(path=OUT / "compare.png")
        g.click("[data-cam=compare]")
        g.click("#side [data-room=meeting]")
        g.wait_for_timeout(3000)
        check("room inspector opens", "Meeting room" in g.inner_text("#side"))
        g.fill("#p-sp", "26")
        g.click("#p-try")
        g.wait_for_timeout(600)
        check("prediction is shown", "In an hour" in g.inner_text("#p-out"), g.inner_text("#p-out"))
        g.screenshot(path=OUT / "room.png")
        g.click("[data-cam=flat]")
        g.wait_for_timeout(500)
        check("2D plan replaces 3D", g.is_visible("#flat .plan") and not g.is_visible("#stage canvas"))
        g.click("[data-cam=flat]")

        # a judge's phone
        link = g.evaluate("import('/static/flex/app.js').then(m => m.app.link.link('waiting'))").replace(g.evaluate("new URL(document.baseURI).origin"), URL)
        link = URL + link[link.index("/v/"):]
        ph = page(390, 844)
        ph.goto(link)
        ph.wait_for_selector(".v-btns")
        ph.wait_for_timeout(700)
        ph.screenshot(path=OUT / "phone-vote.png")
        ph.click("[data-k=cold]")
        ph.wait_for_selector(".v-res")
        check("vote answered honestly", "Vote received" in ph.inner_text(".v-res"), ph.inner_text(".v-pill"))
        ph.click("[data-l=hi]")
        ph.wait_for_timeout(300)
        check("Hindi works", "वोट मिल गया" in ph.inner_text(".v-res"))
        ph.screenshot(path=OUT / "phone-answer-hindi.png")
        ph.click(".v-back")
        ph.click("[data-k=hot]")
        ph.wait_for_selector(".v-res")
        check("second vote refused", "no" in ph.get_attribute(".v-res", "class"))
        check("phone page fits", fits(ph))
        g.evaluate("location.hash = 'votes'")
        g.wait_for_timeout(800)
        check("the vote reaches the big screen", "from a phone" in g.inner_text("#vt-l"))

        # grid event, on a quiet day so that only our own request runs
        g.evaluate("location.hash = 'live'")
        g.select_option("#scen", "empty")
        g.wait_for_timeout(2500)
        g.evaluate("location.hash = 'flex'")
        g.wait_for_timeout(500)
        g.fill("#fx-kw", "40")
        g.click("#fx-form button")
        g.wait_for_timeout(900)
        check("impossible request is refused honestly", "Cannot be met" in g.inner_text("#fx-event"), g.inner_text("#fx-event h3"))
        g.screenshot(path=OUT / "grid-too-much.png")
        g.click("[data-e=reject]")
        g.wait_for_timeout(400)
        g.fill("#fx-kw", "2")
        g.click("#fx-form button")
        g.wait_for_timeout(900)
        g.click("[data-e=accept]")
        g.wait_for_selector("#fx-csv", timeout=60000)
        g.locator("#fx-event").scroll_into_view_if_needed()
        g.screenshot(path=OUT / "grid-report.png")
        check("event ends with a report", "Promise covered" in g.inner_text("#fx-rep"))

        # gateway
        g.evaluate("location.hash = 'link'")
        g.wait_for_timeout(500)
        g.click("#ig-go")
        g.wait_for_timeout(500)
        check("gateway accepts a good message", "Accepted" in g.inner_text("#ig-out"))
        g.fill("#ig-m", "{ nope")
        g.click("#ig-go")
        g.wait_for_timeout(300)
        check("gateway refuses a bad one", "Refused" in g.inner_text("#ig-out"))
        for v in ("lab", "data", "health", "link", "votes", "money"):
            g.evaluate(f"location.hash = '{v}'")
            g.wait_for_timeout(900)
            g.screenshot(path=OUT / f"{v}.png")
        for w, h in ((1366, 768), (1920, 1080), (820, 1180), (390, 844)):
            g.set_viewport_size(dict(width=w, height=h))
            bad = []
            for v in ("live", "flex", "lab", "data", "health", "link", "votes", "money"):
                g.evaluate(f"location.hash = '{v}'")
                g.wait_for_timeout(500)
                if not fits(g):
                    bad.append(v)
            check(f"no sideways scroll at {w}x{h}", not bad, bad or "")
            g.evaluate("location.hash = 'live'")
            g.wait_for_timeout(1800)
            g.screenshot(path=OUT / f"live-{w}.png")

        # no WebGL at all
        n = b.new_context(viewport=dict(width=1366, height=768)).new_page()
        n.add_init_script("HTMLCanvasElement.prototype.getContext = function () { return null; }")
        n.goto(URL)
        n.wait_for_selector("#boot", state="detached", timeout=60000)
        n.wait_for_timeout(800)
        check("works without WebGL", n.is_visible("#flat .plan"))
        check("no script errors", not errors, errors[:4])
        check("nothing loaded from other sites", not outside, outside[:4])
        b.close()
    print(f"{sum(results)} of {len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
