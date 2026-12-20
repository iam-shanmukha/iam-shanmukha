"""assets/site-data.json: what the portfolio site (iam-shanmukha.github.io) reads, from the same data as the README."""
import datetime
import json

from contrib_list import _title


def _icon(g):
    parts = g.url.rstrip("/").split("/")
    if len(parts) > 3:
        return parts[3]
    return g.merged[0].repo.split("/")[0] if g.merged else ""


def build(groups, stats=None, previous=None):
    """stats is wakatime.fetch()'s result; without it, yesterday's WakaTime numbers are kept."""
    waka = (previous or {}).get("wakatime")
    if stats:
        waka = {"total": round(stats["week"]), "average": round(stats["daily_average"]),
                "lifetime": round(stats["lifetime"]), "days": [[d, round(s)] for d, s in stats.get("days", [])[-7:]]}
    out = {
        "updated": datetime.date.today().isoformat(),
        "groups": [{"name": g.name, "url": g.url, "icon": _icon(g), "blurb": g.blurb, "stars": g.stars,
                    "robotics": g.robotics, "prs": [[p.repo, p.number, _title(p.title)] for p in g.merged]}
                   for g in groups if g.merged],
    }
    if waka:
        out["wakatime"] = waka
    return out


def dumps(site):
    return json.dumps(site, ensure_ascii=False, indent=1) + "\n"
