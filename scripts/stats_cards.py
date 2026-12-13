#!/usr/bin/env python3
"""Build the profile stats cards and the language graph as SVG files.

Output (relative to the repo root):
  assets/cards/overview.svg      commits, pull requests, stars, issues, contributed to
  assets/cards/streak.svg        contribution streak
  assets/cards/languages.svg     languages by code size
  assets/cards/time.svg          productive time of day
  assets/cards/weekday.svg       active days of the week
  assets/cards/profile.svg       profile summary
  assets/cards/lang-repo.svg     languages by repository
  assets/cards/lang-commit.svg   languages by commit
  assets/lang-mix.svg            commits per language by month (line chart)

Usage:
  GH_TOKEN=... python scripts/stats_cards.py     real data (GitHub Actions or local)
  python scripts/stats_cards.py --mock           sample data, labelled "Sample data"
  python scripts/stats_cards.py --placeholder   empty state, no numbers (what the repo ships before the first run)
Environment: GH_USER (default hossain-shifat), UTC_OFFSET hours (default 6).
All numbers cover the last 12 months, except code size and repo counts.
"""
import html, json, os, sys, urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BG, TEXT, SOFT, MUTED, GRID = "#0c1224", "#e6edf9", "#a9b8da", "#8a9bc4", "#1c2748"
CYAN, BLUE, PURPLE, AMBER = "#22d3ee", "#4b83f6", "#a78bfa", "#fbbf24"
FILL, FILL_OP = "#111b3a", "0.55"   # translucent navy: merges with a dark page, keeps the theme hue
SANS = "Inter,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
FALLBACK = {"JavaScript": "#f1e05a", "HTML": "#e34c26", "TypeScript": "#3178c6", "CSS": "#8a5cd1",
            "Python": "#4aa3df", "Java": "#b07219", "Kotlin": "#a97bff", "Dart": "#00b4ab", "Other": "#6b7a99"}
RECENT = int(os.environ.get("RECENT_DAYS", "30"))   # window for streak, weekday and time cards
UTC_OFFSET = float(os.environ.get("UTC_OFFSET", "6"))
def cutoff():
    return (date.today() - timedelta(days=RECENT - 1)).isoformat()


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
WEEKDAYS = "Mon Tue Wed Thu Fri Sat Sun".split()


