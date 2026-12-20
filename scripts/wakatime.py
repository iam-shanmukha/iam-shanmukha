"""WakaTime numbers that match the dashboard: last 7 days, daily average, lifetime."""
import json
import urllib.request

API = "https://wakatime.com/api/v1"


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-readme-generator"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def human(seconds):
    """Format like WakaTime does: '37 hrs 19 mins', '1 hr 5 mins', '45 mins'."""
    hrs, mins = divmod(int(seconds // 60), 60)
    parts = []
    if hrs:
        parts.append(f"{hrs:,} hr{'s' if hrs != 1 else ''}")
    if mins or not hrs:
        parts.append(f"{mins} min{'s' if mins != 1 else ''}")
    return " ".join(parts)


def summarize(days, lifetime_seconds):
    """Dashboard maths: total over the range, average over days with activity."""
    secs = [d["grand_total"]["total_seconds"] for d in days]
    total = sum(secs)
    active = sum(1 for s in secs if s > 0)
    return {"week": total, "active_days": active,
            "daily_average": total / active if active else 0, "lifetime": lifetime_seconds}


def fetch(cfg):
    days = _get(cfg["share_url"])["data"]
    stats = _get(f"{API}/users/{cfg['user_id']}/stats/all_time")["data"]
    return summarize(days, stats["total_seconds_including_other_language"])


def render_line(s, profile_url):
    return (f"⏱️ **{human(s['week'])}** of coding in the last 7 days · {human(s['daily_average'])} a day · "
            f"**{human(s['lifetime'])}** lifetime · [WakaTime]({profile_url})")
