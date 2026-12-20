import json
import sys
import unittest
import xml.dom.minidom
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bringup_svg  # noqa: E402
import contrib_list  # noqa: E402
import portrait_svg  # noqa: E402
import generate  # noqa: E402
import site_data  # noqa: E402
import tagline_svg  # noqa: E402
import wakatime  # noqa: E402
import data  # noqa: E402
from data import Group, PullRequest  # noqa: E402


def _group(name, n_merged, n_open=0):
    pr = lambda i, m: PullRequest("o/r", i, "fix: thing <&>", f"https://x/{i}", m, "2026-01-01")  # noqa: E731
    return Group(name, name.lower(), "https://x", "blurb", 5000,
                 tuple(pr(i, True) for i in range(n_merged)), tuple(pr(100 + i, False) for i in range(n_open)))


class BringupTest(unittest.TestCase):
    def test_svg_is_well_formed_and_escaped(self):
        svg = bringup_svg.render([_group("Navigation2", 3, 1), _group("DocsGPT", 1)])
        xml.dom.minidom.parseString(svg)
        self.assertIn("IN REVIEW", svg)
        self.assertNotIn("fix:", svg)

    def test_merged_lines_are_capped(self):
        lines = bringup_svg.build_lines([_group("A", 10)], max_prs=7)
        self.assertEqual(sum("MERGED ✓" in "".join(t for t, _ in l) for l in lines), 7)

    def test_status_column_is_aligned(self):
        g = Group("A", "a", "u", "b", 1, (PullRequest("o/r", 1, "x" * 200, "u", True, "d"),
                                          PullRequest("o/r", 2, "short", "u", True, "d")), ())
        widths = {len("".join(t for t, _ in l)) for l in bringup_svg.build_lines([g], 7) if "MERGED" in l[-1][0]}
        self.assertEqual(widths, {bringup_svg.TEXT_COLS})


class PortraitTest(unittest.TestCase):
    def test_svg_counts_points_and_merges_runs(self):
        grid = [[None, (8, 0), (2, 0)], [(0, 3), None, None]]
        svg = portrait_svg.render(grid, title="a<b")
        xml.dom.minidom.parseString(svg)
        self.assertIn("3 pts", svg)
        self.assertEqual(portrait_svg._row_spans(grid[0]), [(" ", None), ("@-", 0)])


class ReadmeTest(unittest.TestCase):
    def test_list_has_one_line_per_pr(self):
        block = contrib_list.render_block([_group("Navigation2", 3, 1)])
        self.assertEqual(block.count("\n- "), 4)
        self.assertIn("*(in review)*", block)
        self.assertIn("3 merged + 1 in review", block)

    def test_logo_uses_org_from_url(self):
        g = Group("Nav2", "nav2", "https://github.com/ros-navigation/navigation2", "b", 1, (), ())
        self.assertIn("https://github.com/ros-navigation.png", contrib_list.render_block([g]))

    def test_replace_block_requires_markers(self):
        with self.assertRaises(ValueError):
            generate.replace_block("no markers", "x")
        out = generate.replace_block(f"a{generate.MARK_START}old{generate.MARK_END}b", "new")
        self.assertIn("new", out)
        self.assertNotIn("old", out)


class OrderTest(unittest.TestCase):
    def _g(self, name, dates, robotics):
        prs = tuple(PullRequest("o/r", i, "t", "u", True, d) for i, d in enumerate(dates))
        return Group(name, name, "u", "b", 1, prs, (), robotics)

    def test_robotics_first_by_merged_count_then_rest_by_recency(self):
        groups = [self._g("hobby_old", ["2021-01-01"], False), self._g("bot_one", ["2026-12-01"], True),
                  self._g("hobby_new", ["2026-12-19"], False), self._g("bot_many", ["2026-01-01"] * 3, True)]
        self.assertEqual([g.name for g in data.order_groups(groups)],
                         ["bot_many", "bot_one", "hobby_new", "hobby_old"])

    def test_is_robotics_repo(self):
        info = lambda d, t=(): {"description": d, "topics": set(t), "stars": 0}  # noqa: E731
        self.assertTrue(data.is_robotics_repo("a/b", info("", ["ros2"])))
        self.assertTrue(data.is_robotics_repo("a/b", info("Official ROS Driver for DepthAI Sensors.")))
        self.assertTrue(data.is_robotics_repo("SteveMacenski/slam_toolbox", info("")))
        self.assertFalse(data.is_robotics_repo("xonsh/xonsh", info("Python-powered shell", ["python"])))


