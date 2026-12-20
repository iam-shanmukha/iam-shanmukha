"""The 'living tagline': plain README text that a robot periodically LiDAR-scans and rebuilds.

Rendered once per GitHub theme and shown through <picture>, so it matches the page exactly.
"""
from pathlib import Path
from xml.sax.saxutils import escape

TEMPLATE = Path(__file__).with_name("tagline_template.svg")

THEMES = {
    "light": {"FG": "#1f2328", "PC": "#1a7f37", "BODY": "#24292f", "WHEEL": "#818b98"},
    "dark": {"FG": "#f0f6fc", "PC": "#3fb950", "BODY": "#d1d9e0", "WHEEL": "#656c76"},
}

PHRASE_A = ("Robotics Engineer", " · ROS 2 · Nav2 · autonomous vehicles")
PHRASE_B_REST = " · Nav2 · SLAM · LiDAR · ROS"


def render(theme, merged_total):
    values = {
        "A_BOLD": PHRASE_A[0], "A_REST": PHRASE_A[1],
        "B_BOLD": f"{merged_total} upstream PRs merged", "B_REST": PHRASE_B_REST,
    }
    svg = TEMPLATE.read_text(encoding="utf-8")
    for key, text in values.items():
        svg = svg.replace("{{" + key + "}}", escape(text))
    for key, colour in THEMES[theme].items():
        svg = svg.replace("{{" + key + "}}", colour)
    if "{{" in svg:
        raise ValueError("tagline template has unfilled placeholders")
    return svg