# ---------------------------------------------------------------- data
def gql(query, variables, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": "bearer " + token, "Content-Type": "application/json", "User-Agent": "stats-cards"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode())
    if data.get("errors"):
        raise SystemExit("GraphQL error: %s" % data["errors"])
    return data["data"]


def month_ranges():
    """Twelve (start, end) ISO strings, oldest first, ending with the current month."""
    today = date.today()
    y, m = today.year, today.month
    out = []
    for i in range(11, -1, -1):
        yy, mm = y, m - i
        while mm < 1:
            mm += 12
            yy -= 1
        start = date(yy, mm, 1)
        nxt = date(yy + (mm == 12), mm % 12 + 1, 1)
        end = min(nxt, today + timedelta(days=1))
        out.append((start, end))
    return out


def lang_info(node):
    n = (node or {}).get("name") or "Other"
    return n, (node or {}).get("color") or FALLBACK.get(n, FALLBACK["Other"])


def fetch(user, token):
    q1 = """query($u:String!){user(login:$u){id name login bio location createdAt
followers{totalCount} following{totalCount}
repositories(ownerAffiliations:OWNER,isFork:false,first:100){totalCount nodes{stargazerCount primaryLanguage{name color}
languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
repositoriesContributedTo(first:1,contributionTypes:[COMMIT,PULL_REQUEST,ISSUE]){totalCount}
contributionsCollection{totalPullRequestContributions totalIssueContributions totalPullRequestReviewContributions
contributionCalendar{totalContributions weeks{contributionDays{date contributionCount weekday}}}}}}"""
    u = gql(q1, {"u": user}, token)["user"]
    if not u:
        raise SystemExit("user not found")
    ranges = month_ranges()
    parts = []
    for i, (a, b) in enumerate(ranges):
        parts.append('m%d:contributionsCollection(from:"%sT00:00:00Z",to:"%sT00:00:00Z"){commitContributionsByRepository(maxRepositories:100)'
                     '{repository{id primaryLanguage{name color}} contributions{totalCount}}}' % (i, a, b))
    months = gql("query($u:String!){user(login:$u){%s}}" % " ".join(parts), {"u": user}, token)["user"]
    per_lang = defaultdict(lambda: [0] * 12)
    colors, repo_commits, repo_recent = {}, Counter(), Counter()
    for i in range(12):
        for r in months["m%d" % i]["commitContributionsByRepository"]:
            n, c = lang_info(r["repository"]["primaryLanguage"])
            colors[n] = c
            per_lang[n][i] += r["contributions"]["totalCount"]
            repo_commits[r["repository"]["id"]] += r["contributions"]["totalCount"]
            if i >= 10:
                repo_recent[r["repository"]["id"]] += r["contributions"]["totalCount"]
    stamps = []
    ids = [rid for rid, _ in (repo_recent or repo_commits).most_common(15)]
    if ids:
        h = gql("""query($ids:[ID!]!,$uid:ID!){nodes(ids:$ids){... on Repository{defaultBranchRef{target{... on Commit{
history(first:100,author:{id:$uid}){nodes{committedDate}}}}}}}}""", {"ids": ids, "uid": u["id"]}, token)
        for n in h["nodes"]:
            try:
                stamps += [x["committedDate"] for x in n["defaultBranchRef"]["target"]["history"]["nodes"]]
            except (TypeError, KeyError):
                pass
    cc = u["contributionsCollection"]
    days = {d["date"]: d["contributionCount"] for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    weekday = [0] * 7
    for w in cc["contributionCalendar"]["weeks"]:
        for d in w["contributionDays"]:
            if d["date"] >= cutoff():
                weekday[(d["weekday"] + 6) % 7] += d["contributionCount"]  # GitHub: 0 = Sunday
    repos = u["repositories"]["nodes"]
    size = Counter()
    for r in repos:
        for e in r["languages"]["edges"]:
            n, c = lang_info(e["node"])
            colors[n] = c
            size[n] += e["size"]
    repo_count = Counter()
    for r in repos:
        n, c = lang_info(r["primaryLanguage"])
        colors[n] = c
        repo_count[n] += 1
    hours = [0] * 12
    for s in stamps:
        t = datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) + timedelta(hours=UTC_OFFSET)
        if t.date().isoformat() >= cutoff():
            hours[t.hour // 2] += 1
    return {
        "sample": False, "login": u["login"], "name": u["name"] or u["login"], "bio": u["bio"] or "",
        "location": u["location"] or "", "joined": int(u["createdAt"][:4]),
        "followers": u["followers"]["totalCount"], "following": u["following"]["totalCount"],
        "repos": u["repositories"]["totalCount"], "stars": sum(r["stargazerCount"] for r in repos),
        "prs": cc["totalPullRequestContributions"], "reviews": cc["totalPullRequestReviewContributions"], "issues": cc["totalIssueContributions"],
        "contributed": u["repositoriesContributedTo"]["totalCount"],
        "total_contrib": cc["contributionCalendar"]["totalContributions"], "days": days,
        "weekday": weekday, "hours": hours, "per_lang": dict(per_lang), "colors": colors,
        "size": dict(size), "repo_count": dict(repo_count), "month_labels": [a.month for a, _ in ranges],
    }


def placeholder():
    """Empty state shipped in the repo until the first real run. No invented numbers."""
    return {"sample": False, "waiting": True, "login": os.environ.get("GH_USER", "hossain-shifat"), "name": "Hossain Shifat", "bio": "",
            "location": "", "joined": None, "followers": 0, "following": 0, "repos": 0, "stars": 0, "prs": 0, "reviews": 0,
            "issues": 0, "contributed": 0, "total_contrib": 0, "days": {}, "weekday": [0] * 7, "hours": [0] * 12,
            "per_lang": {}, "colors": {}, "size": {}, "repo_count": {}, "month_labels": [(date.today().month + i) % 12 + 1 for i in range(12)]}


def mock():
    per = {"JavaScript": [12, 18, 22, 26, 30, 28, 32, 34, 36, 30, 26, 18], "HTML": [6, 8, 10, 12, 14, 12, 10, 12, 14, 8, 6, 6],
           "TypeScript": [0, 0, 2, 4, 6, 8, 10, 14, 16, 16, 12, 8], "CSS": [2, 4, 4, 4, 4, 4, 4, 4, 4, 3, 2, 2],
           "Python": [0, 0, 0, 2, 4, 4, 6, 6, 6, 4, 2, 0]}
    today = date.today()
    days = {}
    for i in range(365):
        d = today - timedelta(days=i)
        days[d.isoformat()] = 0 if (i % 9 in (6, 7)) else (i * 7 + 3) % 6
    return {
        "sample": True, "login": "hossain-shifat", "name": "Hossain Shifat", "bio": "Aspiring full-stack web developer",
        "location": "Dhaka, Bangladesh", "joined": 2023, "followers": 12, "following": 9, "repos": 14, "stars": 3,
        "prs": 43, "reviews": 0, "issues": 0, "contributed": 0, "total_contrib": sum(days.values()), "days": days,
        "weekday": [84, 102, 113, 94, 128, 55, 42], "hours": [8, 6, 5, 10, 22, 30, 38, 34, 46, 58, 78, 64],
        "per_lang": per, "colors": {k: FALLBACK[k] for k in per},
        "size": {"JavaScript": 52, "HTML": 31, "TypeScript": 11, "CSS": 6},
        "repo_count": {"JavaScript": 6, "HTML": 4, "TypeScript": 2, "CSS": 1, "Python": 1},
        "month_labels": [(today.month - 12 + i) % 12 + 1 for i in range(12)],
    }


# ---------------------------------------------------------------- drawing helpers
def esc(s):
    return html.escape(str(s), quote=True)


WAITING = False   # placeholder mode: no numbers are shown


def num(n):
    return "\u2013" if WAITING else "{:,}".format(int(n))


def text(x, y, s, size=12, fill=TEXT, weight=400, anchor="start", mono=False, ls=None):
    return '<text x="%.1f" y="%.1f" fill="%s" font-size="%s" font-weight="%d" text-anchor="%s" font-family="%s"%s>%s</text>' % (
        x, y, fill, size, weight, anchor, MONO if mono else SANS, ' letter-spacing="%s"' % ls if ls else "", esc(s))


def card(eyebrow, title, pill, body, glow=None, defs=""):
    w = max(48, len(pill or "") * 5.7 + 22)
    g = ""
    if glow:
        gx, gy, gc = glow
        g = ('<defs><radialGradient id="gl" gradientUnits="userSpaceOnUse" cx="%d" cy="%d" r="140"><stop offset="0" stop-color="%s" stop-opacity="0.26"/>'
             '<stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient></defs><rect width="390" height="210" fill="url(#gl)"/>') % (gx, gy, gc, gc)
    head = ""
    if eyebrow:
        head = (text(20, 30, eyebrow, 10, CYAN, 600, mono=True, ls="1.6") + text(20, 52, title, 17, TEXT, 700) +
                '<rect x="%.1f" y="16" width="%.1f" height="22" rx="11" fill="#ffffff" fill-opacity="0.07"/>' % (370 - w, w) +
                text(370 - w / 2, 31, pill, 10.5, SOFT, 500, "middle"))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="390" height="210" viewBox="0 0 390 210" role="img" aria-label="%s">'
            '<defs><clipPath id="r"><rect width="390" height="210" rx="14"/></clipPath>%s</defs><g clip-path="url(#r)">'
            '<rect width="390" height="210" fill="%s" fill-opacity="%s"/>%s%s%s</g></svg>') % (esc(title), defs, FILL, FILL_OP, g, head, body)


def sample_pill(d, normal):
    if d.get("waiting"):
        return "Waiting for data"
    return "Sample data" if d["sample"] else normal


# ---------------------------------------------------------------- cards
def monthly_totals(d):
    return [sum(v[i] for v in d["per_lang"].values()) for i in range(12)]


def overview(d):
    m = monthly_totals(d)
    total, mx = sum(m), max(max(m), 1)
    peak = m.index(max(m))
    pts = [(i * 14.5, 50 - v / mx * 44) for i, v in enumerate(m)]
    line = " ".join("%.1f,%.1f" % p for p in pts)
    area = "0,52 %s 159.5,52" % line
    px, py = pts[peak]
    ex, ey = pts[-1]
    spark = ('<g transform="translate(210,82)"><defs><linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s" stop-opacity="0.35"/>'
             '<stop offset="1" stop-color="%s" stop-opacity="0"/></linearGradient></defs><polygon points="%s" fill="url(#sg)"/>'
             '<polyline points="%s" fill="none" stroke="%s" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
             '<circle cx="%.1f" cy="%.1f" r="3.5" fill="%s" stroke="#ffffff" stroke-width="1.5"/><circle cx="%.1f" cy="%.1f" r="2.5" fill="%s"/></g>'
             ) % (CYAN, CYAN, area, line, CYAN, px, py, BG, ex, ey, CYAN)
    mname = MONTHS[(d["month_labels"][peak] - 1) % 12]
    spark = spark.replace("</g>", "".join('<circle cx="%.1f" cy="%.1f" r="7" fill="transparent"><title>%s: %d commits</title></circle>' % (
        x, y, MONTHS[(d["month_labels"][i] - 1) % 12], m[i]) for i, (x, y) in enumerate(pts)) + "</g>")
    body = text(20, 114, num(total), 44, TEXT, 800) + text(20, 136, ("commits, last 12 months" if WAITING else "commits, peak in %s" % mname), 11.5, SOFT) + spark
    stats = [(PURPLE, "Pull requests", d["prs"]), (AMBER, "Stars", d["stars"]), (MUTED, "Issues", d["issues"]), (BLUE, "Contributed", d["contributed"])]
    for i, (c, l, v) in enumerate(stats):
        x = 20 + i * 87.5
        body += '<line x1="%.1f" y1="158" x2="%.1f" y2="194" stroke="#ffffff" stroke-opacity="0.08"/>' % (x, x)
        body += '<circle cx="%.1f" cy="167" r="3" fill="%s"/>' % (x + 12, c) + text(x + 20, 170.5, l, 10, MUTED)
        body += text(x + 12, 190, num(v), 17, TEXT, 700)
    return card("GITHUB OVERVIEW", d["login"], sample_pill(d, "Last 12 months"), body, (330, 20, BLUE))


def streaks(days):
    ds = sorted(days)
    longest = cur = 0
    run = 0
    prev = None
    start = None
    best = (None, None)
    for k in ds:
        dt = date.fromisoformat(k)
        if days[k] > 0:
            run = run + 1 if prev and (dt - prev).days == 1 and days[prev.isoformat()] > 0 else 1
            if run == 1:
                start = dt
            if run > longest:
                longest, best = run, (start, dt)
        else:
            run = 0
        prev = dt
    t = date.today()
    d0 = t if days.get(t.isoformat(), 0) > 0 else t - timedelta(days=1)
    while days.get(d0.isoformat(), 0) > 0:
        cur += 1
        d0 -= timedelta(days=1)
    return cur, longest, best


def fmt_d(dt):
    return "%s %d" % (MONTHS[dt.month - 1], dt.day) if dt else "n/a"


def streak(d):
    days = {k: v for k, v in d["days"].items() if k >= cutoff()}
    cur, longest, best = streaks(days)
    frac = min(cur / longest, 1) if longest else 0
    C = 2 * 3.14159265 * 46
    body = ""
    body += text(75, 118, num(sum(days.values())), 26, TEXT, 700, "middle") + text(75, 138, "Contributions", 11.5, SOFT, 500, "middle") + text(75, 154, "last %d days" % RECENT, 10.5, MUTED, 400, "middle")
    body += text(315, 118, num(longest), 26, TEXT, 700, "middle") + text(315, 138, "Longest", 11.5, SOFT, 500, "middle")
    body += text(315, 154, "%s to %s" % (fmt_d(best[0]), fmt_d(best[1])) if longest else "none yet", 10.5, MUTED, 400, "middle")
    body += ('<g transform="translate(139,64)"><circle cx="56" cy="56" r="46" fill="none" stroke="%s" stroke-width="8"/>'
             '<circle cx="56" cy="56" r="46" fill="none" stroke="%s" stroke-width="8" stroke-linecap="round" stroke-dasharray="%.1f %.1f" transform="rotate(-90 56 56)"/></g>'
             '<g transform="translate(187,82) scale(0.667)"><path d="M12 2c1 3.5 5 5 5 10a5 5 0 0 1-10 0c0-1.8.7-3 1.8-4.2.3 1.4 1 2.2 1.9 2.6C10.2 8 10.6 5 12 2z" fill="%s"/></g>'
             ) % (GRID, BLUE, C * frac, C, CYAN)
    body += text(195, 128, "\u2013" if WAITING else str(cur), 28, TEXT, 700, "middle") + text(195, 144, "day streak", 10.5, SOFT, 500, "middle")
    body += text(20, 198, "Streak counts days with at least one contribution.", 11, SOFT)
    return card("CONTRIBUTION STREAK", "Showing up daily", sample_pill(d, "Last %d days" % RECENT), body, (195, 190, CYAN))


def languages(d):
    items = sorted(d["size"].items(), key=lambda x: -x[1])[:4]
    tot = sum(d["size"].values()) or 1
    top = sum(v for _, v in items) or 1
    clip = '<clipPath id="bar"><rect x="20" y="86" width="350" height="12" rx="6"/></clipPath>'
    x, segs = 20.0, ""
    for n, v in items:
        w = 350 * v / top
        segs += '<rect x="%.1f" y="86" width="%.1f" height="12" fill="%s"><title>%s: %d%% of code</title></rect>' % (
            x, max(w - 2, 1), d["colors"].get(n, FALLBACK["Other"]), esc(n), round(100 * v / tot))
        x += w
    body = '<g clip-path="url(#bar)">%s</g>' % segs
    for i, (n, v) in enumerate(items):
        cx, cy = 20 + (i % 2) * 185, 136 + (i // 2) * 34
        body += '<rect x="%d" y="%d" width="9" height="9" rx="3" fill="%s"/>' % (cx, cy - 8, d["colors"].get(n, FALLBACK["Other"]))
        body += text(cx + 17, cy + 1, n, 12.5, TEXT) + text(cx + 165, cy + 1, "%d%%" % round(100 * v / tot), 12.5, SOFT, 400, "end")
    return card("TOP LANGUAGES", "What I write most", sample_pill(d, "By code size"), body, defs=clip)


def block_label(p):
    s, e = 2 * p, 2 * p + 2
    f12 = lambda x: (x % 12) or 12
    ss, es = ("AM" if s % 24 < 12 else "PM"), ("AM" if e % 24 < 12 else "PM")
    return ("%d to %d %s" % (f12(s), f12(e), es)) if ss == es else ("%d %s to %d %s" % (f12(s), ss, f12(e), es))


def timecard(d):
    h = d["hours"]
    mx = max(max(h), 1)
    p = h.index(max(h))
    bw, base = (350 - 11 * 6) / 12, 148
    body = ""
    for i, v in enumerate(h):
        ht = max(v / mx * 76, 3)
        r = v / mx
        col = CYAN if i == p else (BLUE if r > 0.7 else "rgba(75,131,246,%.2f)" % (0.4 + 0.45 * r))
        body += '<path d="M%.1f,%.1f v-%.1f a4,4 0 0 1 4,-4 h%.1f a4,4 0 0 1 4,4 v%.1f z" fill="%s"><title>%s: %d commits</title></path>' % (
            20 + i * (bw + 6), base, max(ht - 4, 0), bw - 8, max(ht - 4, 0), col, block_label(i), v)
    body += '<line x1="20" y1="%d" x2="370" y2="%d" stroke="%s"/>' % (base, base, GRID)
    for f, lab, a in ((0, "12 AM", "start"), (.25, "6 AM", "middle"), (.5, "12 PM", "middle"), (.75, "6 PM", "middle"), (1, "12 AM", "end")):
        body += text(20 + 350 * f, 165, lab, 10.5, MUTED, 400, a)
    s = 2 * p
    rng = block_label(p)
    if not any(h):
        return card("PRODUCTIVE TIME", "No recent commits", sample_pill(d, "Last %d days" % RECENT), body.replace("</path>", "</path>") + text(20, 194, "No commits in the last %d days." % RECENT, 11.5, SOFT))
    kind = "Night owl" if (s >= 22 or s < 5) else ("Early bird" if s < 10 else "Daytime")
    body += text(20, 194, "Two-hour blocks, last %d days, %s. %s pattern." % (RECENT, "UTC%+g" % UTC_OFFSET, kind), 11.5, SOFT)
    off = "UTC%+g" % UTC_OFFSET
    return card("PRODUCTIVE TIME", "Peak at %s" % rng, sample_pill(d, "Last %d days" % RECENT), body)


def weekday(d):
    w = d["weekday"]
    mx, p = max(max(w), 1), w.index(max(w))
    colw = (350 - 6 * 8) / 7
    body = ""
    for i, v in enumerate(w):
        ht = max(v / mx * 74, 3)
        x = 20 + i * (colw + 8)
        fill = PURPLE if i == p else "rgba(139,92,246,%.2f)" % (0.3 + 0.45 * v / mx)
        body += '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="5" fill="%s"><title>%s: %s contributions</title></rect>' % (x, 148 - ht, colw, ht, fill, WEEKDAYS[i], num(v))
        body += text(x + colw / 2, 148 - ht - 5, num(v), 10.5, TEXT if i == p else SOFT, 700 if i == p else 400, "middle")
        body += text(x + colw / 2, 168, WEEKDAYS[i], 10.5, TEXT if i == p else MUTED, 600 if i == p else 400, "middle")
    body += text(20, 194, "Contributions per weekday, last %d days." % RECENT, 11.5, SOFT)
    if not any(w):
        return card("ACTIVE DAYS", "No recent activity", sample_pill(d, "Last %d days" % RECENT), body)
    names = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
    return card("ACTIVE DAYS", "Busiest on %s" % names[p], sample_pill(d, "Last %d days" % RECENT), body)


def profile(d):
    ini = "".join(p[0] for p in d["name"].split()[:2]).upper() or "?"
    bio = d["bio"] if len(d["bio"]) <= 34 else d["bio"][:33] + "…"
    body = ('<defs><linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#22d3ee"/><stop offset="0.5" stop-color="#4b83f6"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient>'
            '<linearGradient id="av" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#4b83f6"/><stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>'
            '<circle cx="52" cy="64" r="30" fill="none" stroke="url(#ring)" stroke-width="2.5"/><circle cx="52" cy="64" r="25.5" fill="url(#av)"/>')
    body += text(52, 71, ini, 20, "#06101f", 800, "middle")
    body += text(98, 56, d["name"], 18, TEXT, 700) + text(98, 74, "@" + d["login"], 11.5, CYAN, 500, mono=True) + text(98, 94, bio, 12, SOFT)
    chip = "Open to collaborate"
    cw = len(chip) * 5.7 + 28
    body += '<rect x="%.1f" y="16" width="%.1f" height="22" rx="11" fill="#22c55e" fill-opacity="0.12"/><circle cx="%.1f" cy="27" r="3" fill="#22c55e"/>' % (370 - cw, cw, 370 - cw + 13)
    body += text(370 - cw + 21, 30.5, chip, 10.5, "#86efac", 500)
    meta = [m for m in (d["location"], "Joined %d" % d["joined"] if d["joined"] else "", "UTC%+g" % UTC_OFFSET) if m]
    x = 20
    for m in meta:
        body += '<circle cx="%.1f" cy="121" r="2.5" fill="%s"/>' % (x + 3, MUTED) + text(x + 12, 125, m, 11.5, SOFT)
        x += 12 + len(m) * 6.1 + 14
    body += '<rect x="20" y="138" width="350" height="54" rx="12" fill="#ffffff" fill-opacity="0.04"/>'
    for i, (v, l) in enumerate([(d["followers"], "Followers"), (d["following"], "Following"), (d["repos"], "Repos"), (d["stars"], "Stars")]):
        cx = 20 + 87.5 * i + 43.75
        if i:
            body += '<line x1="%.1f" y1="148" x2="%.1f" y2="182" stroke="#ffffff" stroke-opacity="0.08"/>' % (20 + 87.5 * i, 20 + 87.5 * i)
        body += text(cx, 161, num(v), 17, TEXT, 700, "middle") + text(cx, 178, l, 10, MUTED, 400, "middle")
    body += ''
    return card(None, "Profile", None, body, (60, 20, "#8b5cf6"))


def top_langs(d, key, n=5):
    items = sorted(d[key].items(), key=lambda x: -x[1])[:n]
    return items


def lang_repo(d):
    items = top_langs(d, "repo_count")
    tot = sum(d["repo_count"].values()) or 1
    top = sum(v for _, v in items) or 1
    C, off, body = 2 * 3.14159265 * 40, 0.0, '<g transform="rotate(-90 72 128)"><circle cx="72" cy="128" r="40" fill="none" stroke="%s" stroke-width="14"/>' % GRID
    for n, v in items:
        L = C * v / top
        body += '<circle cx="72" cy="128" r="40" fill="none" stroke="%s" stroke-width="14" stroke-dasharray="%.1f %.1f" stroke-dashoffset="%.1f"><title>%s: %d %s</title></circle>' % (
            d["colors"].get(n, FALLBACK["Other"]), max(L - 3, 0.5), C - L + 3, -off, esc(n), v, "repo" if v == 1 else "repos")
        off += L
    body += "</g>" + text(72, 131, str(tot), 22, TEXT, 700, "middle") + text(72, 146, "REPOS", 9, MUTED, 400, "middle", mono=True)
    for i, (n, v) in enumerate(items):
        y = 84 + i * 22
        body += '<rect x="150" y="%d" width="9" height="9" rx="3" fill="%s"/>' % (y - 8, d["colors"].get(n, FALLBACK["Other"]))
        body += text(167, y + 1, n, 12, TEXT) + text(370, y + 1, "%d %s" % (v, "repo" if v == 1 else "repos"), 12, SOFT, 400, "end")
    return card("LANGUAGES BY REPO", "Where my projects live", sample_pill(d, "%d repos" % tot), body)


def lang_commit(d):
    tots = {k: sum(v) for k, v in d["per_lang"].items()}
    items = sorted(tots.items(), key=lambda x: -x[1])[:5]
    all_ = sum(tots.values()) or 1
    mx = max([v for _, v in items] + [1])
    body = ""
    for i, (n, v) in enumerate(items):
        y = 88 + i * 24
        body += text(20, y + 4, n, 12, TEXT)
        body += '<rect x="100" y="%d" width="170" height="8" rx="4" fill="%s"/><rect x="100" y="%d" width="%.1f" height="8" rx="4" fill="%s"><title>%s: %s commits</title></rect>' % (y - 1, GRID, y - 1, max(170 * v / mx, 8), d["colors"].get(n, FALLBACK["Other"]), esc(n), num(v))
        body += text(370, y + 4, "%s · %d%%" % (num(v), round(100 * v / all_)), 12, SOFT, 400, "end")
    return card("LANGUAGES BY COMMIT", "Where my commits go", sample_pill(d, "%s commits" % num(all_)), body)


def lang_mix(d):
    items = sorted(((k, v) for k, v in d["per_lang"].items()), key=lambda x: -sum(x[1]))[:5]
    mx = max([max(v) for _, v in items] + [1])
    step = max(1, -(-mx // 4))
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500):
        if s >= step:
            step = s
            break
    ymax = step * 4
    x0, x1, yb, yt = 70, 820, 272, 116
    dx = (x1 - x0) / 11
    Y = lambda v: yb - (yb - yt) * v / ymax
    s = []
    for k in range(5):
        v = step * k
        s.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="%s"/>' % (x0, Y(v), x1, Y(v), GRID) + text(x0 - 12, Y(v) + 4, v, 11, MUTED, 400, "end", mono=True))
    for i in range(12):
        s.append(text(x0 + i * dx, yb + 22, MONTHS[(d["month_labels"][i] - 1) % 12], 11, MUTED, 400, "middle", mono=True))
    lx = 70
    for n, v in items:
        c = d["colors"].get(n, FALLBACK["Other"])
        s.append('<line x1="%d" y1="86" x2="%d" y2="86" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (lx, lx + 16, c) + text(lx + 24, 90, n, 12.5, TEXT))
        lx += 24 + len(n) * 7.2 + 26
    for n, v in items:
        c = d["colors"].get(n, FALLBACK["Other"])
        s.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>' % (
            " ".join("%.1f,%.1f" % (x0 + i * dx, Y(a)) for i, a in enumerate(v)), c))
        s.append('<circle cx="%d" cy="%.1f" r="3.5" fill="%s"/>' % (x1, Y(v[-1]), c))
        s.append("".join('<circle cx="%.1f" cy="%.1f" r="9" fill="transparent"><title>%s, %s: %d commits</title></circle>' % (
            x0 + i * dx, Y(a), esc(n), MONTHS[(d["month_labels"][i] - 1) % 12], a) for i, a in enumerate(v)))
    head = text(34, 40, "LANGUAGE MIX", 11, CYAN, 600, mono=True, ls="1.8") + text(34, 62, "Commits per language, by month", 18, TEXT, 700)
    head += text(826, 40, "WAITING FOR DATA" if d.get("waiting") else ("SAMPLE DATA" if d["sample"] else "LAST 12 MONTHS"), 11, MUTED, 400, "end", mono=True)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="860" height="340" viewBox="0 0 860 340" role="img" aria-label="Commits per language by month">'
            '<defs><clipPath id="r"><rect width="860" height="340" rx="14"/></clipPath></defs><g clip-path="url(#r)"><rect width="860" height="340" fill="%s" fill-opacity="%s"/>%s%s</g></svg>') % (FILL, FILL_OP, head, "".join(s))


TIERS = ["", "C", "B", "A", "S"]
TIER_COLORS = [GRID, MUTED, AMBER, CYAN, PURPLE]
CUP = "M7 4h10v5a5 5 0 0 1-10 0zM7 6H4v1.5A3.5 3.5 0 0 0 7.5 11M17 6h3v1.5a3.5 3.5 0 0 1-3.5 3.5M12 14v4M8.5 20h7"


def trophy_tile(x, name, unit, value, steps):
    tier = sum(1 for t in steps if value >= t)
    col = TIER_COLORS[tier]
    nxt = steps[tier] if tier < 4 else None
    prev = steps[tier - 1] if tier else 0
    frac = 1.0 if nxt is None else (value - prev) / (nxt - prev)
    tip = "%s: %s %s. %s" % (name, num(value), unit, "Top tier reached" if nxt is None else "%s more for tier %s" % (num(nxt - value), TIERS[tier + 1]))
    out = '<g transform="translate(%d,0)"><title>%s</title><rect width="100" height="130" rx="12" fill="%s" fill-opacity="%s"/>' % (x, esc(tip), FILL, FILL_OP)
    out += '<g transform="translate(34,12) scale(1.35)" fill="none" stroke="%s" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"><path d="%s"/></g>' % (col, CUP)
    out += text(50, 36, TIERS[tier] or "-", 10, col if tier else MUTED, 800, "middle")
    out += text(50, 70, name, 11, TEXT, 600, "middle") + text(50, 92, num(value), 17, TEXT, 700, "middle") + text(50, 106, unit, 10, MUTED, 400, "middle")
    out += '<rect x="20" y="116" width="60" height="4" rx="2" fill="%s"/><rect x="20" y="116" width="%.1f" height="4" rx="2" fill="%s"/></g>' % (GRID, max(60 * frac, 4 if tier else 0), col)
    return out


def trophies(d, first):
    years = max(date.today().year - d["joined"], 0) if d["joined"] else 0
    a = [("Stars", "stars", d["stars"], (1, 10, 50, 100)), ("Commits", "commits", sum(sum(v) for v in d["per_lang"].values()), (100, 500, 1000, 2500)),
         ("Followers", "followers", d["followers"], (5, 25, 100, 500)), ("Issues", "issues", d["issues"], (1, 10, 50, 100))]
    b = [("Pull requests", "opened", d["prs"], (5, 25, 100, 250)), ("Repos", "repos", d["repos"], (5, 15, 30, 60)),
         ("Reviews", "reviews", d["reviews"], (1, 10, 50, 100)), ("Experience", "years", years, (1, 2, 3, 5))]
    tiles = "".join(trophy_tile(i * 106, *t) for i, t in enumerate(a if first else b))
    return '<svg xmlns="http://www.w3.org/2000/svg" width="418" height="130" viewBox="0 0 418 130" role="img" aria-label="Achievements">%s</svg>' % tiles


FILES = {"assets/cards/trophies-1.svg": lambda d: trophies(d, True), "assets/cards/trophies-2.svg": lambda d: trophies(d, False),"assets/cards/overview.svg": overview, "assets/cards/streak.svg": streak, "assets/cards/languages.svg": languages,
         "assets/cards/time.svg": timecard, "assets/cards/weekday.svg": weekday, "assets/cards/profile.svg": profile,
         "assets/cards/lang-repo.svg": lang_repo, "assets/cards/lang-commit.svg": lang_commit, "assets/lang-mix.svg": lang_mix}


def main():
    global WAITING
    if "--placeholder" in sys.argv:
        d = placeholder()
        WAITING = True
    elif "--mock" in sys.argv:
        d = mock()
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Set GH_TOKEN (a GitHub token), or run with --mock for sample data.")
        d = fetch(os.environ.get("GH_USER", "hossain-shifat"), token)
    for rel, fn in FILES.items():
        path = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(fn(d))
        print("wrote", rel)


if __name__ == "__main__":
    main()
