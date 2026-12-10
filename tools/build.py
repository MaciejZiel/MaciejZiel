#!/usr/bin/env python3
"""Draw the profile's departure boards and refresh the upstream list.

Every board is an SVG of LED dots: text is set in a 5x7 dot font drawn as
round-capped zero-length strokes on the same grid as the unlit dots, so no
font file is needed and GitHub's image proxy renders it the same everywhere.

Run: python tools/build.py [--offline]
Live data (app status, PyPI release, PR states) is cached in data/state.json,
so an offline run, or a failed request, reuses the last known values.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DATA = json.loads((ROOT / "data" / "profile.json").read_text(encoding="utf-8"))
STATE_FILE = ROOT / "data" / "state.json"

BG = "#090c0b"
FRAME = "#111613"
EDGE = "#26302b"
UNLIT = "#161e1a"
TEXT = "#f3f5f1"
MUTED = "#8b9991"
LIME = "#c8f958"
GOLD = "#f2d76b"
CORAL = "#f07887"

# 5x7 dot font. Narrow glyphs set their own width; an 8-row glyph carries an
# accent in a row above the cap height.
FONT_SRC = r"""
A .###. #...# #...# ##### #...# #...# #...#
B ####. #...# #...# ####. #...# #...# ####.
C .###. #...# #.... #.... #.... #...# .###.
D ####. #...# #...# #...# #...# #...# ####.
E ##### #.... #.... ####. #.... #.... #####
F ##### #.... #.... ####. #.... #.... #....
G .###. #...# #.... #.### #...# #...# .####
H #...# #...# #...# ##### #...# #...# #...#
I ### .#. .#. .#. .#. .#. ###
J ..### ...#. ...#. ...#. ...#. #..#. .##..
K #...# #..#. #.#.. ##... #.#.. #..#. #...#
L #.... #.... #.... #.... #.... #.... #####
M #...# ##.## #.#.# #.#.# #...# #...# #...#
N #...# #...# ##..# #.#.# #..## #...# #...#
O .###. #...# #...# #...# #...# #...# .###.
P ####. #...# #...# ####. #.... #.... #....
Q .###. #...# #...# #...# #.#.# #..#. .##.#
R ####. #...# #...# ####. #.#.. #..#. #...#
S .#### #.... #.... .###. ....# ....# ####.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
U #...# #...# #...# #...# #...# #...# .###.
V #...# #...# #...# #...# #...# .#.#. ..#..
W #...# #...# #...# #.#.# #.#.# #.#.# .#.#.
X #...# #...# .#.#. ..#.. .#.#. #...# #...#
Y #...# #...# .#.#. ..#.. ..#.. ..#.. ..#..
Z ##### ....# ...#. ..#.. .#... #.... #####
Ń ...#. #...# #...# ##..# #.#.# #..## #...# #...#
Ł .#... .#... .#.#. .##.. ##... .#... .####
0 .###. #...# #..## #.#.# ##..# #...# .###.
1 ..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.
2 .###. #...# ....# ...#. ..#.. .#... #####
3 ##### ...#. ..#.. ...#. ....# #...# .###.
4 ...#. ..##. .#.#. #..#. ##### ...#. ...#.
5 ##### #.... ####. ....# ....# #...# .###.
6 ..##. .#... #.... ####. #...# #...# .###.
7 ##### ....# ...#. ..#.. .#... .#... .#...
8 .###. #...# #...# .###. #...# #...# .###.
9 .###. #...# #...# .#### ....# ...#. .##..
. .. .. .. .. .. ## ##
, .. .. .. .. ## .# #.
: .. ## ## .. ## ## ..
· . . . # . . .
- .... .... .... #### .... .... ....
→ ..... ..#.. ...#. ##### ...#. ..#.. .....
/ ....# ...#. ...#. ..#.. .#... .#... #....
+ ..... ..#.. ..#.. ##### ..#.. ..#.. .....
# .#.#. .#.#. ##### .#.#. ##### .#.#. .#.#.
( ..# .#. #.. #.. #.. .#. ..#
) #.. .#. ..# ..# ..# .#. #..
% ##... ##..# ...#. ..#.. .#... #..## ...##
! # # # # # . #
' # # . . . . .
$ ..#.. .#### #.#.. .###. ..#.# ####. ..#..
_ ..... ..... ..... ..... ..... ..... #####
= ..... ..... ##### ..... ##### ..... .....
> #.... .#... ..#.. ...#. ..#.. .#... #....
"""
FONT: dict[str, list[str]] = {}
for _line in FONT_SRC.strip().splitlines():
    _char, *_rows = _line.split()
    FONT[_char] = _rows
FONT[" "] = ["..."] * 7


def glyph(ch: str) -> list[str]:
    return FONT.get(ch.upper(), FONT.get(ch, FONT["·"]))


def width(text: str, scale: int = 1) -> int:
    """Width in grid columns."""
    if not text:
        return 0
    return (sum(len(glyph(c)[-1]) + 1 for c in text) - 1) * scale


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class Board:
    """A framed LED panel; positions are grid columns and rows."""

    def __init__(self, w: int, rows: int, pitch: float = 3.0, pad: int = 16, title: str = "", reveal: bool = False):
        self.w, self.p, self.pad, self.rows = w, pitch, pad, rows
        self.cols = int((w - 2 * pad - 2 * 8) // pitch)
        self.ox = (w - self.cols * pitch) / 2
        self.oy = pad + 8
        self.h = int(round(self.oy + rows * pitch + 8 + pad))
        self.title = title
        self.body: list[str] = []
        self.css: list[str] = []
        self.defs: list[str] = []
        self.over: list[str] = []
        self.reveal = reveal
        self._ids = 0

    def uid(self, prefix: str) -> str:
        self._ids += 1
        return f"{prefix}{self._ids}"

    def x(self, col: float) -> float:
        return self.ox + col * self.p + self.p / 2

    def y(self, row: float) -> float:
        return self.oy + row * self.p + self.p / 2

    def dots(self, text: str, col: float, row: float, scale: int = 1) -> list[tuple[float, float]]:
        out = []
        cx = col
        for ch in text:
            g = glyph(ch)
            top = row - (len(g) - 7) * scale
            for gy, line in enumerate(g):
                for gx, c in enumerate(line):
                    if c == "#":
                        out.append((cx + gx * scale, top + gy * scale))
            cx += (len(g[-1]) + 1) * scale
        return out

    def path(self, pts, color: str, r: float, attrs: str = "") -> str:
        d = "".join(f"M{self.x(c):.1f} {self.y(rw):.1f}h0" for c, rw in pts)
        return (
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{2 * r:.2f}" '
            f'stroke-linecap="round"{attrs}/>'
        )

    def text(self, text: str, col: float, row: float, color: str, scale: int = 1, align: str = "left") -> str:
        if align == "right":
            col = col - width(text, scale) + 1
        elif align == "center":
            col = round(col - width(text, scale) / 2)
        if col < 0 or col + width(text, scale) > self.cols:
            raise ValueError(f"{text!r} does not fit on the board ({col}..{col + width(text, scale)} of {self.cols})")
        r = self.p * (0.43 if scale == 1 else 0.40 * scale)
        return self.path(self.dots(text, col, row, scale), color, r)

    def rule(self, row: int, col0: int = 0, col1: int | None = None, color: str = EDGE) -> str:
        col1 = self.cols - 1 if col1 is None else col1
        return self.path([(c, row) for c in range(col0, col1 + 1, 2)], color, self.p * 0.3)

    def badge(self, code: str, col: int, row: int, color: str, w: int = 23) -> str:
        x = self.ox + col * self.p
        y = self.oy + (row - 2) * self.p
        rect = (
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w * self.p:.1f}" height="{11 * self.p:.1f}" '
            f'rx="{self.p * 1.6:.1f}" fill="{color}"/>'
        )
        inner = col + (w - width(code)) // 2
        return rect + self.path(self.dots(code, inner, row), BG, self.p * 0.43)

    def lamp(self, col: int, row: int, color: str, blink: bool = True) -> str:
        cls = ' class="blink"' if blink else ""
        self.over.append(
            f'<circle{cls} cx="{self.x(col):.1f}" cy="{self.y(row + 3):.1f}" '
            f'r="{self.p * 1.25:.1f}" fill="{color}"/>'
        )
        return ""

    def group(self, parts: list[str], cls: str = "", style: str = "") -> str:
        c = f' class="{cls}"' if cls else ""
        s = f' style="{style}"' if style else ""
        return f"<g{c}{s}>" + "".join(parts) + "</g>"

    def add(self, *parts: str) -> None:
        self.body.extend(parts)

    def anim(self, parts: list[str], cls: str, style: str = "") -> None:
        """Animated content: the glow is drawn once inside, the animation runs outside it."""
        s = f' style="{style}"' if style else ""
        self.over.append(f'<g class="{cls}"{s}><g filter="url(#glow)">' + "".join(parts) + "</g></g>")

    def svg(self, alt: str) -> str:
        p = self.p
        px, py = self.ox, self.oy
        pw, ph = self.cols * p, self.rows * p
        base_css = f"""
