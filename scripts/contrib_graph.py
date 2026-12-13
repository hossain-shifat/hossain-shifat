#!/usr/bin/env python3
"""Build assets/contribution-graph.svg: last 31 days of GitHub activity.

Lines: total contributions (filled), commits, pull requests, issues, reviews.

  With token (GitHub Actions or local): GH_TOKEN=... python scripts/contrib_graph.py
  No token (local, totals only):        python scripts/contrib_graph.py
  Layout test with fake data:           python scripts/contrib_graph.py --mock
Set GH_USER to change the account (default: hossain-shifat).
"""
import html, json, math, os, re, sys, urllib.request
from datetime import date, timedelta

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "contribution-graph.svg")
BG, TEXT, MUTED, GRID = "#0c1224", "#e6edf9", "#8a9bc4", "#1c2748"
COLORS = {"total": "#4b83f6", "commits": "#22d3ee", "prs": "#8b5cf6", "issues": "#fbbf24", "reviews": "#34d399"}
LABELS = {"total": "Contributions", "commits": "Commits", "prs": "Pull requests", "issues": "Issues", "reviews": "Reviews"}
W, H = 900, 380
L, R, T, B = 64, 30, 96, 62
DAYS = 31
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

QUERY = """query($login:String!,$from:DateTime!){user(login:$login){contributionsCollection(from:$from){
contributionCalendar{weeks{contributionDays{date contributionCount}}}
commitContributionsByRepository(maxRepositories:100){contributions(first:100){nodes{occurredAt commitCount}}}
pullRequestContributions(first:100){nodes{occurredAt}}
issueContributions(first:100){nodes{occurredAt}}
pullRequestReviewContributions(first:100){nodes{occurredAt}}}}}"""


