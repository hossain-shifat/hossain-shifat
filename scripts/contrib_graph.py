#!/usr/bin/env python3
"""Build assets/contribution-graph.svg: weekly contributions of the last year as a line chart.

Usage (GitHub Actions): GH_TOKEN=... GH_USER=hossain-shifat python scripts/contrib_graph.py
Local test:             python scripts/contrib_graph.py --mock
Placeholder file:       python scripts/contrib_graph.py --placeholder
"""
import json, math, os, random, sys, urllib.request
from datetime import date, timedelta

OUT = os.path.join(os.path.dirname(__file__), "..", "assets", "contribution-graph.svg")
BG, BLUE, CYAN, TEXT, MUTED, GRID = "#0c1224", "#4b83f6", "#22d3ee", "#e6edf9", "#8a9bc4", "#1c2748"
W, H = 900, 300
L, R, T, B = 52, 28, 78, 44

QUERY = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
totalContributions weeks{firstDay contributionDays{date contributionCount}}}}}}"""


def fetch(user, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
        headers={"Authorization": "bearer " + token, "Content-Type": "application/json", "User-Agent": "contrib-graph"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit("GraphQL error: %s" % data["errors"])
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [(w["firstDay"], sum(d["contributionCount"] for d in w["contributionDays"])) for w in cal["weeks"]]
    return weeks, cal["totalContributions"]


def mock():
    random.seed(7)
    start = date.today() - timedelta(weeks=52)
    weeks = [((start + timedelta(weeks=i)).isoformat(), max(0, int(random.gauss(14, 9)))) for i in range(53)]
    return weeks, sum(v for _, v in weeks)


def nice_max(v):
    """Round up to a multiple of 4 so the 4 grid steps are whole numbers."""
    v = max(v, 4)
    step = 4 * 10 ** max(0, int(math.log10(v)) - 1)
    return int(math.ceil(v / step) * step)


def render(weeks, total, user):
    vals = [v for _, v in weeks]
    ymax = nice_max(max(vals) if vals else 5)
    pw, ph = W - L - R, H - T - B
    xs = [L + pw * i / max(1, len(vals) - 1) for i in range(len(vals))]
    ys = [T + ph * (1 - v / ymax) for v in vals]
    pts = " ".join("%.1f,%.1f" % p for p in zip(xs, ys))
    area = "M%.1f,%.1f L%s L%.1f,%.1f Z" % (xs[0], T + ph, " L".join("%.1f,%.1f" % p for p in zip(xs, ys)), xs[-1], T + ph)
    grid = ""
    for k in range(5):
        y = T + ph * k / 4
        grid += '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s"/>' % (L, y, W - R, y, GRID)
        grid += '<text x="%d" y="%.1f" text-anchor="end" fill="%s" font-size="11">%d</text>' % (L - 10, y + 4, MUTED, round(ymax * (4 - k) / 4))
    months, seen = "", set()
    for i, (d, _) in enumerate(weeks):
        dt = date.fromisoformat(d)
        key = (dt.year, dt.month)
        if key not in seen and i < len(weeks) - 2:
            seen.add(key)
            months += '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="11">%s</text>' % (xs[i], H - 18, MUTED, dt.strftime("%b"))
    mi = vals.index(max(vals)) if vals else 0
    peak = (
        '<circle cx="%.1f" cy="%.1f" r="4" fill="%s"/><text x="%.1f" y="%.1f" text-anchor="middle" fill="%s" font-size="11" font-weight="600">%d</text>'
        % (xs[mi], ys[mi], TEXT, min(max(xs[mi], L + 12), W - R - 12), max(ys[mi] - 10, T - 6), TEXT, vals[mi])
        if vals else ""
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Contributions per week over the last year for {user}">
<defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLUE}" stop-opacity="0.38"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></linearGradient>
<linearGradient id="l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient></defs>
<style>text{{font-family:'Segoe UI',Inter,Arial,sans-serif}}</style>
<rect width="{W}" height="{H}" rx="12" fill="{BG}"/>
<text x="{L}" y="36" fill="{TEXT}" font-size="18" font-weight="700">Contribution activity</text>
<text x="{L}" y="56" fill="{MUTED}" font-size="12">{total:,} contributions in the last year, per week</text>
{grid}<path d="{area}" fill="url(#a)"/>
<polyline points="{pts}" fill="none" stroke="url(#l)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>
<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="4.5" fill="{CYAN}"/>{peak}{months}
</svg>
'''


def placeholder():
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Contribution graph, waiting for first workflow run">
<defs><linearGradient id="l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{BLUE}"/><stop offset="1" stop-color="{CYAN}"/></linearGradient></defs>
<style>text{{font-family:'Segoe UI',Inter,Arial,sans-serif}}</style>
<rect width="{W}" height="{H}" rx="12" fill="{BG}"/>
<text x="{L}" y="36" fill="{TEXT}" font-size="18" font-weight="700">Contribution activity</text>
<line x1="{L}" y1="190" x2="{W-R}" y2="190" stroke="{BLUE}" stroke-width="2.5" stroke-dasharray="6 8"/>
<text x="{W/2}" y="150" text-anchor="middle" fill="{MUTED}" font-size="14">Updates after the first run of the "Contribution graph" workflow</text>
<text x="{W/2}" y="226" text-anchor="middle" fill="{MUTED}" font-size="12">Actions tab, Contribution graph, Run workflow</text>
</svg>
'''


def main():
    user = os.environ.get("GH_USER", "hossain-shifat")
    if "--placeholder" in sys.argv:
        svg = placeholder()
    else:
        if "--mock" in sys.argv:
            weeks, total = mock()
        else:
            token = os.environ.get("GH_TOKEN")
            if not token:
                raise SystemExit("GH_TOKEN is not set")
            weeks, total = fetch(user, token)
        svg = render(weeks, total, user)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