.blink{{animation:blink 1.6s steps(1) infinite}}
@keyframes blink{{50%{{opacity:.15}}}}
.boot{{animation:boot .9s linear both}}
@keyframes boot{{0%{{opacity:0}}35%{{opacity:1}}48%{{opacity:.25}}62%,100%{{opacity:1}}}}
.sweep{{animation:sweep 7s cubic-bezier(.45,0,.55,1) infinite}}
@keyframes sweep{{0%{{transform:translateY(-40px)}}60%,100%{{transform:translateY({ph + 40:.0f}px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.tick{{transform:none!important}}.fail{{opacity:0!important}}.pass{{opacity:1!important}}}}
"""
        sweep = (
            f'<g clip-path="url(#panel)"><rect class="sweep" x="{px:.1f}" y="{py - 40:.1f}" '
            f'width="{pw:.1f}" height="40" fill="url(#sweepfill)"/></g>'
        )
        return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(alt)}">
<title>{esc(alt)}</title>
<defs>
<pattern id="grid" x="{px:.2f}" y="{py:.2f}" width="{p}" height="{p}" patternUnits="userSpaceOnUse"><circle cx="{p / 2}" cy="{p / 2}" r="{p * 0.3:.2f}" fill="{UNLIT}"/></pattern>
<clipPath id="panel"><rect x="{px - 2:.1f}" y="{py - 2:.1f}" width="{pw + 4:.1f}" height="{ph + 4:.1f}" rx="6"/></clipPath>
<linearGradient id="sweepfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{LIME}" stop-opacity="0"/><stop offset=".85" stop-color="{LIME}" stop-opacity=".05"/><stop offset="1" stop-color="{LIME}" stop-opacity="0"/></linearGradient>
<filter id="glow" x="-2%" y="-10%" width="104%" height="120%"><feGaussianBlur stdDeviation="{p * 0.55:.2f}" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
{''.join(self.defs)}
</defs>
<style>{base_css}{''.join(self.css)}</style>
<rect x="1" y="1" width="{self.w - 2}" height="{self.h - 2}" rx="16" fill="{FRAME}" stroke="{EDGE}" stroke-width="2"/>
<rect x="{px - 8:.1f}" y="{py - 8:.1f}" width="{pw + 16:.1f}" height="{ph + 16:.1f}" rx="10" fill="{BG}"/>
<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="url(#grid)"/>
<g filter="url(#glow)">{''.join(self.body)}</g>
{''.join(self.over)}
{sweep}
</svg>
"""


# ---------------------------------------------------------------- live data


def fetch(url: str, token: str | None = None, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-readme-builder"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def refresh_state(offline: bool) -> dict:
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    state.setdefault("live", {})
    state.setdefault("prs", {})
    if offline:
        return state
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    for line in DATA["lines"]:
        if "live" in line:
            ok = False
            for _ in range(2):
                try:
                    status, _body = fetch(line["live"] + "/", timeout=15)
                    ok = status < 400
                except (urllib.error.URLError, TimeoutError, OSError):
                    ok = False
                if ok:
                    break
            state["live"][line["id"]] = ok
        if "pypi" in line:
            try:
                _s, body = fetch(f"https://pypi.org/pypi/{line['pypi']}/json")
                info = json.loads(body)
                releases = sum(1 for files in info["releases"].values() if files)
                state["pypi"] = {"latest": info["info"]["version"], "releases": releases}
            except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError):
                pass
    refresh_metrics(state)
    known ={f"{u['repo']}#{u['number']}" for u in DATA["upstream"]}
    try:
        q = "author:MaciejZiel+type:pr+is:public"
        _s, body = fetch(f"https://api.github.com/search/issues?q={q}&per_page=100", token)
        for item in json.loads(body)["items"]:
            repo = item["repository_url"].split("/repos/", 1)[1]
            if repo.split("/")[0] in DATA["exclude_owners"]:
                continue
            key = f"{repo}#{item['number']}"
            if key not in known:
                state.setdefault("discovered", {})[key] = {"title": item["title"]}
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError):
        pass
    for key in known & set(state.get("discovered", {})):
        del state["discovered"][key]
    for key in sorted(known | set(state.get("discovered", {}))):
        repo, number = key.split("#")
        try:
            _s, body = fetch(f"https://api.github.com/repos/{repo}/pulls/{number}", token)
            pr = json.loads(body)
            state["prs"][key] = "merged" if pr.get("merged_at") else pr["state"]
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError):
            pass
    return state


def get_json(url: str):
    _s, body = fetch(url, timeout=20)
    return json.loads(body)


def sun_distance_au(day: dt.date) -> float:
    """Earth-Sun distance from the Astronomical Almanac's low-precision formula (good to ~0.0001 AU)."""
    n = (day - dt.date(2000, 1, 1)).days - 0.5
    g = math.radians((357.529 + 0.98560028 * n) % 360)
    return 1.00014 - 0.01671 * math.cos(g) - 0.00014 * math.cos(2 * g)


def refresh_metrics(state: dict) -> None:
    """One real number per app, read from its public API. A failed request keeps the last value."""
    metrics = state.setdefault("metrics", {})
    now = dt.datetime.now(dt.timezone.utc)
    sources = {line["id"]: line for line in DATA["lines"]}
    errors = (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError, TypeError, IndexError)

    if "queryguard" in sources:
        try:
            d = get_json(f"https://pypistats.org/api/packages/{sources['queryguard']['pypi']}/recent")
            metrics["queryguard"] = {"downloads": int(d["data"]["last_month"]), "at": now.isoformat()}
        except errors:
            pass
    if "undercut" in sources:
        try:
            base = sources["undercut"]["live"]
            d = get_json(base + "/api/v1/dashboard/")
            m = {"races": int(d["counts"]["races"]), "at": now.isoformat()}
            metrics["undercut"] = m
            nxt = d.get("next_race") or {}
            if nxt.get("race_start_utc"):
                m["next"] = nxt["race_start_utc"]
            standings = d.get("driver_standings") or {}
            top = standings.get("entries") or []
            if top and top[0].get("code") and standings.get("season"):
                m["leader"] = top[0]["code"]
                m["season"] = standings["season"]
                cal = get_json(base + "/api/v1/calendar/")
                m["season_over"] = (
                    cal.get("year") == m["season"]
                    and bool(cal.get("rounds"))
                    and all(r.get("status") in ("completed", "cancelled") for r in cal["rounds"])
                )
        except errors:
            pass
    if "contrail" in sources:
        try:
            d = get_json(sources["contrail"]["live"] + "/api/v1/status")
            metrics["contrail"] = {"ok": bool(d["ok"]), "aircraft": int(d["aircraft"]), "at": now.isoformat()}
        except errors:
            pass
    if "reroute" in sources:
        try:
            base = sources["reroute"]["live"]
            vehicles = get_json(base + "/api/vehicles")["features"]
            m = {
                "vehicles": sum(1 for v in vehicles if not v["properties"].get("is_stale")),
                "at": now.isoformat(),
            }
            metrics["reroute"] = m
            punct = get_json(base + "/api/punctuality")
            obs = sum(row["observations"] for row in punct["lines"])
            if obs:
                m["on_time"] = sum(row["on_time_share"] * row["observations"] for row in punct["lines"]) / obs
                m["window_min"] = int(punct["window_minutes"])
        except errors:
            pass


def refresh_shots() -> None:
    """Take each card's screenshot from its project's README, when that file changed.

    Cards marked live are refreshed by tools/shots.py instead.
    """
    try:
        from PIL import Image
    except ImportError:
        print("pillow is missing; keeping the screenshots", file=sys.stderr)
        return
    import hashlib
    import io

    stamps_file = ROOT / "data" / "shots.json"
    stamps = json.loads(stamps_file.read_text(encoding="utf-8")) if stamps_file.exists() else {}
    for line in DATA["lines"]:
        src = line.get("shot", {})
        if "repo" not in src:
            continue
        url = f"https://raw.githubusercontent.com/{src['repo']}/HEAD/{src['path']}"
        try:
            _s, body = fetch(url)
        except (urllib.error.URLError, TimeoutError, OSError):
            continue
        digest = hashlib.sha256(body).hexdigest()
        target = ASSETS / "shots" / f"{line['id']}.jpg"
        if stamps.get(line["id"]) == digest and target.exists():
            continue
        try:
            im = Image.open(io.BytesIO(body)).convert("RGB")
        except (OSError, ValueError) as exc:  # PIL.UnidentifiedImageError is an OSError
            print(f"{line['id']}: cannot read {src['path']} ({exc}); keeping the old shot", file=sys.stderr)
            continue
        w, h = im.size
        if h * 16 > w * 10:  # taller than 16:10: keep the top
            im = im.crop((0, 0, w, w * 10 // 16))
        elif h * 16 < w * 10:  # wider: keep the middle
            nw = h * 16 // 10
            im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        im.resize((1000, 625), Image.Resampling.LANCZOS).save(target, quality=72, optimize=True, progressive=True)
        stamps[line["id"]] = digest
    stamps_file.write_text(json.dumps(stamps, indent=2, sort_keys=True) + "\n")


def md_escape(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", text)


def fit(text: str, cols: int) -> str:
    """Cut a label from GitHub until it fits in cols grid columns."""
    while text and width(text) > cols:
        text = text[:-1].rstrip(" -.")
    return text


def upstream_entries(state: dict) -> list[dict]:
    entries = []
    for u in DATA["upstream"]:
        key = f"{u['repo']}#{u['number']}"
        entries.append({**u, "key": key, "state": state["prs"].get(key, "open")})
    known = {e["key"] for e in entries}
    for key, info in state.get("discovered", {}).items():
        if key in known:
            continue
        repo, number = key.split("#")
        entries.append(
            {
                "repo": repo,
                "number": int(number),
                "project": repo.split("/")[1].upper(),
                "result": "",
                "text": md_escape(info["title"].rstrip(".")),
                "key": key,
                "state": state["prs"].get(key, "open"),
            }
        )
    return [e for e in entries if e["state"] != "closed"]


# ------------------------------------------------------------------- boards


def status_of(line: dict, state: dict, short: bool = False) -> tuple[str, str]:
    if "pypi" in line:
        latest = state.get("pypi", {}).get("latest", "")
        return ("V" + latest.upper(), LIME) if latest and not short else ("", LIME)
    m = state.get("metrics", {}).get(line["id"], {})
    fresh = "at" in m and (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(m["at"])).days < 2
    up = state["live"].get(line["id"], True) and (m.get("ok", True) or not fresh)
    return ("LIVE", LIME) if up else ("DELAYED", GOLD)


def grouped(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def local_time(iso: str) -> str:
    at = dt.datetime.fromisoformat(iso)
    try:
        from zoneinfo import ZoneInfo

        at = at.astimezone(ZoneInfo("Europe/Warsaw"))
    except Exception:  # no tz database: say UTC instead
        return at.strftime("%H:%M UTC")
    return at.strftime("%H:%M")


def metric_of(line: dict, state: dict, today: dt.date | None = None) -> tuple[str, tuple[str, ...], tuple[str, ...]] | None:
    """The app's number for its card: the value and two caption lines, each line given as
    alternatives from longest to shortest. None when there is nothing fresh to show."""
    lid = line["id"]
    today = today or dt.datetime.now(dt.timezone.utc).date()
    if lid == "gravity":
        date = f"{today.day} {today.strftime('%b %Y').upper()}"
        return f"{sun_distance_au(today):.3f} AU", ("EARTH TO THE SUN",), (f"ON {date}", date)
    m = state.get("metrics", {}).get(lid)
    if not m:
        return None
    if (today - dt.datetime.fromisoformat(m["at"]).date()).days > 3:
        return None
    checked = (f"CHECKED AT {local_time(m['at'])}", f"AT {local_time(m['at'])}")
    if lid == "queryguard":
        return grouped(m["downloads"]), ("DOWNLOADS FROM PYPI", "PYPI DOWNLOADS", "DOWNLOADS"), ("IN THE LAST 30 DAYS", "IN 30 DAYS", "/ 30 DAYS", "/MO")
    if lid == "undercut":
        if m.get("next"):
            days = (dt.datetime.fromisoformat(m["next"].replace("Z", "+00:00")).date() - today).days
        else:
            days = -1
        if days >= 0:
            nxt = "NEXT GP TODAY" if days == 0 else "NEXT GP TOMORROW" if days == 1 else f"NEXT GP IN {days} DAYS"
            second: tuple[str, ...] = (nxt,)
        elif m.get("leader"):
            title = "CHAMPION" if m.get("season_over") else "LEADER"
            second = (f"{m['season']} {title} {m['leader']}", f"{title} {m['leader']}")
        else:
            second = ("SINCE 1950",)
        return grouped(m["races"]), ("F1 RACES IN THE DATA", "F1 RACES"), second
    if lid == "contrail":
        if not m["ok"] or m["aircraft"] < 100:
            return None
        return grouped(m["aircraft"]), ("AIRCRAFT IN THE AIR", "AIRCRAFT"), checked
    if lid == "reroute":
        second = (
            (f"{round(m['on_time'] * 100)}% ON TIME, LAST {window(m['window_min'])}", f"{round(m['on_time'] * 100)}% ON TIME")
            if "on_time" in m and "window_min" in m
            else checked
        )
        return grouped(m["vehicles"]), ("VEHICLES ON THE MAP", "VEHICLES"), second
    return None


def window(minutes: int) -> str:
    return f"{minutes // 60}H" if minutes >= 60 and minutes % 60 == 0 else f"{minutes} MIN"


def metric_line(metric: tuple[str, tuple[str, ...], tuple[str, ...]]) -> tuple[str, ...]:
    """The metric on one line, longest wording first."""
    big, first, second = metric
    return tuple(dict.fromkeys(f"{big} {a}{'' if b.startswith('/M') else ' '}{b}" for a in first for b in second))


def shortenings(parts: list[str]) -> tuple[str, ...]:
    """'A · B · C', then 'A · B', then 'A'."""
    return tuple(" · ".join(parts[:n]) for n in range(len(parts), 0, -1))


def pick(options: tuple[str, ...], cols: int) -> str:
    """The longest alternative that fits, else the shortest cut to fit."""
    for text in options:
        if width(text) <= cols:
            return text
    words = options[-1].split()
    while len(words) > 1 and width(" ".join(words)) > cols:
        words.pop()
    return fit(" ".join(words).rstrip(" ·"), cols)


def ticker_text(entries: list[dict]) -> str:
    parts = []
    for e in entries:
        if e.get("kind") == "list":
            continue
        result = e["result"] if "→" in e["result"] else ("MERGED" if e["state"] == "merged" else "")
        parts.append(f"{e['project']} {result}".strip())
    seen, uniq = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return "UPSTREAM FIXES · " + " · ".join(uniq) + " · "


def ticker(b: Board, text: str, row: int, color: str, col0: int = 0) -> None:
    w = width(text) + 6
    steps = w
    dur = steps * 0.07
    pts = b.dots(text, col0, row) + b.dots(text, col0 + w, row)
    b.css.append(
        f".tick{{animation:tick {dur:.1f}s steps({steps}) infinite}}"
        f"@keyframes tick{{to{{transform:translateX(-{w * b.p:.1f}px)}}}}"
    )
    clip = b.uid("tk")
    y0 = b.oy + (row - 1) * b.p
    b.defs.append(
        f'<clipPath id="{clip}"><rect x="{b.ox:.1f}" y="{y0:.1f}" width="{b.cols * b.p:.1f}" height="{9 * b.p:.1f}"/></clipPath>'
    )
    b.over.append(
        f'<g clip-path="url(#{clip})"><g class="tick"><g filter="url(#glow)">{b.path(pts, color, b.p * 0.43)}</g></g></g>'
    )


def hero(state: dict, entries: list[dict]) -> str:
    b = Board(840, 138, reveal=True)
    last = b.cols - 4
    head = [
        b.text(DATA["name"], 4, 5, TEXT, scale=2),
        b.text(DATA["city"], last, 5, LIME, align="right"),
        b.text("52.23N 21.01E", last, 13, MUTED, align="right"),
        b.text(DATA["tagline"], 4, 26, MUTED),
    ]
    b.anim(head, "boot")
    b.add(b.rule(38, 4, last))
    b.anim(
        [b.text("LINE", 4, 44, MUTED), b.text("DESTINATION", 32, 44, MUTED), b.text("STATUS", last, 44, MUTED, align="right")],
        "boot",
        "animation-delay:.15s",
    )
    for i, line in enumerate(DATA["lines"]):
        row = 57 + i * 13
        status, color = status_of(line, state)
        parts = [b.badge(line["code"], 4, row, line["color"]), b.text(line["name"], 32, row, TEXT)]
        parts.append(b.text(status, last, row, color, align="right"))
        if "live" in line:
            b.lamp(last - width(status) - 4, row, color)
        b.anim(parts, "boot", f"animation-delay:{0.3 + i * 0.12:.2f}s")
    b.add(b.rule(124, 4, last))
    ticker(b, ticker_text(entries), 129, LIME, 4)
    return b.svg(alt_hero(state))


def hero_mobile(state: dict, entries: list[dict]) -> str:
    b = Board(400, 176, pitch=2.5, pad=12)
    last = b.cols - 3
    b.anim(
        [
            b.text(DATA["first"], 3, 5, TEXT, scale=2),
            b.text(DATA["last"], 3, 23, TEXT, scale=2),
            b.text(DATA["city"], 3, 43, LIME),
            b.text(DATA["role"], 3, 53, MUTED),
            b.text(DATA["motto"], 3, 63, MUTED),
        ],
        "boot",
    )
    b.add(b.rule(75, 3, last))
    for i, line in enumerate(DATA["lines"]):
        row = 83 + i * 13
        status, color = status_of(line, state, short=True)
        parts = [b.badge(line["code"], 3, row, line["color"], w=21), b.text(line["name"], 28, row, TEXT)]
        if "live" in line:
            b.lamp(last - 1, row, color)
        b.anim(parts, "boot", f"animation-delay:{0.2 + i * 0.12:.2f}s")
    b.add(b.rule(150, 3, last))
    ticker(b, ticker_text(entries), 158, LIME, 3)
    return b.svg(alt_hero(state))


def alt_hero(state: dict) -> str:
    lines = []
    for line in DATA["lines"]:
        status, _ = status_of(line, state)
        lines.append(f"{line['name'].title()} ({status.lower()})")
    return (
        "Departure board: Maciej Zieliński, Python backend engineer in Warsaw. Lines: "
        + ", ".join(lines)
        + ". A ticker scrolls through upstream fixes."
    )


def banner(title: str, sub: str, name: str, short: str = "") -> None:
    b = Board(840, 16, pad=8)
    last = b.cols - 4
    b.add(b.text(title, 4, 1, TEXT, scale=2))
    b.add(b.text(sub, last, 5, LIME, align="right"))
    (ASSETS / f"{name}.svg").write_text(b.svg(f"{title.title()}: {sub.lower()}"), encoding="utf-8")
    m = Board(400, 22, pitch=2.5, pad=8)
    m.add(m.text(title, 3, 1, TEXT, scale=2))
    m.add(m.text(pick((sub, short or sub), m.cols - 6), 3, 17, LIME))
    (ASSETS / f"{name}-mobile.svg").write_text(m.svg(f"{title.title()}: {sub.lower()}"), encoding="utf-8")


def wrap(text: str, cols: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if width(trial) <= cols or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def place_shot(b: Board, line: dict, col: int, top: float, cols: int, rows: float) -> None:
    """The app's screenshot in a rounded frame; the image is cropped to fill the box."""
    data = base64.b64encode((ASSETS / "shots" / f"{line['id']}.jpg").read_bytes()).decode()
    x, y, w, h = b.ox + col * b.p, top, cols * b.p, rows * b.p
    clip = b.uid("shot")
    b.defs.append(f'<clipPath id="{clip}"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="6"/></clipPath>')
    b.over.append(
        f'<image href="data:image/jpeg;base64,{data}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'preserveAspectRatio="xMidYMid slice" clip-path="url(#{clip})"/>'
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="6" fill="none" '
        f'stroke="{line["color"]}" stroke-opacity=".55" stroke-width="1.5"/>'
    )


def card_alt(line: dict, state: dict) -> str:
    alt = f"{line['name'].title()}: {line['about'].lower().replace(' · ', ', ')}."
    metric = metric_of(line, state)
    if metric:
        big, first, second = metric
        alt += f" {big} {first[0].lower()}, {second[0].lower()}."
    if (ASSETS / "shots" / f"{line['id']}.jpg").exists():
        alt += " Screenshot of the app."
    return alt


def project_card(line: dict, state: dict, flip: bool = False) -> str:
    """Board on one side, the app's screenshot on the other; the app's number under its name."""
    has_shot = (ASSETS / "shots" / f"{line['id']}.jpg").exists()
    if not has_shot:
        print(f"{line['id']}: no screenshot yet; drawing the card without one", file=sys.stderr)
    b = Board(840, 96)
    shot_cols = 144 if has_shot else 0
    gap = 8 if has_shot else 0
    if flip and has_shot:
        tx, tend, sx = 4 + shot_cols + gap, b.cols - 4, 4
    else:
        tx, tend, sx = 4, b.cols - 4 - shot_cols - gap, b.cols - 4 - shot_cols
    room = tend - tx
    status, color = status_of(line, state)
    b.add(b.badge(line["code"], tx, 4, line["color"]))
    b.add(b.text(status, tend, 4, color, align="right"))
    if "live" in line:
        b.lamp(tend - width(status) - 4, 4, color)
    b.add(b.text(fit(line["name"], room), tx, 19, TEXT))
    metric = metric_of(line, state)
    b.add(b.text(pick(shortenings(line["about"].split(" · ")), room), tx, 31, MUTED))
    if line.get("stack"):
        b.add(b.text(pick(shortenings(line["stack"]), room), tx, 41, line["color"]))
    if metric:
        big, first, second = metric
        b.add(b.rule(52, tx, tend))
        b.add(b.text(fit(big, room // 2), tx, 59, line["color"], scale=2))
        b.add(b.text(pick(first, room), tx, 78, TEXT))
        b.add(b.text(pick(second, room), tx, 87, MUTED))
    if has_shot:
        h = shot_cols * 10 / 16
        place_shot(b, line, sx, b.oy + (b.rows - h) * b.p / 2, shot_cols, h)
    return b.svg(card_alt(line, state))


def b_cols_mobile() -> int:
    return Board(400, 1, pitch=2.5, pad=12).cols


def project_card_mobile(line: dict, state: dict) -> str:
    """Phone version: name, a wide crop of the screenshot, then the number."""
    has_shot = (ASSETS / "shots" / f"{line['id']}.jpg").exists()
    metric = metric_of(line, state)
    shot_rows = 60 if has_shot else 0
    below = 16 + shot_rows + (6 if has_shot else 0)
    stacked = False
    if metric:
        room = b_cols_mobile() - 3 - 3 - width(fit(metric[0], 70), 2) - 8
        stacked = width(metric[1][-1]) > room or width(metric[2][-1]) > room
    b = Board(400, below + (31 if stacked else 22 if metric else 10), pitch=2.5, pad=12)
    last = b.cols - 3
    status, color = status_of(line, state)
    b.add(b.badge(line["code"], 3, 3, line["color"], w=21), b.text(fit(line["name"], last - 36), 28, 3, TEXT))
    if "live" in line:
        b.lamp(last - 1, 3, color)
    else:
        b.add(b.text(status, last, 3, color, align="right"))
    if has_shot:
        place_shot(b, line, 3, b.oy + 16 * b.p, last - 2, shot_rows)
    if metric:
        big, first, second = metric
        big = fit(big, 70)
        b.add(b.text(big, 3, below, line["color"], scale=2))
        room = last - 3 - width(big, 2) - 8
        if width(first[-1]) <= room and width(second[-1]) <= room:
            b.add(b.text(pick(first, room), last, below, TEXT, align="right"))
            b.add(b.text(pick(second, room), last, below + 9, MUTED, align="right"))
        else:  # no room beside the number: one line under it
            b.add(b.text(pick(metric_line(("", first, second)), last - 3).strip(), 3, below + 18, TEXT))
    else:
        b.add(b.text(fit(line["about"].split(" · ")[0], last - 3), 3, below, MUTED))
    return b.svg(card_alt(line, state))


def queryguard_card(line: dict, state: dict) -> str:
    """The pretix run that led to pretix#6856, played on the board."""
    b = Board(840, 122)
    last = b.cols - 4
    status, color = status_of(line, state)
    b.add(b.badge(line["code"], 4, 4, line["color"]))
    b.add(b.text(line["name"], 32, 4, TEXT))
    b.add(b.text(status, last, 4, color, align="right"))
    metric = metric_of(line, state)
    about_room = last - 32
    abouts = (line["about"], line["about"].split(" · ")[-1])
    about = abouts[-1]
    if metric:
        downloads = metric_line(metric)[-1]
        found = False
        for about in abouts:
            for downloads in metric_line(metric):
                if width(about) + 12 + width(downloads) <= about_room:
                    found = True
                    break
            if found:
                break
        b.add(b.text(downloads, last, 15, line["color"], align="right"))
        about_room -= width(downloads) + 12
    b.add(b.text(pick((about,), about_room), 32, 15, MUTED))
    b.add(b.rule(25, 4, last))
    b.css.append(
        ".fail{animation:fail 11s infinite}"
        "@keyframes fail{0%,46%{opacity:1}48%{opacity:.2}50%,100%{opacity:0}}"
        ".pass{opacity:0;animation:pass 11s infinite}"
        "@keyframes pass{0%,50%{opacity:0}52%{opacity:1}54%{opacity:.3}56%,96%{opacity:1}100%{opacity:0}}"
        ".bar{transform-box:fill-box;transform-origin:left center;animation:bar 11s infinite}"
        "@keyframes bar{0%{transform:scaleX(0)}16%,100%{transform:scaleX(1)}}"
    )
    b.add(b.text("$ PYTEST TESTS/API/TEST_ORDERS.PY", 4, 31, MUTED))
    b.add(b.text("QUERIES FOR 2 · 5 · 10 · 50 ORDERS", 4, 72, MUTED))
    fail = [
        b.text("FAILED  N+1 DETECTED", 4, 42, CORAL, scale=2),
        b.text("ORDER.EVENT WAS LAZY-LOADED ONCE PER ORDER", 4, 61, TEXT),
    ]
    passed = [
        b.text("PASSED", 4, 42, LIME, scale=2),
        b.text("QUERY COUNT NO LONGER GROWS · PRETIX#6856", 4, 61, TEXT),
    ]
    bx = 18
    scale_cols = 140 / 367
    for i, (orders, queries) in enumerate([(2, 31), (5, 52), (10, 87), (50, 367)]):
        row = 84 + i * 9
        b.add(b.text(str(orders), 4, row, TEXT))
        n = max(2, round(queries * scale_cols))
        pts = [(bx + c, row + r) for c in range(n) for r in range(1, 6)]
        fail.append(f'<g class="bar" style="animation-delay:{i * 0.18:.2f}s">{b.path(pts, CORAL, b.p * 0.43)}</g>')
        fail.append(b.text(str(queries), bx + n + 3, row, CORAL))
        m = round(25 * scale_cols)
        passed.append(b.path([(bx + c, row + r) for c in range(m) for r in range(1, 6)], LIME, b.p * 0.43))
        passed.append(b.text("25", bx + m + 3, row, LIME))
    passed.append(b.text("367 → 25", last, 84, LIME, scale=3, align="right"))
    passed.append(b.text("QUERIES FOR 50 ORDERS", last, 109, MUTED, align="right"))
    b.anim(fail, "fail")
    b.anim(passed, "pass")
    return b.svg(
        "pytest-queryguard on the board: a test of pretix's organizer-level order list fails with an N+1 "
        "(Order.event loaded once per order; 2, 5, 10 and 50 orders cost 31, 52, 87 and 367 queries), "
        "then passes after the fix with 25 queries at every size. Fixed upstream in pretix#6856."
    )


def queryguard_card_mobile(line: dict, state: dict) -> str:
    """Phone version of the pretix run: the same two states on a narrow board."""
    b = Board(400, 120, pitch=2.5, pad=12)
    last = b.cols - 3
    b.add(b.badge(line["code"], 3, 3, line["color"], w=21), b.text(fit(line["name"], last - 28), 28, 3, TEXT))
    b.css.append(
        ".fail{animation:fail 11s infinite}"
        "@keyframes fail{0%,46%{opacity:1}48%{opacity:.2}50%,100%{opacity:0}}"
        ".pass{opacity:0;animation:pass 11s infinite}"
        "@keyframes pass{0%,50%{opacity:0}52%{opacity:1}54%{opacity:.3}56%,96%{opacity:1}100%{opacity:0}}"
        ".bar{transform-box:fill-box;transform-origin:left center;animation:bar 11s infinite}"
        "@keyframes bar{0%{transform:scaleX(0)}16%,100%{transform:scaleX(1)}}"
    )
    b.add(b.rule(15, 3, last))
    b.add(b.text("$ PYTEST TEST_ORDERS.PY", 3, 20, MUTED))
    fail = [
        b.text("FAILED", 3, 31, CORAL, scale=2),
        b.text("N+1", last, 38, CORAL, align="right"),
        b.text("ONE QUERY PER ORDER", 3, 50, TEXT),
    ]
    passed = [
        b.text("PASSED", 3, 31, LIME, scale=2),
        b.text("PRETIX#6856", last, 38, LIME, align="right"),
        b.text("QUERY COUNT STAYS FLAT", 3, 50, TEXT),
    ]
    b.add(b.text("ORDERS", 3, 62, MUTED), b.text("QUERIES", last, 62, MUTED, align="right"))
    bx = 18
    scale_cols = 96 / 367
    for i, (orders, queries) in enumerate([(2, 31), (5, 52), (10, 87), (50, 367)]):
        row = 73 + i * 9
        b.add(b.text(str(orders), 3, row, TEXT))
        n = max(2, round(queries * scale_cols))
        fail.append(f'<g class="bar" style="animation-delay:{i * 0.18:.2f}s">{b.path([(bx + c, row + r) for c in range(n) for r in range(1, 6)], CORAL, b.p * 0.43)}</g>')
        fail.append(b.text(str(queries), last, row, CORAL, align="right"))
        m = round(25 * scale_cols)
        passed.append(b.path([(bx + c, row + r) for c in range(m) for r in range(1, 6)], LIME, b.p * 0.43))
        passed.append(b.text("25", last, row, LIME, align="right"))
    metric = metric_of(line, state)
    if metric:
        b.add(b.rule(106, 3, last))
        b.add(b.text(pick(metric_line(metric), last - 3), 3, 112, line["color"]))
    b.anim(fail, "fail")
    b.anim(passed, "pass")
    return b.svg(
        "pytest-queryguard: a test of pretix's organizer-level order list fails with an N+1 "
        "(2, 5, 10 and 50 orders cost 31, 52, 87 and 367 queries), then passes after the fix "
        "with 25 queries at every size. Fixed upstream in pretix#6856."
    )


def depot_board(mobile: bool = False) -> str:
    """Smaller repos, one row each."""
    items = DATA.get("depot", [])
    alt = "Also in the depot: " + "; ".join(f"{d['name'].lower()}, {d['about'].lower()}" for d in items) + "."
    if mobile:
        b = Board(400, 16 + len(items) * 21, pitch=2.5, pad=12)
        last = b.cols - 3
        b.add(b.text("ALSO IN THE DEPOT", 3, 3, MUTED))
        for i, d in enumerate(items):
            row = 16 + i * 21
            b.add(b.text(fit(d["name"], last - 3), 3, row, TEXT))
            b.add(b.text(pick(shortenings(d["about"].split(" · ")), last - 3), 3, row + 9, MUTED))
        return b.svg(alt)
    b = Board(840, 24 + len(items) * 10)
    last = b.cols - 4
    b.add(b.text("ALSO IN THE DEPOT", 4, 4, MUTED), b.rule(14, 4, last))
    for i, d in enumerate(items):
        row = 20 + i * 10
        b.add(b.text(fit(d["name"], 76), 4, row, TEXT))
        b.add(b.text(pick(shortenings(d["about"].split(" · ")), last - 84), 84, row, MUTED))
    return b.svg(alt)


def upstream_board(entries: list[dict], mobile: bool = False) -> str:
    rows = [e for e in entries if e.get("kind") != "list"]
    order = {f"{u['repo']}#{u['number']}": i for i, u in enumerate(DATA["upstream"])}
    rows.sort(key=lambda e: (e["state"] != "merged", order.get(e["key"], len(order))))
    lists = [e for e in entries if e.get("kind") == "list"]
    if lists:
        listed = sum(e["state"] == "merged" for e in lists)
        rows.append(
            {
                "project": "AWESOME LISTS",
                "result": f"{len(lists)} ENTRIES",
                "state": "merged" if listed else "open",
                "status": f"{listed} MERGED" if listed else "IN REVIEW",
            }
        )
    if mobile:
        step = 22
        b = Board(400, len(rows) * step, pitch=2.5, pad=12)
        last = b.cols - 3
        for i, e in enumerate(rows):
            row = 3 + i * step
            merged = e["state"] == "merged"
            st, color = ("MERGED", LIME) if merged else ("IN REVIEW", GOLD)
            st = e.get("status", st)
            label = fit(e["project"], last - width(st) - 8)
            part = [b.text(label, 3, row, TEXT), b.text(st, last, row, color, align="right")]
            if e["result"]:
                part.append(b.text(fit(e["result"], last - 3), 3, row + 10, MUTED))
            b.add(*part)
        return b.svg(alt_upstream(rows))
    step = 10
    b = Board(840, 28 + len(rows) * step)
    last = b.cols - 4
    b.add(b.text("PROJECT", 4, 4, MUTED), b.text("RESULT", 108, 4, MUTED), b.text("STATUS", last, 4, MUTED, align="right"))
    b.add(b.rule(15, 4, last))
    for i, e in enumerate(rows):
        row = 21 + i * step
        merged = e["state"] == "merged"
        st, color = ("MERGED", LIME) if merged else ("IN REVIEW", GOLD)
        st = e.get("status", st)
        label = fit(e["project"], 100)
        result = fit(e["result"], last - width(st) - 8 - 108)
        parts = [b.text(label, 4, row, TEXT), b.text(result, 108, row, MUTED if not merged else TEXT)]
        parts.append(b.text(st, last, row, color, align="right"))
        b.lamp(last - width(st) - 4, row, color, blink=not merged)
        b.add(*parts)
    return b.svg(alt_upstream(rows))


def alt_upstream(rows: list[dict]) -> str:
    items = [
        f"{e['project'].title()} {e['result'].lower()} ({e.get('status', 'merged' if e['state'] == 'merged' else 'in review').lower()})"
        for e in rows
    ]
    return "Arrivals board of upstream pull requests: " + "; ".join(items) + "."


# ------------------------------------------------------------------- readme


def upstream_markdown(entries: list[dict]) -> str:
    def item(e: dict) -> str:
        repo, n = e["repo"], e["number"]
        label = repo.split("/")[1]
        return f"- [{label} #{n}](https://github.com/{repo}/pull/{n}): {e['text']}."

    merged = [e for e in entries if e["state"] == "merged"]
    review = [e for e in entries if e["state"] != "merged"]
    out = ["**Merged**", ""] + [item(e) for e in merged] + ["", "**In review**", ""] + [item(e) for e in review]
    return "\n".join(out)


def write_readme(entries: list[dict]) -> None:
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    block = "<!-- upstream:start -->\n" + upstream_markdown(entries) + "\n<!-- upstream:end -->"
    text = re.sub(r"<!-- upstream:start -->.*?<!-- upstream:end -->", lambda _m: block, text, flags=re.S)
    readme.write_text(text, encoding="utf-8")


def main() -> None:
    offline = "--offline" in sys.argv
    state = refresh_state(offline)
    if not offline:
        refresh_shots()
    entries = upstream_entries(state)
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "hero.svg").write_text(hero(state, entries), encoding="utf-8")
    (ASSETS / "hero-mobile.svg").write_text(hero_mobile(state, entries), encoding="utf-8")
    flip = True
    for line in DATA["lines"]:
        if line["id"] == "queryguard":
            svg, mobile = queryguard_card(line, state), queryguard_card_mobile(line, state)
        else:
            flip = not flip
            svg, mobile = project_card(line, state, flip), project_card_mobile(line, state)
        (ASSETS / f"line-{line['id']}.svg").write_text(svg, encoding="utf-8")
        (ASSETS / f"line-{line['id']}-mobile.svg").write_text(mobile, encoding="utf-8")
    (ASSETS / "depot.svg").write_text(depot_board(), encoding="utf-8")
    (ASSETS / "depot-mobile.svg").write_text(depot_board(mobile=True), encoding="utf-8")
    (ASSETS / "upstream.svg").write_text(upstream_board(entries), encoding="utf-8")
    (ASSETS / "upstream-mobile.svg").write_text(upstream_board(entries, mobile=True), encoding="utf-8")
    banner("LINES", "WHAT I BUILD AND RUN", "banner-lines")
    banner("ARRIVALS", "MY FIXES IN OTHER PROJECTS", "banner-upstream", "FIXES IN OTHER PROJECTS")
    banner("TERMINUS", "THANKS FOR RIDING", "banner-end")
    write_readme(entries)
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
