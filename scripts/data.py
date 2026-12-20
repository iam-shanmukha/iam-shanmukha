"""Fetch merged/open upstream PRs and organise them into display groups."""
import re
from dataclasses import dataclass, field
from fnmatch import fnmatch

import gh_api

@dataclass(frozen=True)
class PullRequest:
    repo: str
    number: int
    title: str
    url: str
    merged: bool
    date: str


@dataclass(frozen=True)
class Group:
    name: str
    label: str
    url: str
    blurb: str
    stars: int
    merged: tuple = field(default_factory=tuple)
    open: tuple = field(default_factory=tuple)
    robotics: bool = False


def _search_prs(login, state, overrides=None):
    query = f"author:{login} type:pr is:public " + ("is:merged" if state == "merged" else "is:open")
    items = gh_api.rest("/search/issues", q=query, per_page=100, sort="created", order="desc")["items"]
    prs = []
    for item in items:
        repo = item["repository_url"].split("/repos/", 1)[1]
        prs.append(PullRequest(
            repo=repo,
            number=item["number"],
            title=(overrides or {}).get(f"{repo}#{item['number']}", item["title"].strip()),
            url=item["html_url"],
            merged=state == "merged",
            date=(item.get("closed_at") or item["created_at"])[:10],
        ))
    return prs


ROBOTICS_TOPICS = {"robotics", "robot", "ros", "ros2", "slam", "lidar", "navigation", "autonomous-driving",
                   "autonomous-vehicles", "self-driving", "point-cloud", "drone", "px4", "ardupilot", "gazebo", "moveit"}
ROBOTICS_WORDS = re.compile(r"\b(ROS ?2?|SLAM|lidar|robot\w*|autonomous|self-driving|drones?)\b", re.I)


def _repo(repo, cache):
    if repo not in cache:
        info = gh_api.rest(f"/repos/{repo}")
        cache[repo] = {"stars": info["stargazers_count"], "description": (info.get("description") or "").strip(),
                       "topics": set(info.get("topics") or [])}
    return cache[repo]


def _stars(repo, cache):
    return _repo(repo, cache)["stars"]


def is_robotics_repo(repo, info):
    """Decide from the repo's own topics, description and name; no config needed."""
    text = f"{info['description']} {repo.split('/')[1].replace('_', ' ').replace('-', ' ')}"
    return bool(info["topics"] & ROBOTICS_TOPICS) or bool(ROBOTICS_WORDS.search(text))


def _blurb(description, fallback):
    """First sentence of the repo description, kept short."""
    text = re.split(r"(?<=[.!?])\s", description, maxsplit=1)[0].rstrip(".!? ") if description else ""
    if len(text) > 70:
        text = text[:70].rsplit(" ", 1)[0] + "…"
    return text or fallback


def _matches(repo, patterns):
    return any(fnmatch(repo.lower(), p.lower()) for p in patterns)


def build_groups(config):
    login = config["login"]
    skip = [f"{login}/*", *config.get("exclude", [])]
    merged = [p for p in _search_prs(login, "merged", config.get("title_overrides")) if not _matches(p.repo, skip)]
    opened = [p for p in _search_prs(login, "open", config.get("title_overrides")) if not _matches(p.repo, skip)]
    cache = {}
    groups, claimed = [], set()

    for spec in config["groups"]:
        g_merged = tuple(p for p in merged if _matches(p.repo, spec["match"]))
        g_open = tuple(p for p in opened if _matches(p.repo, spec["match"]))
        claimed.update(p.repo for p in g_merged)
        if g_merged:
            robotics = any(is_robotics_repo(r, _repo(r, cache)) for r in {p.repo for p in g_merged})
            groups.append(Group(spec["name"], spec["label"], spec["url"], spec["blurb"],
                                _stars(spec["star_repo"], cache), g_merged, g_open, robotics))

    # Auto-promote new repos that aren't configured: any robotics repo, or any other repo with enough stars.
    for repo in dict.fromkeys(p.repo for p in merged if p.repo not in claimed):
        info = _repo(repo, cache)
        robotics = is_robotics_repo(repo, info)
        if robotics or info["stars"] >= config["auto_include_min_stars"]:
            name = repo.split("/")[1]
            groups.append(Group(name, name.lower().replace("-", "_"), f"https://github.com/{repo}",
                                _blurb(info["description"], repo), info["stars"],
                                tuple(p for p in merged if p.repo == repo),
                                tuple(p for p in opened if p.repo == repo), robotics))
    return order_groups(groups)


def order_groups(groups):
    """Robotics first (most merged PRs, then most recent); then the rest, most recent merge first."""
    latest = lambda g: max(p.date for p in g.merged)  # noqa: E731
    robotics = sorted((g for g in groups if g.robotics), key=lambda g: (len(g.merged), latest(g)), reverse=True)
    rest = sorted((g for g in groups if not g.robotics), key=latest, reverse=True)
    return robotics + rest
