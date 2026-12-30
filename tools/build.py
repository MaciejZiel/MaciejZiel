#!/usr/bin/env python3
"""Draw the profile's departure boards and refresh the upstream list.

Every board is an SVG of LED dots: text is set in a 5x7 dot font drawn as
round-capped zero-length strokes on the same grid as the unlit dots, so no
font file is needed and GitHub's image proxy renders it the same everywhere.

The whole README is generated: the lines are my pinned repositories, the
numbers come from each app's public API, and pull requests, issues and
answers are found on GitHub and Stack Overflow. data/profile.json only holds
the look (codes, colours, wording) and the hand-written PR results.

Run: python tools/build.py [--offline]
Live data is cached in data/state.json, so an offline run, or a failed
request, reuses the last known values.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import random
import re
import sys
import urllib.error
import urllib.parse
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
MINT = "#7be4b8"
# For pinned repositories that data/profile.json has no colour for.
AUTO_COLORS = ["#f5a97f", "#9ad1d4", "#b8e986", "#f3a6c8"]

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

    def __init__(
        self,
        w: int,
        rows: int,
        pitch: float = 3.0,
        pad: int = 16,
        reveal: bool = False,
        sweep: bool = True,
        radius: int = 16,
    ):
        self.w, self.p, self.pad, self.rows = w, pitch, pad, rows
        self.cols = int((w - 2 * pad - 2 * 8) // pitch)
        self.ox = (w - self.cols * pitch) / 2
        self.oy = pad + 8
        self.h = int(round(self.oy + rows * pitch + 8 + pad))
        self.sweep, self.radius = sweep, radius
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
            ""
            if not self.sweep
            else f'<g clip-path="url(#panel)"><rect class="sweep" x="{px:.1f}" y="{py - 40:.1f}" '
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
<rect x="1" y="1" width="{self.w - 2}" height="{self.h - 2}" rx="{self.radius}" fill="{FRAME}" stroke="{EDGE}" stroke-width="2"/>
<rect x="{px - 8:.1f}" y="{py - 8:.1f}" width="{pw + 16:.1f}" height="{ph + 16:.1f}" rx="10" fill="{BG}"/>
<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="url(#grid)"/>
<g filter="url(#glow)">{''.join(self.body)}</g>
{''.join(self.over)}
{sweep}
</svg>
"""


# ---------------------------------------------------------------- live data

GH = "https://api.github.com"
ERRORS = (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError, TypeError, IndexError)