class WakaTimeTest(unittest.TestCase):
    def test_human_matches_wakatime_format(self):
        self.assertEqual(wakatime.human(134364), "37 hrs 19 mins")
        self.assertEqual(wakatime.human(3660), "1 hr 1 min")
        self.assertEqual(wakatime.human(2700), "45 mins")
        self.assertEqual(wakatime.human(6993079), "1,942 hrs 31 mins")

    def test_average_skips_idle_days(self):
        days = [{"grand_total": {"total_seconds": s}} for s in (3600, 7200, 0)]
        s = wakatime.summarize(days, 10)
        self.assertEqual((s["week"], s["active_days"], s["daily_average"]), (10800, 2, 5400))

    def test_card_has_a_bar_per_day_in_both_themes(self):
        days = [{"range": {"date": f"2026-12-{14 + i}"}, "grand_total": {"total_seconds": s}}
                for i, s in enumerate((33592, 23403, 25448, 17721, 18583, 15614, 0))]
        s = wakatime.summarize(days, 6993079)
        self.assertEqual(wakatime.short(s["week"]), "37h 19m")
        for theme in wakatime.THEMES:
            svg = wakatime.render_svg(s, theme)
            xml.dom.minidom.parseString(svg)
            self.assertEqual(svg.count('attributeName="height"'), 7)
            self.assertIn("1,942h", svg)
        block = wakatime.render_block(s, "https://wakatime.com/@x")
        self.assertIn("assets/wakatime-dark.svg", block)
        self.assertIn('alt="37 hrs 19 mins of coding', block)


class SiteDataTest(unittest.TestCase):
    def test_groups_and_wakatime_round_trip_as_json(self):
        g = Group("Nav2", "nav2", "https://github.com/ros-navigation/navigation2", "b", 5200,
                  (PullRequest("ros-navigation/navigation2", 6933, "fix: undock <&>", "u", True, "d"),), (), True)
        days = [{"range": {"date": "2026-12-14"}, "grand_total": {"total_seconds": 3600.4}}]
        site = json.loads(site_data.dumps(site_data.build([g], wakatime.summarize(days, 7200))))
        self.assertEqual(site["groups"][0]["icon"], "ros-navigation")
        self.assertEqual(site["groups"][0]["prs"], [["ros-navigation/navigation2", 6933, "Undock <&>"]])
        self.assertTrue(site["groups"][0]["robotics"])
        self.assertEqual(site["wakatime"], {"total": 3600, "average": 3600, "lifetime": 7200,
                                            "days": [["2026-12-14", 3600]]})

    def test_wakatime_outage_keeps_previous_numbers(self):
        site = site_data.build([_group("A", 1)], None, {"wakatime": {"total": 1}})
        self.assertEqual(site["wakatime"], {"total": 1})


class TaglineTest(unittest.TestCase):
    def test_both_themes_render_valid_svg_with_count(self):
        for theme in tagline_svg.THEMES:
            svg = tagline_svg.render(theme, 21)
            xml.dom.minidom.parseString(svg)
            self.assertIn("21 upstream PRs merged", svg)
            self.assertNotIn("{{", svg)

    def test_named_block_replacement(self):
        out = generate.replace_block("a<!-- WAKATIME:START -->x<!-- WAKATIME:END -->b", "y", "WAKATIME")
        self.assertEqual(out, "a<!-- WAKATIME:START -->\ny\n<!-- WAKATIME:END -->b")


if __name__ == "__main__":
    unittest.main()
