"""WakaTime numbers that match the dashboard (last 7 days, daily average, lifetime), drawn as a small card."""
import datetime
import json
import urllib.request

API = "https://wakatime.com/api/v1"

THEMES = {
    "light": {"FG": "#1f2328", "MUTED": "#59636e", "BORDER": "#d1d9e0", "BAR": "#1a7f37", "IDLE": "#d1d9e0"},
    "dark": {"FG": "#f0f6fc", "MUTED": "#9198a1", "BORDER": "#3d444d", "BAR": "#3fb950", "IDLE": "#3d444d"},
}
W, H = 470, 84
BAR_X, BAR_STEP, BAR_W, BAR_BASE, BAR_MAX = 328, 19, 10, 62, 30
FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif'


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


def short(seconds):
    """Compact card format: '37h 19m', '6h 05m', '45m'."""
    hrs, mins = divmod(int(seconds // 60), 60)
    return f"{hrs:,}h {mins:02d}m" if hrs else f"{mins}m"


def summarize(days, lifetime_seconds):
    """Dashboard maths: total over the range, average over days with activity."""
    secs = [d["grand_total"]["total_seconds"] for d in days]
    total = sum(secs)
    active = sum(1 for s in secs if s > 0)
    return {"week": total, "active_days": active,
            "daily_average": total / active if active else 0, "lifetime": lifetime_seconds,
            "days": [(d.get("range", {}).get("date", ""), s) for d, s in zip(days, secs)]}


def fetch(cfg):
    days = _get(cfg["share_url"])["data"]
    stats = _get(f"{API}/users/{cfg['user_id']}/stats/all_time")["data"]
    return summarize(days, stats["total_seconds_including_other_language"])


def _weekday(date):
    try:
        return datetime.date.fromisoformat(date).strftime("%a")[0]
    except ValueError:
        return ""


def render_svg(s, theme):
    """Three stats and a bar per day; bars grow in once, everything else is static text."""
    c = THEMES[theme]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
        f'aria-label="{human(s["week"])} of coding in the last 7 days">',
        f"<style>text{{font-family:{FONT};font-variant-numeric:tabular-nums}}"
        f".v{{font-size:18px;font-weight:600;fill:{c['FG']}}}.l{{font-size:11.5px;fill:{c['MUTED']}}}"
        f".h{{font-size:12px;font-weight:600;fill:{c['MUTED']}}}.d{{font-size:10px;fill:{c['MUTED']}}}</style>",
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="6" fill="none" stroke="{c["BORDER"]}"/>',
        '<text class="h" x="18" y="24">Coding activity</text>',
        f'<text class="h" x="{W - 18}" y="24" text-anchor="end" style="font-weight:400">WakaTime</text>',
    ]
    stats = [(short(s["week"]), "last 7 days"), (short(s["daily_average"]), "daily average"),
             (f"{int(s['lifetime'] // 3600):,}h", "lifetime")]
    for i, (value, label) in enumerate(stats):
        x = 18 + i * 104
        if i:
            out.append(f'<line x1="{x - 12}" y1="40" x2="{x - 12}" y2="74" stroke="{c["BORDER"]}"/>')
        out.append(f'<text class="v" x="{x}" y="54">{value}</text><text class="l" x="{x}" y="72">{label}</text>')

    days = s.get("days", [])[-7:]
    peak = max((sec for _, sec in days), default=0) or 1
    for i, (date, sec) in enumerate(days):
        x = BAR_X + i * BAR_STEP
        h = max(2, round(BAR_MAX * sec / peak)) if sec > 0 else 2
        fill = c["BAR"] if sec > 0 else c["IDLE"]
        delay, grow = 0.15 + i * 0.07, 0.7
        dur = delay + grow
        k = f"0;{delay / dur:.3f};1"
        anim = (f'<animate attributeName="height" dur="{dur:.2f}s" fill="freeze" keyTimes="{k}" values="0;0;{h}"/>'
                f'<animate attributeName="y" dur="{dur:.2f}s" fill="freeze" keyTimes="{k}" '
                f'values="{BAR_BASE};{BAR_BASE};{BAR_BASE - h}"/>')
        out.append(f'<rect x="{x}" y="{BAR_BASE - h}" width="{BAR_W}" height="{h}" rx="2" fill="{fill}">'
                   f"<title>{date}: {human(sec)}</title>{anim}</rect>")
        out.append(f'<text class="d" x="{x + BAR_W / 2:g}" y="76" text-anchor="middle">{_weekday(date)}</text>')
    out.append("</svg>\n")
    return "\n".join(out)


def render_block(s, profile_url):
    """README markup: the themed card, linked to the WakaTime profile, with the full numbers as alt text."""
    alt = (f"{human(s['week'])} of coding in the last 7 days · {human(s['daily_average'])} a day · "
           f"{human(s['lifetime'])} lifetime (WakaTime)")
    return (f'<a href="{profile_url}"><picture><source media="(prefers-color-scheme: dark)" '
            f'srcset="assets/wakatime-dark.svg"><img src="assets/wakatime-light.svg" alt="{alt}" width="{W}" />'
            f"</picture></a>")
