"""Generate profile cards from GitHub's public contribution calendar and repositories."""
import collections
import datetime as dt
import json
import os
import urllib.request
from xml.sax.saxutils import escape

USER = "Cdaprod"


def api(url, payload=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-cards"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    data = json.dumps(payload).encode() if payload is not None else None
    if data:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


def streaks(days, today):
    counts = {dt.date.fromisoformat(day["date"]): day["contributionCount"] for day in days}
    longest = run = 0
    for date in sorted(counts):
        run = run + 1 if counts[date] else 0
        longest = max(longest, run)
    cursor = today if counts.get(today, 0) else today - dt.timedelta(days=1)
    current = 0
    while counts.get(cursor, 0):
        current += 1
        cursor -= dt.timedelta(days=1)
    return current, longest


def card(title, rows, footer):
    height = 86 + 29 * len(rows)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="560" height="{height}" viewBox="0 0 560 {height}" role="img">',
             f'<title>{escape(title)}</title>',
             f'<rect x="1" y="1" width="558" height="{height-2}" rx="12" fill="#161b22" stroke="#30363d"/>',
             f'<text x="22" y="32" fill="#e6edf3" font-family="Arial,sans-serif" font-size="19" font-weight="bold">{escape(title)}</text>']
    for i, (label, value) in enumerate(rows):
        y = 62 + i * 29
        parts.append(f'<text x="22" y="{y}" fill="#c9d1d9" font-family="Arial,sans-serif" font-size="15">{escape(label)}</text>')
        parts.append(f'<text x="538" y="{y}" text-anchor="end" fill="#56d364" font-family="Arial,sans-serif" font-size="16" font-weight="bold">{escape(str(value))}</text>')
    parts.append(f'<text x="22" y="{height-15}" fill="#8b949e" font-family="Arial,sans-serif" font-size="12">{escape(footer)}</text></svg>')
    return "".join(parts)


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=364)
    query = """query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) { contributionsCollection(from:$from,to:$to) {
        contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
      } }
    }"""
    result = api("https://api.github.com/graphql", {"query": query, "variables": {
        "login": USER, "from": str(start) + "T00:00:00Z", "to": str(today) + "T23:59:59Z"}})
    if result.get("errors"):
        raise RuntimeError(result["errors"])
    calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    current, longest = streaks(days, today)
    languages = collections.Counter()
    for page in range(1, 101):
        repos = api(f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}")
        for repo in repos:
            if not repo["fork"] and repo.get("language"):
                languages[repo["language"]] += 1
        if len(repos) < 100:
            break
    cards = {
        "contributions.svg": card("GitHub contributions", [
            ("Contributions", f'{calendar["totalContributions"]:,}'),
            ("Current streak", f"{current} days"),
            ("Longest streak in period", f"{longest} days")], f"{start} to {today} UTC"),
        "languages.svg": card("Public repositories by primary language",
                              languages.most_common(8), f"Owned, non-fork repositories • {today} UTC")
    }
    os.makedirs("assets/generated", exist_ok=True)
    for name, svg in cards.items():
        with open("assets/generated/" + name, "w", encoding="utf-8") as output:
            output.write(svg + "\n")


if __name__ == "__main__":
    main()
