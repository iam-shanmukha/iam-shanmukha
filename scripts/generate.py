"""Regenerate the README's generated parts: bringup.svg, the living tagline, contributions and WakaTime stats.

Usage: GITHUB_TOKEN=... python3 scripts/generate.py
"""
import json
import re
import sys
from pathlib import Path

import bringup_svg
import contrib_list
import data
import gh_api
import site_data
import tagline_svg
import wakatime

ROOT = Path(__file__).resolve().parent.parent
MARK_START, MARK_END = "<!-- CONTRIB:START -->", "<!-- CONTRIB:END -->"


def replace_block(readme, block, name="CONTRIB"):
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    pattern = re.compile(re.escape(start) + r".*?" + re.escape(end), re.S)
    if not pattern.search(readme):
        raise ValueError(f"README is missing {name} markers")
    return pattern.sub(lambda _: f"{start}\n{block}\n{end}", readme)


def main():
    config = json.loads((ROOT / "scripts" / "config.json").read_text(encoding="utf-8"))
    groups = data.build_groups(config)
    if not groups:
        raise RuntimeError("no contribution groups found; refusing to overwrite assets")
    merged_total = sum(len(g.merged) for g in groups)
    assets = ROOT / "assets"
    (assets / "bringup.svg").write_text(bringup_svg.render(groups, config["max_bringup_prs"]), encoding="utf-8")
    for theme in tagline_svg.THEMES:
        (assets / f"tagline-{theme}.svg").write_text(tagline_svg.render(theme, merged_total), encoding="utf-8")

    readme = ROOT / "README.md"
    text = replace_block(readme.read_text(encoding="utf-8"), contrib_list.render_block(groups))
    waka = config.get("wakatime")
    stats = None
    if waka:
        try:  # a WakaTime outage keeps yesterday's numbers instead of failing the whole refresh
            stats = wakatime.fetch(waka)
            for theme in wakatime.THEMES:
                (assets / f"wakatime-{theme}.svg").write_text(wakatime.render_svg(stats, theme), encoding="utf-8")
            text = replace_block(text, wakatime.render_block(stats, waka["profile_url"]), "WAKATIME")
        except Exception as exc:  # noqa: BLE001
            stats = None
            print(f"wakatime skipped: {exc}", file=sys.stderr)
    readme.write_text(text, encoding="utf-8")

    site_file = assets / "site-data.json"  # read by iam-shanmukha.github.io
    try:
        previous = json.loads(site_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = None
    site_file.write_text(site_data.dumps(site_data.build(groups, stats, previous)), encoding="utf-8")
    print(f"groups={len(groups)} merged={merged_total}")


if __name__ == "__main__":
    try:
        main()
    except (gh_api.GitHubError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
