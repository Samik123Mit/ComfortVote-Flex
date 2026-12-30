"""Builds a server-free copy of the app into preview/dist: same screens, same Python engine, run in the browser by Pyodide."""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from comfortvote.flex.scenarios import SCENARIOS  # noqa: E402
from comfortvote.flex.session import FlexSession  # noqa: E402

SRC, OUT = ROOT / "comfortvote" / "static" / "flex", ROOT / "preview" / "dist"


def js(name, value):
    return f"export const {name} = {json.dumps(value, ensure_ascii=False)};\n"


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC, OUT, ignore=shutil.ignore_patterns("vote.html", "LICENSE*"))
    shutil.copy(ROOT / "preview" / "backend.js", OUT / "backend.js")
    for f in ("LICENSE-three", "LICENSE-manrope"):
        shutil.copy(SRC / "vendor" / f"{f}.txt", OUT / "vendor" / f"{f}.txt")
    html = (OUT / "index.html").read_text(encoding="utf-8").replace('"three": "/static/flex/', '"three": "./').replace("/static/flex/", "")
    html = html.replace("<!doctype html>", "<!DOCTYPE html>")
    (OUT / "index.html").write_text(html, encoding="utf-8")
    py = {"__init__.py": ""} | {f"flex/{f.name}": f.read_text(encoding="utf-8") for f in sorted((ROOT / "comfortvote" / "flex").glob("*.py")) if f.name != "strategies.py"}
    titles = {k: dict(title=v["title"], text=v["text"]) for k, v in SCENARIOS.items() if not v.get("hidden")}
    validation = json.loads((ROOT / "docs" / "validation.json").read_text(encoding="utf-8"))
    (OUT / "bundle.js").write_text(js("FILES", py) + js("SCENARIOS", titles) + js("VALIDATION", validation), encoding="utf-8")
    s, rec = FlexSession("grid"), []
    for _ in range(27):
        rec.append(json.loads(json.dumps(s.state())))
        s.step()
    (OUT / "recording.js").write_text(js("RECORDING", rec), encoding="utf-8")
    print("Built", OUT, f"{sum(f.stat().st_size for f in OUT.rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
