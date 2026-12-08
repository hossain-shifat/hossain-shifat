#!/usr/bin/env python3
"""Build assets/contribution-graph.svg: daily contributions for the last 31 days.

Real data, two ways:
  1. With a token (GitHub Actions or local):  GH_TOKEN=... python scripts/contrib_graph.py
  2. No token (local, public profile only):   python scripts/contrib_graph.py
Other modes:  --mock (fake data, layout test)   --placeholder (empty chart)
Set GH_USER to change the account (default: hossain-shifat).
"""
import html, json, math, os, re, sys, urllib.request
from datetime import date, timedelta

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "contribution-graph.svg")
BG, BLUE, CYAN, TEXT, MUTED, GRID = "#0c1224", "#4b83f6", "#22d3ee", "#e6edf9", "#8a9bc4", "#1c2748"
W, H = 900, 340
L, R, T, B = 64, 30, 76, 62
DAYS = 31

QUERY = """query($login:String!,$from:DateTime!){user(login:$login){contributionsCollection(from:$from){
contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""


def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=dict({"User-Agent": "contrib-graph"}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def fetch_graphql(user, token):
    since = (date.today() - timedelta(days=DAYS + 2)).isoformat() + "T00:00:00Z"
    body = json.dumps({"query": QUERY, "variables": {"login": user, "from": since}}).encode()
    data = json.loads(http("https://api.github.com/graphql", body,
                           {"Authorization": "bearer " + token, "Content-Type": "application/json"}))
    if "errors" in data:
        raise SystemExit("GraphQL error: %s" % data["errors"])
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return {d["date"]: d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]}


def fetch_html(user):
    """Public contributions page, no token needed."""
    start = (date.today() - timedelta(days=DAYS + 2)).isoformat()
    page = http("https://github.com/users/%s/contributions?from=%s&to=%s" % (user, start, date.today().isoformat()))
    out = {}
    for m in re.finditer(r'<td[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="([^"]+)"[^>]*>', page):
        tip = re.search(r'for="%s"[^>]*>\s*([^<]*?)\s*<' % re.escape(m.group(2)), page)
        n = re.match(r"(\d+)\s+contribution", tip.group(1)) if tip else None
        out[m.group(1)] = int(n.group(1)) if n else 0
    if not out:
        raise SystemExit("Could not read the contributions page. Set GH_TOKEN and run again.")
    return out


def mock():
    import random
    random.seed(11)
    return {(date.today() - timedelta(days=i)).isoformat(): max(0, int(random.gauss(5, 4))) for i in range(DAYS + 2)}


def nice_max(v):
    v = max(v, 4)
    step = 4 * 10 ** max(0, int(math.log10(v)) - 1)
    return int(math.ceil(v / step) * step)


def render(series, user, empty=False):
    days = [date.today() - timedelta(days=DAYS - 1 - i) for i in range(DAYS)]
    vals = [series.get(d.isoformat(), 0) for d in days]
    ymax = nice_max(max(vals))
    pw, ph = W - L - R, H - T - B
    xs = [L + pw * i / (DAYS - 1) for i in range(DAYS)]
    ys = [T + ph * (1 - v / ymax) for v in vals]
    line = " ".join("%.1f,%.1f" % p for p in zip(xs, ys))
    area = "M%.1f,%.1f L%s L%.1f,%.1f Z" % (xs[0], T + ph, " L".join("%.1f,%.1f" % p for p in zip(xs, ys)), xs[-1], T + ph)
    g = ""
    for k in range(5):
        y = T + ph * k / 4
        g += '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s"/>' % (L, y, W - R, y, GRID)
        g += '<text x="%d" y="%.1f" text-anchor="end" fill="%s" font-size="11">%d</text>' % (L - 10, y + 4, MUTED, round(ymax * (4 - k) / 4))
    for i, d in enumerate(days):
        if i % 2 == 0 or i == DAYS - 1:
            g += '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="11">%d</text>' % (xs[i], T + ph + 20, MUTED, d.day)
    dots = "".join('<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s"/>' % (x, y, CYAN) for x, y in zip(xs, ys))
    mi = vals.index(max(vals))
    peak = ('<circle cx="%.1f" cy="%.1f" r="5" fill="%s"/><text x="%.1f" y="%.1f" text-anchor="middle" fill="%s" font-size="12" font-weight="700">%d</text>'
            % (xs[mi], ys[mi], TEXT, xs[mi], max(ys[mi] - 11, T - 8), TEXT, vals[mi]))
    total = sum(vals)
    title = html.escape("%s's Contribution Graph" % user.replace("-", " ").title().replace(" ", "-"))
    sub = "Last 31 days: %d contributions" % total
    note = ""
    if empty:
        sub = "No data yet"
        dots = peak = ""
        note = ('<rect x="%d" y="%d" width="%d" height="64" rx="8" fill="%s" fill-opacity="0.92"/>'
                '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="14" font-weight="600">Graph data appears after the first run</text>'
                '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="12">Actions tab, Contribution graph, Run workflow  |  or: python scripts/contrib_graph.py</text>'
                % (L + 120, T + 62, pw - 240, BG, L + pw / 2, T + 90, TEXT, L + pw / 2, T + 112, MUTED))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{title}">
<defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{BLUE}" stop-opacity="0.4"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></linearGradient></defs>
<style>text{{font-family:'Segoe UI',Inter,Arial,sans-serif}}</style>
<rect width="{W}" height="{H}" rx="12" fill="{BG}"/>
<text x="{W/2}" y="34" text-anchor="middle" fill="{TEXT}" font-size="18" font-weight="700">{title}</text>
<text x="{W/2}" y="54" text-anchor="middle" fill="{MUTED}" font-size="12">{sub}</text>
{g}<path d="{area}" fill="url(#a)"/>
<polyline points="{line}" fill="none" stroke="{BLUE}" stroke-width="2.5" stroke-linejoin="round"/>
{dots}{peak}{note}
<text x="{L + pw/2}" y="{H - 10}" text-anchor="middle" fill="{MUTED}" font-size="12">Days</text>
<text transform="translate(16 {T + ph/2}) rotate(-90)" text-anchor="middle" fill="{MUTED}" font-size="12">Contributions</text>
</svg>
'''


def main():
    user = os.environ.get("GH_USER", "hossain-shifat")
    token = os.environ.get("GH_TOKEN")
    if "--placeholder" in sys.argv:
        svg = render({}, user, empty=True)
    elif "--mock" in sys.argv:
        svg = render(mock(), user)
    else:
        svg = render(fetch_graphql(user, token) if token else fetch_html(user), user)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