def fetch(url: str, token: str | None = None, timeout: int = 20, data: bytes | None = None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-readme-builder"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def get_json(url: str, token: str | None = None):
    _s, body = fetch(url, token)
    return json.loads(body)


def search(query: str, token: str | None) -> list[dict]:
    q = urllib.parse.quote(query)
    return get_json(f"{GH}/search/issues?q={q}&per_page=100", token)["items"]


def outside() -> str:
    """Search qualifiers that leave out my own repositories and organisations."""
    return " ".join(f"-user:{o}" for o in DATA["exclude_owners"])


def repo_of(item: dict) -> str:
    return item["repository_url"].split("/repos/", 1)[1]


def refresh_github(state: dict, token: str | None) -> None:
    """Pinned repositories, other public repositories, links, issues and answers.
    Each part keeps its last value when its request fails."""
    g = state.setdefault("github", {})
    login = DATA["login"]
    if token:
        query = (
            '{ user(login: "%s") { websiteUrl pinnedItems(first: 6, types: REPOSITORY) { nodes { ... on Repository '
            "{ name nameWithOwner url homepageUrl description pushedAt } } } } }" % login
        )
        try:
            _s, body = fetch(f"{GH}/graphql", token, data=json.dumps({"query": query}).encode())
            user = json.loads(body)["data"]["user"]
            g["pinned"] = [
                {
                    "name": n["name"],
                    "repo": n["nameWithOwner"],
                    "url": n["url"],
                    "homepage": n.get("homepageUrl") or "",
                    "description": n.get("description") or "",
                    "pushed": n.get("pushedAt") or "",
                }
                for n in user["pinnedItems"]["nodes"]
                if n
            ]
            if user.get("websiteUrl"):
                g["website"] = user["websiteUrl"]
        except ERRORS:
            pass
    try:
        repos = get_json(f"{GH}/users/{login}/repos?per_page=100&type=owner&sort=pushed", token)
        g["repos"] = [
            {
                "name": r["name"],
                "url": r["html_url"],
                "homepage": r.get("homepage") or "",
                "description": r.get("description") or "",
            }
            for r in repos
            if not r["fork"] and not r["archived"] and not r["private"]
        ]
    except ERRORS:
        pass
    try:
        g["social"] = [[a["provider"], a["url"]] for a in get_json(f"{GH}/users/{login}/social_accounts", token)]
    except ERRORS:
        pass
    releases = g.setdefault("releases", {})
    for line in lines(state):
        if "pypi" in line or "live" in line:
            continue
        try:
            releases[line["repo"]] = get_json(f"{GH}/repos/{line['repo']}/releases/latest", token)["tag_name"]
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                releases.pop(line["repo"], None)
        except ERRORS:
            pass
    try:
        g["issues"] = [
            {"repo": repo_of(i), "number": i["number"], "title": i["title"], "url": i["html_url"]}
            for i in search(f"author:{login} type:issue {outside()}", token)
        ]
    except ERRORS:
        pass
    try:
        g["comments"] = [
            {"repo": repo_of(i), "number": i["number"], "title": i["title"], "url": i["html_url"]}
            for i in search(f"commenter:{login} type:issue -author:{login} {outside()}", token)
        ]
    except ERRORS:
        pass
    so = DATA.get("stackoverflow_user")
    if so:
        try:
            se = "https://api.stackexchange.com/2.3"
            answers = [
                a for a in get_json(f"{se}/users/{so}/answers?site=stackoverflow&pagesize=100")["items"] if a["score"] >= 0
            ]
            titles = {}
            if answers:
                ids = ";".join(str(a["question_id"]) for a in answers)
                titles = {q["question_id"]: q["title"] for q in get_json(f"{se}/questions/{ids}?site=stackoverflow&pagesize=100")["items"]}
            g["answers"] = [
                {
                    "title": html.unescape(titles.get(a["question_id"], "a question")),
                    "url": f"https://stackoverflow.com/a/{a['answer_id']}",
                    "score": a["score"],
                }
                for a in answers
            ]
        except ERRORS:
            pass


def is_app(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    return host.endswith(DATA["app_domain"])


def lines(state: dict) -> list[dict]:
    """The board's lines: my pinned repositories, styled by data/profile.json."""
    styles = DATA["styles"]
    pinned = state.get("github", {}).get("pinned") or [
        {"name": s["repo"].split("/")[1], "repo": s["repo"], "url": f"https://github.com/{s['repo']}", "homepage": "", "description": ""}
        for s in styles.values()
        if "repo" in s and not s.get("featured")
    ]
    # A featured app leads the board even though its private repository can't be pinned.
    featured = {name: s for name, s in styles.items() if s.get("featured")}
    pinned = [
        {"name": s["repo"].split("/")[1], "repo": s["repo"], "url": s["live"], "homepage": s["live"], "description": ""}
        for s in featured.values()
    ] + [p for p in pinned if p["name"].lower() not in featured]
    out = []
    for i, p in enumerate(pinned):
        st = styles.get(p["name"].lower(), {})
        name = st.get("name") or p["name"].upper().replace("_", " ")
        line = {
            "id": st.get("id") or p["name"].lower(),
            "repo": p["repo"],
            "url": p["url"],
            "name": name,
            "code": st.get("code") or re.sub(r"[^A-Z0-9]", "", name)[:3],
            "color": st.get("color") or AUTO_COLORS[i % len(AUTO_COLORS)],
            "about": st.get("about") or p["description"].rstrip(".").upper(),
            "pushed": p.get("pushed", ""),
        }
        live = st.get("live") or (p["homepage"] if is_app(p["homepage"]) else "")
        if live:
            line["live"] = live.rstrip("/")
        if st.get("pypi"):
            line["pypi"] = st["pypi"]
        line["link"] = line.get("live") or p["url"]
        out.append(line)
    return out


def depot(state: dict) -> list[dict]:
    """My other public repositories, most recently pushed first."""
    g = state.get("github", {})
    taken = {line["repo"].split("/")[1].lower() for line in lines(state)}
    skip = {n.lower() for n in DATA["depot_exclude"]} | taken
    return [r for r in g.get("repos", []) if r["name"].lower() not in skip][: DATA.get("depot_size", 6)]


def contacts(state: dict) -> list[tuple[str, str]]:
    g = state.get("github", {})
    out = []
    site = g.get("website") or DATA.get("website")
    if site:
        out.append(("PORTFOLIO", site if site.startswith("http") else f"https://{site}"))
    social = g.get("social", [])
    if isinstance(social, dict):  # older state.json
        social = list(social.items())
    for provider, url in social:
        if provider == "generic":
            host = (urllib.parse.urlparse(url).hostname or "LINK").removeprefix("www.")
            provider = host.split(".")[0]
        out.append((provider.upper(), urllib.parse.quote(url, safe=":/@")))
    if DATA.get("email"):
        out.append(("EMAIL", f"mailto:{DATA['email']}"))
    return out


def pr_result(title: str, body: str) -> str:
    """A short result for the board, from the numbers in the description or else the title."""
    m = re.search(r"(\d[\d,]*)\s*(?:→|->|to)\s*(\d[\d,]*)\s+quer", body or "", re.I)
    if m:
        return f"{m[1].replace(',', '')}→{m[2].replace(',', '')} QUERIES"
    return re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", title).upper()


def check_live(url: str) -> bool:
    for _ in range(2):
        try:
            status, _body = fetch(url + "/", timeout=15)
            if status < 400:
                return True
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
    return False


def refresh_state(offline: bool) -> dict:
    state = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
    state.setdefault("live", {})
    state.setdefault("prs", {})
    state.setdefault("pr_info", {})
    if not isinstance(state.get("pypi"), dict) or "latest" in state["pypi"]:
        state["pypi"] = {}
    if offline:
        return state
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    refresh_github(state, token)
    current = lines(state)
    for line in current:
        if "live" in line:
            state["live"][line["id"]] = check_live(line["live"])
        if "pypi" in line:
            try:
                info = get_json(f"https://pypi.org/pypi/{line['pypi']}/json")
                state["pypi"][line["pypi"]] = info["info"]["version"]
            except ERRORS:
                pass
    refresh_metrics(state, current)
    known = {f"{u['repo']}#{u['number']}" for u in DATA["upstream"]}
    try:
        for item in search(f"author:{DATA['login']} type:pr is:public {outside()}", token):
            key = f"{repo_of(item)}#{item['number']}"
            if key not in known:
                state.setdefault("discovered", {})[key] = {"title": item["title"]}
    except ERRORS:
        pass
    for key in known & set(state.get("discovered", {})):
        del state["discovered"][key]
    for key in sorted(known | set(state.get("discovered", {}))):
        repo, number = key.split("#")
        try:
            pr = get_json(f"{GH}/repos/{repo}/pulls/{number}", token)
            state["prs"][key] = "merged" if pr.get("merged_at") else pr["state"]
            if pr["state"] == "open":
                state.setdefault("approved", {})[key] = is_approved(get_json(f"{GH}/repos/{repo}/pulls/{number}/reviews?per_page=100", token))
            else:
                state.get("approved", {}).pop(key, None)
            state["pr_info"][key] = {"title": pr["title"], "result": pr_result(pr["title"], pr.get("body") or "")}
        except ERRORS:
            pass
    return state


def is_approved(reviews: list[dict]) -> bool:
    """Approved when some reviewer's latest verdict is an approval and none asks for changes."""
    latest: dict[str, str] = {}
    for r in reviews:
        if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[(r.get("user") or {}).get("login", "")] = r["state"]
    return "APPROVED" in latest.values() and "CHANGES_REQUESTED" not in latest.values()


def sun_distance_au(day: dt.date) -> float:
    """Earth-Sun distance from the Astronomical Almanac's low-precision formula (good to ~0.0001 AU)."""
    n = (day - dt.date(2000, 1, 1)).days - 0.5
    g = math.radians((357.529 + 0.98560028 * n) % 360)
    return 1.00014 - 0.01671 * math.cos(g) - 0.00014 * math.cos(2 * g)


def refresh_metrics(state: dict, current: list[dict]) -> None:
    """One real number per app, read from its public API. A failed request keeps the last value."""
    metrics = state.setdefault("metrics", {})
    now = dt.datetime.now(dt.timezone.utc)
    sources = {line["id"]: line for line in current}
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
        entries.append({**u, "key": key, "state": state["prs"].get(key, "open"), "approved": state.get("approved", {}).get(key, False)})
    known = {e["key"] for e in entries}
    for key, info in state.get("discovered", {}).items():
        if key in known:
            continue
        repo, number = key.split("#")
        extra = state.get("pr_info", {}).get(key, {})
        entry = {
            "repo": repo,
            "number": int(number),
            "project": repo.split("/")[1].upper(),
            "result": extra.get("result", ""),
            "text": md_escape(info["title"].rstrip(".")),
            "key": key,
            "state": state["prs"].get(key, "open"),
            "approved": state.get("approved", {}).get(key, False),
        }
        if repo.split("/")[1].lower().startswith("awesome"):
            entry["kind"] = "list"
        entries.append(entry)
    return [e for e in entries if e["state"] != "closed"]


# ------------------------------------------------------------------- boards


def status_of(line: dict, state: dict, short: bool = False) -> tuple[str, str]:
    if "pypi" in line:
        latest = state.get("pypi", {}).get(line["pypi"], "")
        return ("V" + latest.upper(), LIME) if latest and not short else ("", LIME)
    if "live" in line:
        m = state.get("metrics", {}).get(line["id"], {})
        fresh = "at" in m and (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(m["at"])).days < 2
        up = state["live"].get(line["id"], True) and (m.get("ok", True) or not fresh)
        return ("LIVE", LIME) if up else ("DELAYED", GOLD)
    tag = state.get("github", {}).get("releases", {}).get(line["repo"])
    if tag:
        return (tag.upper() if tag[:1] in "vV" else "V" + tag.upper(), LIME)
    return ("SOURCE", MUTED)


def updated(line: dict, today: dt.date | None = None) -> tuple[str, ...]:
    """When the repository last got a push, for a line with no live number."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    days = (today - dt.datetime.fromisoformat(line["pushed"].replace("Z", "+00:00")).date()).days
    when = "TODAY" if days <= 0 else "YESTERDAY" if days == 1 else f"{days} DAYS AGO"
    short = "TODAY" if days <= 0 else f"{days}D AGO"
    return (f"LAST PUSH {when}", f"PUSHED {when}", f"PUSHED {short}", short)


def now_text(line: dict, state: dict, cols: int) -> str:
    metric = metric_of(line, state)
    if cols <= 0:
        return ""
    if not metric:
        return pick(updated(line), cols) if line.get("pushed") else ""
    big, first, _second = metric
    options = tuple(f"{big} {f}" for f in first) + (big,)
    return pick(options, cols) if width(big) <= cols else ""


def hero(state: dict, entries: list[dict]) -> str:
    current = lines(state)
    rule = 57 + len(current) * 13 + 2
    b = Board(840, rule + 14, reveal=True)
    last = b.cols - 4
    head = [
        b.text(DATA["name"], 4, 5, TEXT, scale=2),
        b.text(DATA["city"], last, 5, LIME, align="right"),
        b.text("52.23N 21.01E", last, 13, MUTED, align="right"),
        b.text(DATA["tagline"], 4, 26, MUTED),
    ]
    b.anim(head, "boot")
    b.add(b.rule(38, 4, last))
    name_room = min(max((width(line["name"]) for line in current), default=60), 110)
    now_col = 32 + name_room + 7
    b.anim(
        [
            b.text("LINE", 4, 44, MUTED),
            b.text("DESTINATION", 32, 44, MUTED),
            b.text("NOW", now_col, 44, MUTED),
            b.text("STATUS", last, 44, MUTED, align="right"),
        ],
        "boot",
        "animation-delay:.15s",
    )
    for i, line in enumerate(current):
        row = 57 + i * 13
        status, color = status_of(line, state)
        right = last - width(status) - (8 if "live" in line else 0) - 6
        parts = [b.badge(line["code"], 4, row, line["color"]), b.text(fit(line["name"], name_room), 32, row, TEXT)]
        now = now_text(line, state, right - now_col)
        if now:
            parts.append(b.text(now, now_col, row, line["color"]))
        parts.append(b.text(status, last, row, color, align="right"))
        if "live" in line:
            b.lamp(last - width(status) - 4, row, color)
        b.anim(parts, "boot", f"animation-delay:{0.3 + i * 0.12:.2f}s")
    b.add(b.rule(rule, 4, last))
    ticker(b, ticker_text(entries), rule + 5, LIME, 4)
    return b.svg(alt_hero(state))


def hero_mobile(state: dict, entries: list[dict]) -> str:
    current = lines(state)
    step = 20
    rule = 83 + len(current) * step - 2
    b = Board(400, rule + 26, pitch=2.5, pad=12)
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
    for i, line in enumerate(current):
        row = 83 + i * step
        status, color = status_of(line, state)
        parts = [b.badge(line["code"], 3, row, line["color"], w=21), b.text(fit(line["name"], last - 36), 28, row, TEXT)]
        now = now_text(line, state, last - 28 - width(status) - (8 if "live" in line else 0) - 6)
        if now:
            parts.append(b.text(now, 28, row + 9, line["color"]))
        parts.append(b.text(status, last, row + 9, color, align="right"))
        if "live" in line:
            b.lamp(last - width(status) - 4, row + 9, color)
        b.anim(parts, "boot", f"animation-delay:{0.2 + i * 0.12:.2f}s")
    b.add(b.rule(rule, 3, last))
    ticker(b, ticker_text(entries), rule + 8, LIME, 3)
    return b.svg(alt_hero(state))


def alt_hero(state: dict) -> str:
    items = []
    for line in lines(state):
        status, _ = status_of(line, state)
        metric = metric_of(line, state)
        now = f", {metric[0]} {metric[1][0].lower()}" if metric else ""
        items.append(f"{line['repo'].split('/')[1]} ({status.lower()}{now})")
    role = DATA["role"].lower()
    return (
        f"Departure board: {DATA['name'].title()}, {role[:1].upper() + role[1:]} in {DATA['city'].title()}. Lines: "
        + "; ".join(items)
        + ". A ticker scrolls through upstream fixes."
    )


def button(text: str, color: str = TEXT, code: str = "", code_color: str = "", arrow: bool = True) -> str:
    """A small LED plate used as a link."""
    pitch, pad = 2.5, 4
    label = f"{text} →" if arrow else text
    badge = width(code) + 6 if code else 0
    cols = 3 + (badge + 4 if code else 0) + width(label) + 3
    w = int(math.ceil(cols * pitch + 2 * pad + 16))
    b = Board(w, 11, pitch=pitch, pad=pad, sweep=False, radius=10)
    col = 3
    if code:
        b.add(b.badge(code, col, 2, code_color or color, w=badge))
        col += badge + 4
    b.add(b.text(label, col, 2, color))
    return b.svg(text.title() if not code else f"{text.title()} ({code})")


def scroller(b: Board, rows: list[str], top: int, step: int, visible: int, seconds: float = 1.6) -> None:
    """Rows drawn from row 0 that scroll up without end inside a window of `visible` rows."""
    if len(rows) <= visible:
        b.over.append(f'<g filter="url(#glow)" transform="translate(0 {top * b.p:.1f})">{"".join(rows)}</g>')
        return
    span = len(rows) * step
    clip = b.uid("sc")
    b.defs.append(
        f'<clipPath id="{clip}"><rect x="{b.ox:.1f}" y="{b.oy + (top - 1) * b.p:.1f}" '
        f'width="{b.cols * b.p:.1f}" height="{(visible * step - 1) * b.p:.1f}"/></clipPath>'
    )
    b.css.append(
        f".roll{{animation:roll {len(rows) * seconds:.1f}s steps({span}) infinite}}"
        f"@keyframes roll{{to{{transform:translateY(-{span * b.p:.1f}px)}}}}"
    )
    content = f'<g filter="url(#glow)">{"".join(rows)}</g>'
    # The start of the list follows its end, so the jump back to the top can't be seen.
    again = f'<g filter="url(#glow)" transform="translate(0 {span * b.p:.1f})">{"".join(rows[:visible + 1])}</g>'
    b.over.append(
        f'<g clip-path="url(#{clip})"><g transform="translate(0 {top * b.p:.1f})"><g class="roll">{content}{again}</g></g></g>'
    )


def upstream_board(entries: list[dict], mobile: bool = False) -> str:
    prs = [e for e in entries if e.get("kind") != "list"]
    order = {f"{u['repo']}#{u['number']}": i for i, u in enumerate(DATA["upstream"])}
    rows = sorted((e for e in prs if e["state"] == "merged"), key=lambda e: order.get(e["key"], len(order)))
    foot = []
    lists = [e for e in entries if e.get("kind") == "list"]
    if lists:
        listed = sum(e["state"] == "merged" for e in lists)
        foot.append(
            {
                "project": "AWESOME LISTS",
                "result": f"{len(lists)} ENTRIES",
                "state": "merged" if listed else "open",
                "status": f"{listed} MERGED" if listed else "IN REVIEW",
            }
        )
    pending = [e for e in prs if e["state"] != "merged"]
    if pending:
        approved = sum(bool(e.get("approved")) for e in pending)
        foot.append(
            {
                "project": "IN REVIEW",
                "result": f"{len(pending)} OPEN PRS",
                "state": "open",
                "status": f"{approved} APPROVED" if approved else "OPEN",
                "color": MINT if approved else GOLD,
            }
        )
    title, sub = "ARRIVALS", "MY FIXES IN OTHER PROJECTS"
    alt = alt_upstream(rows + foot)
    if mobile:
        step, top, visible = 22, 34, 5
        shown = min(visible, len(rows))
        base = top + shown * step + 5
        b = Board(400, base + len(foot) * step - 4, pitch=2.5, pad=12)
        last = b.cols - 3
        b.add(b.text(title, 3, 3, TEXT, scale=2))
        b.add(b.text(pick((sub, "FIXES IN OTHER PROJECTS"), last - 3), 3, 21, LIME))

        def draw(e: dict, row: int) -> str:
            st, color = arrival_status(e)
            label = fit(e["project"], last - width(st) - 8)
            part = [b.text(label, 3, row, TEXT), b.text(st, last, row, color, align="right")]
            if e["result"]:
                part.append(b.text(pick((e["result"],), last - 3), 3, row + 10, MUTED))
            return "".join(part)

        scroller(b, [draw(e, i * step) for i, e in enumerate(rows)], top, step, visible)
        b.add(b.rule(base - 5, 3, last))
        b.add(*(draw(e, base + i * step) for i, e in enumerate(foot)))
        return b.svg(alt)
    step, top, visible = 10, 39, 8
    shown = min(visible, len(rows))
    base = top + shown * step + 5
    b = Board(840, base + len(foot) * step + 4)
    last = b.cols - 4
    b.add(b.text(title, 4, 2, TEXT, scale=2), b.text(sub, last, 9, LIME, align="right"))
    b.add(b.text("PROJECT", 4, 24, MUTED), b.text("RESULT", 108, 24, MUTED), b.text("STATUS", last, 24, MUTED, align="right"))
    b.add(b.rule(34, 4, last))

    def draw_wide(e: dict, row: int) -> str:
        merged = e["state"] == "merged"
        st, color = arrival_status(e)
        result = pick((e["result"],), last - width(st) - 8 - 108)
        lamp = f'<circle cx="{b.x(last - width(st) - 4):.1f}" cy="{b.y(row + 3):.1f}" r="{b.p * 1.25:.1f}" fill="{color}"/>'
        return "".join(
            [
                b.text(fit(e["project"], 100), 4, row, TEXT),
                b.text(result, 108, row, TEXT if merged else MUTED),
                b.text(st, last, row, color, align="right"),
                lamp,
            ]
        )

    scroller(b, [draw_wide(e, i * step) for i, e in enumerate(rows)], top, step, visible)
    b.add(b.rule(base - 4, 4, last))
    b.add(*(draw_wide(e, base + i * step) for i, e in enumerate(foot)))
    return b.svg(alt)


def arrival_status(e: dict) -> tuple[str, str]:
    st, color = ("MERGED", LIME) if e["state"] == "merged" else ("APPROVED", MINT) if e.get("approved") else ("IN REVIEW", GOLD)
    return e.get("status", st), e.get("color", color)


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
        return grouped(m["downloads"]), ("DOWNLOADS FROM PYPI", "PYPI DOWNLOADS", "DOWNLOADS", "DL/MO"), ("IN THE LAST 30 DAYS", "IN 30 DAYS", "/ 30 DAYS", "/MO")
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
        if not m["vehicles"]:
            return None  # the city's feed is down; "0 vehicles" says nothing about the app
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
    return tuple(
        dict.fromkeys(f"{big} {a}{'' if b.startswith('/M') else ' '}{b}" for a in first for b in second if "/" not in a)
    )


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
        if e.get("kind") == "list" or e["state"] != "merged":
            continue
        result = e["result"] if "→" in e["result"] else "MERGED"
        parts.append(f"{e['project']} {result}".strip())
    seen, uniq = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    pending = sum(e["state"] != "merged" for e in entries if e.get("kind") != "list")
    if pending:
        uniq.append(f"{pending} MORE IN REVIEW")
    return "MERGED UPSTREAM · " + " · ".join(uniq) + " · "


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


# --- Reroute: Warsaw drawn in dots
SKY, WALL, RED = "#24354f", "#35507a", CORAL
Dots = list[tuple[float, float]]


def block(col: int, base: int, w: int, h: int) -> Dots:
    return [(col + c, base - r) for c in range(w) for r in range(h)]


def palace(mid: int, base: int) -> Dots:
    """The Palace of Culture and Science: stepped wings, the tower and the spire."""
    out: Dots = []
    for half, bottom, top in ((22, 0, 9), (15, 9, 13), (8, 9, 34), (6, 34, 38), (4, 38, 42), (2, 42, 45), (0, 45, 54)):
        out += [(mid + c, base - r) for c in range(-half, half + 1) for r in range(bottom, top)]
    for side in (-22, -15, 15, 22):
        out += [(mid + side, base - r) for r in range(9, 17 if abs(side) == 15 else 12)]
    return out


def skyline(cols: int, base: int, mid: int) -> tuple[Dots, Dots, Dots]:
    """Far blocks, near blocks and lit windows. The seed is fixed, so the city never changes."""
    rng = random.Random(1945)
    far, near, windows = [], [], []
    for out, low, high in ((far, 14, 30), (near, 7, 19)):
        col = 0
        while col < cols:
            w = min(rng.randint(8, 17), cols - col)
            h = rng.randint(low, high)
            if abs(col + w / 2 - mid) < 34:
                h = min(h, 11)
            out += block(col, base, w, h)
            if out is near:
                windows += [
                    (col + c, base - r) for c in range(2, w - 1, 3) for r in range(3, h - 1, 3) if rng.random() < 0.45
                ]
            col += w + rng.randint(1, 3)
    windows += [(mid + c, base - r) for c in range(-6, 7, 3) for r in range(12, 33, 4) if rng.random() < 0.7]
    return far, near, windows


def vehicle(sections: int, long: int) -> tuple[Dots, Dots, Dots]:
    """A tram (several sections) or a bus (one): yellow above, red below, dark windows left unlit."""
    top: Dots = []
    bottom: Dots = []
    wheels: Dots = []
    for n in range(sections):
        x0 = n * (long + 1)
        for c in range(long):
            nose = (n == 0 and c == 0) or (n == sections - 1 and c == long - 1)
            for row in range(1 if nose else 0, 9):
                if row in (2, 3, 4) and c % 5 not in (0, 4) and 0 < c < long - 1:
                    continue
                (top if row < 6 else bottom).append((x0 + c, row))
        wheels += [(x0 + c + d, 9) for c in (3, long - 5) for d in (0, 1)]
    return top, bottom, wheels


def drive(b: Board, sections: int, long: int, row: int, seconds: float, right: bool, delay: float = 0) -> None:
    top, bottom, wheels = vehicle(sections, long)
    length = sections * (long + 1)
    name = b.uid("go")
    start, end = (-length, b.cols) if right else (b.cols, -length)
    b.css.append(
        f".{name}{{animation:{name} {seconds}s steps({b.cols + length}) infinite;animation-delay:{delay}s}}"
        f"@keyframes {name}{{from{{transform:translateX({start * b.p:.1f}px)}}to{{transform:translateX({end * b.p:.1f}px)}}}}"
        # Without animation the vehicle stands on the board instead of outside it.
        f"@media (prefers-reduced-motion:reduce){{.{name}{{transform:translateX({(b.cols // 3 if right else b.cols // 2) * b.p:.1f}px)}}}}"
    )
    dots = [
        b.path([(c, row + y) for c, y in part], color, b.p * 0.43)
        for part, color in ((top, GOLD), (bottom, RED), (wheels, MUTED))
    ]
    b.over.append(f'<g clip-path="url(#panel)"><g class="{name}"><g filter="url(#glow)">{"".join(dots)}</g></g></g>')


def city(b: Board, base: int, mid: int) -> None:
    far, near, windows = skyline(b.cols, base, mid)
    r = b.p * 0.4
    b.add(b.path(far, SKY, r), b.path(near, WALL, r), b.path(palace(mid, base), "#82b1ff", r))
    b.add(b.path(windows, GOLD, r))
    b.lamp(mid, base - 57, CORAL)


def reroute_card(line: dict, state: dict) -> str:
    b = Board(840, 126)
    last = b.cols - 4
    status, color = status_of(line, state)
    b.add(b.badge(line["code"], 4, 6, line["color"]), b.text(line["name"], 33, 3, TEXT, scale=2))
    b.add(b.text(status, last, 3, color, align="right"))
    b.lamp(last - width(status) - 4, 3, color)
    b.add(b.text("WARSAW TRAMS AND BUSES, LIVE IN 3D", 4, 24, TEXT))
    b.add(b.text("NEW POSITIONS EVERY 10 SECONDS", 4, 35, MUTED))
    metric = metric_of(line, state)
    if metric:
        big, first, second = metric
        b.add(b.text(f"{big} {pick(first, 80)}", last, 13, line["color"], align="right"))
        b.add(b.text(pick(second, last - 200), last, 35, MUTED, align="right"))
    city(b, 101, 132)
    b.add(b.rule(113, 0), b.rule(125, 0))
    drive(b, 3, 19, 103, 17, right=True)
    drive(b, 1, 25, 115, 12, right=False, delay=-5)
    return b.svg(alt_reroute(line, state))


def reroute_card_mobile(line: dict, state: dict) -> str:
    b = Board(400, 134, pitch=2.5, pad=12)
    last = b.cols - 3
    status, color = status_of(line, state)
    b.add(b.badge(line["code"], 3, 3, line["color"], w=21), b.text(line["name"], 28, 3, TEXT))
    b.add(b.text(status, last, 3, color, align="right"))
    b.lamp(last - width(status) - 4, 3, color)
    b.add(b.text("WARSAW TRAMS AND BUSES", 3, 18, TEXT), b.text("LIVE IN 3D", 3, 28, TEXT))
    metric = metric_of(line, state)
    if metric:
        b.add(b.text(pick(tuple(f"{metric[0]} {f}" for f in metric[1]), last - 3), 3, 40, line["color"]))
    city(b, 109, b.cols // 2)
    b.add(b.rule(121, 0), b.rule(133, 0))
    drive(b, 3, 19, 111, 12, right=True)
    drive(b, 1, 25, 123, 9, right=False, delay=-4)
    return b.svg(alt_reroute(line, state))


def alt_reroute(line: dict, state: dict) -> str:
    metric = metric_of(line, state)
    now = f" {metric[0]} {metric[1][0].lower()}." if metric else ""
    return (
        f"Reroute: Warsaw trams and buses, live on a 3D map, with new positions every 10 seconds.{now} "
        "The board shows the Palace of Culture and the city at night while a tram and a bus drive past."
    )


def alt_upstream(rows: list[dict]) -> str:
    items = [
        f"{e['project'].title()} {e['result'].lower()} ({e.get('status', 'merged' if e['state'] == 'merged' else 'in review').lower()})"
        for e in rows
    ]
    return "Arrivals board of upstream pull requests: " + "; ".join(items) + "."


# ------------------------------------------------------------------- readme


def upstream_markdown(entries: list[dict], state: dict) -> str:
    def item(e: dict) -> str:
        repo, n = e["repo"], e["number"]
        note = " Approved." if e.get("approved") and e["state"] != "merged" else ""
        return f"- [{repo.split('/')[1]} #{n}](https://github.com/{repo}/pull/{n}): {e['text']}.{note}"

    g = state.get("github", {})
    merged = [e for e in entries if e["state"] == "merged"]
    review = [e for e in entries if e["state"] != "merged" and e.get("kind") != "list"]
    out = ["**Merged**", ""] + [item(e) for e in merged]
    if review:
        q = urllib.parse.quote_plus(f"is:pr is:open is:public author:{DATA['login']} -user:{DATA['login']}")
        query = f"https://github.com/search?q={q}&type=pullrequests"
        out += ["", f"Plus [{len(review)} more in review]({query})."]
    issues = g.get("issues", [])
    if issues:
        out += ["", "**Issues I opened**", ""]
        for i in issues:
            key = f"{i['repo']}#{i['number']}"
            text = DATA.get("notes", {}).get(key) or md_escape(i["title"].rstrip("."))
            out.append(f"- [{i['repo'].split('/')[1]} #{i['number']}]({i['url']}): {text}.")
    comments = g.get("comments", [])
    if comments:
        out += ["", "**Analyses in other projects' issues**", ""]
        out += [f"- [{c['repo'].split('/')[1]} #{c['number']}]({c['url']}): {md_escape(c['title'].rstrip('.'))}." for c in comments]
    answers = g.get("answers", [])
    if answers:
        out += ["", "**Stack Overflow**", ""]
        out += [f"- [{md_escape(a['title'])}]({a['url']})" for a in answers]
    return "\n".join(out)


def picture(name: str, alt: str, href: str = "") -> str:
    img = (
        f'<picture>\n    <source media="(max-width: 600px)" srcset="./assets/{name}-mobile.svg" />\n'
        f'    <img src="./assets/{name}.svg" width="100%" alt="{esc(alt)}" />\n  </picture>'
    )
    if href:
        img = f'<a href="{esc(href)}">\n  {img}\n  </a>'
    return f'<p align="center">\n  {img}\n</p>'


def buttons(items: list[tuple[str, str, str]]) -> str:
    """items: (asset name, link, alt)."""
    links = [
        f'<a href="{esc(href)}"><img src="./assets/{name}.svg" height="40" alt="{esc(alt)}" /></a>' for name, href, alt in items
    ]
    return '<p align="center">\n  ' + "\n  ".join(links) + "\n</p>"


def write_buttons(state: dict) -> dict[str, list[tuple[str, str, str]]]:
    """Draw every link plate and return them grouped for the README."""
    out: dict[str, list[tuple[str, str, str]]] = {"lines": [], "contact": [], "depot": []}
    btn = ASSETS / "btn"
    btn.mkdir(exist_ok=True)
    for old in btn.glob("*.svg"):
        old.unlink()
    for line in lines(state):
        name = f"btn/line-{line['id']}"
        (ASSETS / f"{name}.svg").write_text(button(line["name"], TEXT, line["code"], line["color"]), encoding="utf-8")
        what = "Open the app" if "live" in line else "Open the repository"
        out["lines"].append((name, line["link"], f"{what}: {line['repo'].split('/')[1]}"))
    for name, label, _, _ in featured_links(state):
        (ASSETS / f"{name}.svg").write_text(button(label, "#82b1ff"), encoding="utf-8")
    for label, href in contacts(state):
        name = f"btn/contact-{label.lower()}"
        (ASSETS / f"{name}.svg").write_text(button(label, LIME), encoding="utf-8")
        out["contact"].append((name, href, {"LINKEDIN": "LinkedIn"}.get(label, label.title())))
    (ASSETS / "btn/depot.svg").write_text(button("ALSO ON GITHUB", MUTED, arrow=False), encoding="utf-8")
    for repo in depot(state):
        name = f"btn/repo-{re.sub(r'[^a-z0-9-]', '-', repo['name'].lower())}"
        (ASSETS / f"{name}.svg").write_text(button(repo["name"].upper(), TEXT), encoding="utf-8")
        href = repo["homepage"] if is_app(repo["homepage"]) else repo["url"]
        out["depot"].append((name, href, f"{repo['name']}: {repo['description']}"))
    return out


def featured_links(state: dict) -> list[tuple[str, str, str, str]]:
    """(asset name, label, link, alt) of the plates under the Reroute board."""
    line = next((x for x in lines(state) if x["id"] == "reroute"), None)
    if not line:
        return []
    return [
        ("btn/reroute-3d", "OPEN THE 3D MAP", line["live"] + "/3d", "Open Reroute's live 3D map of Warsaw"),
        ("btn/reroute-stops", "NEXT DEPARTURES", line["live"], "Open Reroute's departures: pick a stop and a line"),
    ]


def write_readme(state: dict, entries: list[dict], plates: dict) -> None:
    qg = next((line for line in lines(state) if line["id"] == "queryguard"), None)
    parts = [
        "<!-- Generated by tools/build.py; edit data/profile.json or the generator, not this file. -->",
        picture("hero", alt_hero(state)),
        buttons(plates["lines"]),
        buttons(plates["contact"]),
    ]
    reroute = next((line for line in lines(state) if line["id"] == "reroute"), None)
    if reroute:
        parts.append(picture("line-reroute", alt_reroute(reroute, state), reroute["live"] + "/3d"))
        parts.append(buttons([(name, href, alt) for name, _, href, alt in featured_links(state)]))
    if qg:
        parts.append(
            picture(
                "line-queryguard",
                "pytest-queryguard: a test of pretix's organizer-level order list fails with an N+1, "
                "then passes after the fix with 25 queries for 50 orders instead of 367.",
                qg["url"],
            )
        )
    parts.append(picture("upstream", alt_upstream_short(entries)))
    parts.append(
        "<details>\n  <summary>All pull requests, issues and answers, with links</summary>\n\n"
        + upstream_markdown(entries, state)
        + "\n\n</details>"
    )
    if plates["depot"]:
        depot_plates = [("btn/depot", f"https://github.com/{DATA['login']}?tab=repositories", "All repositories")]
        parts.append(buttons(depot_plates + plates["depot"]))
    parts.append(
        '<p align="center"><sub>Drawn by <a href="./tools/build.py">tools/build.py</a> and refreshed daily by GitHub Actions '
        "from GitHub, PyPI and each app's own API.</sub></p>"
    )
    (ROOT / "README.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")


def alt_upstream_short(entries: list[dict]) -> str:
    merged = sum(e["state"] == "merged" for e in entries)
    return f"Arrivals board of my pull requests to other projects: {merged} merged, {len(entries) - merged} in review."


def main() -> None:
    offline = "--offline" in sys.argv
    state = refresh_state(offline)
    entries = upstream_entries(state)
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "hero.svg").write_text(hero(state, entries), encoding="utf-8")
    (ASSETS / "hero-mobile.svg").write_text(hero_mobile(state, entries), encoding="utf-8")
    qg = next((line for line in lines(state) if line["id"] == "queryguard"), None)
    if qg:
        (ASSETS / "line-queryguard.svg").write_text(queryguard_card(qg, state), encoding="utf-8")
        (ASSETS / "line-queryguard-mobile.svg").write_text(queryguard_card_mobile(qg, state), encoding="utf-8")
    reroute = next((line for line in lines(state) if line["id"] == "reroute"), None)
    if reroute:
        (ASSETS / "line-reroute.svg").write_text(reroute_card(reroute, state), encoding="utf-8")
        (ASSETS / "line-reroute-mobile.svg").write_text(reroute_card_mobile(reroute, state), encoding="utf-8")
    (ASSETS / "upstream.svg").write_text(upstream_board(entries), encoding="utf-8")
    (ASSETS / "upstream-mobile.svg").write_text(upstream_board(entries, mobile=True), encoding="utf-8")
    write_readme(state, entries, write_buttons(state))
    STATE_FILE.write_text(json.dumps(state, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
