"""Generate self-hosted GitHub profile cards (stats, languages, activity) as SVG.

Usage: GITHUB_TOKEN=... python scripts/generate_stats.py [login]
Writes assets/stats.svg, assets/languages.svg and assets/activity.svg.
"""
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape

LOGIN = sys.argv[1] if len(sys.argv) > 1 else "jadofils"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
ACCENT = "#2F81F7"
TEXT = "#8b949e"
BORDER = "#8b949e"
EXCLUDED_LANGS = {"Jupyter Notebook"}
# Repos whose byte counts are dominated by committed third-party code (virtualenv, vendored libraries).
EXCLUDED_LANG_REPOS = {"ecommerceWithPython", "At-Home-online-shop"}

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100, after: $cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def gql(variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={
            "Authorization": f"bearer {os.environ['GITHUB_TOKEN']}",
            "Content-Type": "application/json",
            "User-Agent": "profile-stats-generator",
        },
    )
    with urllib.request.urlopen(req) as resp:
        body = json.load(resp)
    if "errors" in body:
        raise SystemExit(body["errors"])
    return body["data"]["user"]


def fetch():
    cursor, repos, user = None, [], None
    while True:
        user = gql({"login": LOGIN, "cursor": cursor})
        page = user["repositories"]
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]
    return user, repos


def card(width, height, title, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">
<style>
  .t {{ font: 600 18px 'Segoe UI', Ubuntu, Helvetica, Arial, sans-serif; fill: {ACCENT}; }}
  .l {{ font: 400 14px 'Segoe UI', Ubuntu, Helvetica, Arial, sans-serif; fill: {TEXT}; }}
  .v {{ font: 700 14px 'Segoe UI', Ubuntu, Helvetica, Arial, sans-serif; fill: {ACCENT}; }}
  .s {{ font: 400 11px 'Segoe UI', Ubuntu, Helvetica, Arial, sans-serif; fill: {TEXT}; }}
</style>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="none" stroke="{BORDER}" stroke-opacity="0.35"/>
<text x="25" y="38" class="t">{escape(title)}</text>
{body}
</svg>
"""


def stats_svg(user, repos):
    cc = user["contributionsCollection"]
    rows = [
        ("Original repositories", user["repositories"]["totalCount"]),
        ("Stars earned", sum(r["stargazerCount"] for r in repos)),
        ("Contributions (last year)", cc["contributionCalendar"]["totalContributions"]),
        ("Commits (last year)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
        ("Pull requests (last year)", cc["totalPullRequestContributions"]),
        ("Followers", user["followers"]["totalCount"]),
    ]
    body = []
    for i, (label, value) in enumerate(rows):
        y = 72 + i * 25
        body.append(f'<circle cx="31" cy="{y - 5}" r="4" fill="{ACCENT}"/>')
        body.append(f'<text x="45" y="{y}" class="l">{label}</text>')
        body.append(f'<text x="420" y="{y}" class="v" text-anchor="end">{value:,}</text>')
    return card(450, 225, "GitHub Stats", "\n".join(body))


def languages_svg(repos):
    totals, colors = {}, {}
    for r in repos:
        if r["name"] in EXCLUDED_LANG_REPOS:
            continue
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            if name in EXCLUDED_LANGS:
                continue
            totals[name] = totals.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or "#858585"
    top = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:8]
    total = sum(v for _, v in top) or 1
    body, x = [], 25.0
    bar_w = 400
    body.append(f'<clipPath id="c"><rect x="25" y="55" width="{bar_w}" height="10" rx="5"/></clipPath><g clip-path="url(#c)">')
    for name, size in top:
        w = bar_w * size / total
        body.append(f'<rect x="{x:.2f}" y="55" width="{w:.2f}" height="10" fill="{colors[name]}"/>')
        x += w
    body.append("</g>")
    for i, (name, size) in enumerate(top):
        col, row = i % 2, i // 2
        cx, cy = 30 + col * 210, 95 + row * 28
        pct = 100 * size / total
        body.append(f'<circle cx="{cx}" cy="{cy - 5}" r="5" fill="{colors[name]}"/>')
        body.append(f'<text x="{cx + 12}" y="{cy}" class="l">{escape(name)} <tspan class="s">{pct:.1f}%</tspan></text>')
    return card(450, 225, "Most Used Languages", "\n".join(body))


def activity_svg(user):
    days = [d for w in user["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days = days[-31:]
    counts = [d["contributionCount"] for d in days]
    width, height = 900, 260
    left, right, top, bottom = 50, 25, 60, 45
    pw, ph = width - left - right, height - top - bottom
    peak = max(max(counts), 1)
    step = pw / (len(counts) - 1)
    pts = [(left + i * step, top + ph - ph * c / peak) for i, c in enumerate(counts)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"{left},{top + ph} {line} {left + pw},{top + ph}"
    body = [
        '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{ACCENT}" stop-opacity="0.35"/><stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></linearGradient></defs>',
        f'<line x1="{left}" y1="{top + ph}" x2="{left + pw}" y2="{top + ph}" stroke="{BORDER}" stroke-opacity="0.35"/>',
        f'<text x="{left - 10}" y="{top + 4}" class="s" text-anchor="end">{peak}</text>',
        f'<text x="{left - 10}" y="{top + ph + 4}" class="s" text-anchor="end">0</text>',
        f'<polygon points="{area}" fill="url(#g)"/>',
        f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>',
    ]
    for (x, y), d in zip(pts, days):
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{ACCENT}"><title>{d["date"]}: {d["contributionCount"]}</title></circle>')
    for i in range(0, len(days), 5):
        x = pts[i][0]
        label = date.fromisoformat(days[i]["date"]).strftime("%b %d")
        body.append(f'<text x="{x:.1f}" y="{top + ph + 22}" class="s" text-anchor="middle">{label}</text>')
    return card(width, height, "Contribution Activity (last 31 days)", "\n".join(body))


def main():
    user, repos = fetch()
    os.makedirs(OUT, exist_ok=True)
    for name, svg in (
        ("stats.svg", stats_svg(user, repos)),
        ("languages.svg", languages_svg(repos)),
        ("activity.svg", activity_svg(user)),
    ):
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        print("wrote", name)


if __name__ == "__main__":
    main()
