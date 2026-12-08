#!/usr/bin/env python3
"""Take fresh screenshots of the live apps for the project cards.

Run: python tools/shots.py   (needs playwright with chromium, and pillow)
A site that fails to load keeps its previous screenshot.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "assets" / "shots"

# Only cards whose "shot" in data/profile.json is {"live": true}; the others
# take the screenshot from their project's README (tools/build.py).
# id: (a text that shows the page has its data, extra wait in ms)
READY = {"gravity": ("Solar", 5000)}
LINES = json.loads((ROOT / "data" / "profile.json").read_text(encoding="utf-8"))["lines"]
SITES = {
    line["id"]: (line["live"] + "/", *READY.get(line["id"], ("", 3000)))
    for line in LINES
    if line.get("shot", {}).get("live")
}


def save(png: bytes, target: Path) -> None:
    im = Image.open(io.BytesIO(png)).convert("RGB").resize((1000, 625), Image.Resampling.LANCZOS)
    im.save(target, quality=72, optimize=True, progressive=True)


def main() -> int:
    failed = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH") or None,
            args=["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        for name, (url, ready_text, settle) in SITES.items():
            page = browser.new_page(viewport={"width": 1280, "height": 800}, color_scheme="dark")
            try:
                resp = page.goto(url, wait_until="networkidle", timeout=60_000)
                if resp is None or resp.status >= 400:
                    raise RuntimeError(f"HTTP {resp.status if resp else '?'}")
                page.get_by_text(ready_text, exact=False).first.wait_for(timeout=45_000)
                page.wait_for_timeout(settle)
                save(page.screenshot(), SHOTS / f"{name}.jpg")
                print(f"{name}: updated")
            except (PlaywrightError, RuntimeError) as exc:
                failed.append(name)
                print(f"{name}: kept the previous screenshot ({exc})", file=sys.stderr)
            finally:
                page.close()
        browser.close()
    return 1 if SITES and len(failed) == len(SITES) else 0


if __name__ == "__main__":
    sys.exit(main())