def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=dict({"User-Agent": "contrib-graph"}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def start_day():
    return (date.today() - timedelta(days=DAYS + 2)).isoformat()


def fetch_graphql(user, token):
    body = json.dumps({"query": QUERY, "variables": {"login": user, "from": start_day() + "T00:00:00Z"}}).encode()
    data = json.loads(http("https://api.github.com/graphql", body,
                           {"Authorization": "bearer " + token, "Content-Type": "application/json"}))
    if "errors" in data or not data.get("data", {}).get("user"):
        raise SystemExit("GraphQL error: %s" % (data.get("errors") or "user not found"))
    c = data["data"]["user"]["contributionsCollection"]
    s = {k: {} for k in COLORS}
    for w in c["contributionCalendar"]["weeks"]:
        for d in w["contributionDays"]:
            s["total"][d["date"]] = d["contributionCount"]
    for repo in c["commitContributionsByRepository"]:
        for n in repo["contributions"]["nodes"]:
            day = n["occurredAt"][:10]
            s["commits"][day] = s["commits"].get(day, 0) + n["commitCount"]
    for key, field in (("prs", "pullRequestContributions"), ("issues", "issueContributions"), ("reviews", "pullRequestReviewContributions")):
        for n in c[field]["nodes"]:
            day = n["occurredAt"][:10]
            s[key][day] = s[key].get(day, 0) + 1
    return s


def fetch_html(user):
    """Public contributions page, no token. Gives totals only."""
    page = http("https://github.com/users/%s/contributions?from=%s&to=%s" % (user, start_day(), date.today().isoformat()))
    out = {}
    for m in re.finditer(r'<td[^>]*data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="([^"]+)"[^>]*>', page):
        tip = re.search(r'for="%s"[^>]*>\s*([^<]*?)\s*<' % re.escape(m.group(2)), page)
        n = re.match(r"(\d+)\s+contribution", tip.group(1)) if tip else None
        out[m.group(1)] = int(n.group(1)) if n else 0
    if not out:
        raise SystemExit("Could not read the contributions page. Set GH_TOKEN and run again.")
    return {"total": out}


def mock():
    import random
    random.seed(11)
    s = {k: {} for k in COLORS}
    for i in range(DAYS + 2):
        d = (date.today() - timedelta(days=i)).isoformat()
        c, p, q, r = max(0, int(random.gauss(4, 3))), int(random.random() < .25), int(random.random() < .1), int(random.random() < .15)
        s["commits"][d], s["prs"][d], s["issues"][d], s["reviews"][d] = c, p, q, r
        s["total"][d] = c + p + q + r
    return s


def nice_max(v):
    v = max(v, 4)
    step = 4 * 10 ** max(0, int(math.log10(v)) - 1)
    return int(math.ceil(v / step) * step)


def render(series, user, empty=False):
    days = [date.today() - timedelta(days=DAYS - 1 - i) for i in range(DAYS)]
    keys = [k for k in COLORS if k in series and (k == "total" or any(series[k].values()))]
    data = {k: [series.get(k, {}).get(d.isoformat(), 0) for d in days] for k in keys} or {"total": [0] * DAYS}
    ymax = nice_max(max(max(v) for v in data.values()))
    pw, ph = W - L - R, H - T - B
    xs = [L + pw * i / (DAYS - 1) for i in range(DAYS)]
    yf = lambda v: T + ph * (1 - v / ymax)
    g = ""
    for k in range(5):
        y = T + ph * k / 4
        g += '<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s"/>' % (L, y, W - R, y, GRID)
        g += '<text x="%d" y="%.1f" text-anchor="end" fill="%s" font-size="11">%d</text>' % (L - 10, y + 4, MUTED, round(ymax * (4 - k) / 4))
    for i, d in enumerate(days):
        if i % 2 == 0 or i == DAYS - 1:
            g += '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="11">%d</text>' % (xs[i], T + ph + 20, MUTED, d.day)
    t = data["total"]
    area = "M%.1f,%.1f L%s L%.1f,%.1f Z" % (xs[0], T + ph, " L".join("%.1f,%.1f" % (x, yf(v)) for x, v in zip(xs, t)), xs[-1], T + ph)
    lines = '<path d="%s" fill="url(#a)"/>' % area
    for k in [x for x in keys if x != "total"] + ["total"]:
        v = data[k]
        pts = " ".join("%.1f,%.1f" % (x, yf(y)) for x, y in zip(xs, v))
        lines += '<polyline points="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linejoin="round" stroke-linecap="round"/>' % (pts, COLORS[k], "2.8" if k == "total" else "2")
        if k in ("total", "commits"):
            lines += "".join('<circle cx="%.1f" cy="%.1f" r="3" fill="%s"/>' % (x, yf(y), COLORS[k]) for x, y in zip(xs, v))
    tips = "".join('<circle cx="%.1f" cy="%.1f" r="7" fill="transparent"><title>%s, %s %d: %d %s</title></circle>' % (
        x, yf(v), LABELS[k], MONTHS[dd.month - 1], dd.day, v, LABELS[k].lower())
        for k in keys for x, v, dd in zip(xs, data[k], days))
    mi = t.index(max(t))
    peak = ('<circle cx="%.1f" cy="%.1f" r="5" fill="%s"/><text x="%.1f" y="%.1f" text-anchor="middle" fill="%s" font-size="12" font-weight="700">%d</text>'
            % (xs[mi], yf(t[mi]), TEXT, xs[mi], max(yf(t[mi]) - 11, T - 8), TEXT, t[mi]))
    parts = ["%d contributions" % sum(t)] + ["%d %s" % (sum(data[k]), LABELS[k].lower()) for k in keys if k != "total"]
    sub = "Last 31 days: " + "  |  ".join(parts)
    legend, x = "", L
    for k in keys:
        legend += '<circle cx="%d" cy="74" r="4.5" fill="%s"/><text x="%d" y="78" fill="%s" font-size="12">%s</text>' % (x, COLORS[k], x + 10, MUTED, LABELS[k])
        x += 28 + 7 * len(LABELS[k])
    note = ""
    if empty:
        sub, peak = "No data yet", ""
        lines = ""
        note = ('<rect x="%d" y="%d" width="%d" height="70" rx="8" fill="%s" fill-opacity="0.95"/>'
                '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="14" font-weight="600">Graph data appears after the first run</text>'
                '<text x="%.1f" y="%d" text-anchor="middle" fill="%s" font-size="12">Actions tab, Contribution graph, Run workflow  |  or: python scripts/contrib_graph.py</text>'
                % (L + 110, T + 80, pw - 220, BG, L + pw / 2, T + 112, TEXT, L + pw / 2, T + 136, MUTED))
    title = html.escape("%s's Contribution Graph" % user.title())
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{title}">
<defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{COLORS['total']}" stop-opacity="0.35"/><stop offset="1" stop-color="{COLORS['total']}" stop-opacity="0"/></linearGradient></defs>
<style>text{{font-family:'Segoe UI',Inter,Arial,sans-serif}}</style>
<rect width="{W}" height="{H}" rx="12" fill="#111b3a" fill-opacity="0.55"/>
<text x="{W/2}" y="34" text-anchor="middle" fill="{TEXT}" font-size="18" font-weight="700">{title}</text>
<text x="{W/2}" y="54" text-anchor="middle" fill="{MUTED}" font-size="12">{sub}</text>
{legend}{g}{lines}{peak}{tips}{note}
<text x="{L + pw/2}" y="{H - 10}" text-anchor="middle" fill="{MUTED}" font-size="12">Days</text>
<text transform="translate(16 {T + ph/2}) rotate(-90)" text-anchor="middle" fill="{MUTED}" font-size="12">Count</text>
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
