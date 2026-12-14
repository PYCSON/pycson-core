"""Draw the README figure from the shipped backtest results (stdlib only).

    python3 -m pycson_scan.figures

Reads ``results/backtest_351_days/by_day.csv`` and writes two SVG files, one
for light and one for dark pages, to ``docs/``. The figure shows how many
contract families cleared the profit hurdle on each backtested day: a wash for
the daily count and a line for its trailing 7-day average.

The output is deterministic, and a test regenerates it and compares it with the
committed files, so the picture cannot drift away from the data.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
BY_DAY = ROOT / "results" / "backtest_351_days" / "by_day.csv"
OUT_DIR = ROOT / "docs"
SCENARIO = "ladder3"  # the conservative price scenario
RULE_CHANGE = date(2026, 5, 21)
WINDOW = 7

WIDTH, HEIGHT = 900, 380
LEFT, RIGHT, TOP, BOTTOM = 46, 84, 96, 40
Y_MAX, Y_STEP = 25, 5
FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# One hue (slot 1 of the palette), stepped separately for each surface.
THEMES = {
    "light": {"surface": "#ffffff", "ink": "#191919", "ink2": "#666666", "grid": "#e7e7e7",
              "axis": "#c2c2c2", "series": "#257de0"},
    "dark": {"surface": "#191919", "ink": "#efefef", "ink2": "#9c9c9c", "grid": "#303030",
             "axis": "#474747", "series": "#338ced"},
}


@dataclass(frozen=True)
class Series:
    days: tuple[date, ...]
    counts: tuple[int, ...]
    average: tuple[float, ...]

    @property
    def peak_index(self) -> int:
        return max(range(len(self.average)), key=lambda i: (self.average[i], -i))


def load_series(path: Path = BY_DAY, scenario: str = SCENARIO) -> Series:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.reader(handle)][1:]
    picked = sorted((date.fromisoformat(r[1]), int(r[2])) for r in rows if r[0] == scenario)
    days = tuple(d for d, _ in picked)
    if not days or any(b - a != timedelta(days=1) for a, b in zip(days, days[1:])):
        raise ValueError("the daily series must be non-empty and have no gaps")
    counts = tuple(c for _, c in picked)
    average = tuple(
        sum(counts[max(0, i - WINDOW + 1): i + 1]) / len(counts[max(0, i - WINDOW + 1): i + 1])
        for i in range(len(counts))
    )
    return Series(days, counts, average)


def _n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def render(series: Series, theme: str) -> str:
    c = THEMES[theme]
    plot_w, plot_h = WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM
    n = len(series.days)
    if max(series.counts) > Y_MAX:
        raise ValueError("a daily count exceeds the y-axis")

    def x(i: float) -> float:
        return LEFT + plot_w * i / (n - 1)

    def y(value: float) -> float:
        return TOP + plot_h * (1 - value / Y_MAX)

    first, last = series.days[0], series.days[-1]
    span = f"{first.day} {MONTHS[first.month - 1]} {first.year} to {last.day} {MONTHS[last.month - 1]} {last.year}"
    peak = series.peak_index
    title = "Paper opportunities per day over one year of backtest"
    subtitle = (f"Contract families clearing ¥20 and 5% expected profit, conservative price "
                f"scenario, {span}")
    description = (
        f"Daily count of qualifying contract families from {span}. The 7-day average is "
        f"{series.average[0]:.1f} at the start, peaks at {series.average[peak]:.1f} on "
        f"{series.days[peak].isoformat()} after the rule change of {RULE_CHANGE.isoformat()}, and is "
        f"{series.average[-1]:.1f} at the end.")

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" '
        f'height="{HEIGHT}" role="img" aria-labelledby="t d" font-family="{FONT}">',
        f'<title id="t">{escape(title)}</title>',
        f'<desc id="d">{escape(description)}</desc>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="8" fill="{c["surface"]}"/>',
        f'<text x="{LEFT - 26}" y="30" font-size="15" font-weight="600" fill="{c["ink"]}">{escape(title)}</text>',
        f'<text x="{LEFT - 26}" y="50" font-size="12" fill="{c["ink2"]}">{escape(subtitle)}</text>',
        # legend: one hue, two marks
        f'<rect x="{LEFT - 26}" y="63" width="14" height="10" rx="2" fill="{c["series"]}" fill-opacity="0.22"/>',
        f'<text x="{LEFT - 7}" y="72" font-size="12" fill="{c["ink2"]}">daily count</text>',
        f'<path d="M{LEFT + 76} 68H{LEFT + 94}" stroke="{c["series"]}" stroke-width="2" stroke-linecap="round"/>',
        f'<text x="{LEFT + 100}" y="72" font-size="12" fill="{c["ink2"]}">7-day average</text>',
    ]

    for value in range(0, Y_MAX + 1, Y_STEP):
        colour = c["axis"] if value == 0 else c["grid"]
        out.append(f'<path d="M{LEFT} {_n(y(value))}H{WIDTH - RIGHT}" stroke="{colour}" stroke-width="1"/>')
        out.append(f'<text x="{LEFT - 8}" y="{_n(y(value) + 4)}" font-size="11" text-anchor="end" '
                   f'fill="{c["ink2"]}">{value}</text>')

    for i, day in enumerate(series.days):
        if day.day == 1 or i == 0:
            label = MONTHS[day.month - 1] + (f" {day.year}" if day.month == 1 or i == 0 else "")
            out.append(f'<path d="M{_n(x(i))} {_n(y(0))}v5" stroke="{c["axis"]}" stroke-width="1"/>')
            out.append(f'<text x="{_n(x(i))}" y="{_n(y(0) + 20)}" font-size="11" fill="{c["ink2"]}">{label}</text>')

    # daily count: a step-shaped wash
    half = plot_w / (n - 1) / 2
    steps = [f"M{_n(x(0))} {_n(y(0))}"]
    for i, count in enumerate(series.counts):
        left, right = max(x(i) - half, LEFT), min(x(i) + half, WIDTH - RIGHT)
        steps.append(f"L{_n(left)} {_n(y(count))}H{_n(right)}")
    steps.append(f"L{_n(x(n - 1))} {_n(y(0))}Z")
    out.append(f'<path d="{"".join(steps)}" fill="{c["series"]}" fill-opacity="0.22"/>')

    # rule change: a named reference line
    rule_x = x(series.days.index(RULE_CHANGE))
    out.append(f'<path d="M{_n(rule_x)} {_n(y(Y_MAX))}V{_n(y(0))}" stroke="{c["ink2"]}" stroke-width="1.5" '
               f'stroke-dasharray="6 4"/>')
    out.append(f'<text x="{_n(rule_x - 8)}" y="{_n(y(Y_MAX) + 13)}" font-size="12" text-anchor="end" '
               f'fill="{c["ink"]}">{RULE_CHANGE.day} {MONTHS[RULE_CHANGE.month - 1]}: souvenir skins allowed as inputs</text>')

    line = "".join(("M" if i == 0 else "L") + f"{_n(x(i))} {_n(y(v))}" for i, v in enumerate(series.average))
    out.append(f'<path d="{line}" fill="none" stroke="{c["series"]}" stroke-width="2" '
               f'stroke-linejoin="round" stroke-linecap="round"/>')

    # selective direct labels: the peak and the end of the 7-day average
    for index, anchor, dx, dy, text in (
        (peak, "start", 14, -8, f"peak {series.average[peak]:.1f} a day"),
        (n - 1, "start", 10, 4, f"{series.average[-1]:.1f} a day"),
    ):
        px, py = x(index), y(series.average[index])
        out.append(f'<circle cx="{_n(px)}" cy="{_n(py)}" r="4" fill="{c["series"]}" stroke="{c["surface"]}" stroke-width="2"/>')
        out.append(f'<text x="{_n(px + dx)}" y="{_n(py + dy)}" font-size="12" font-weight="600" '
                   f'text-anchor="{anchor}" fill="{c["ink"]}">{text}</text>')

    out.append("</svg>")
    return "\n".join(out) + "\n"


def outputs() -> dict[Path, str]:
    series = load_series()
    return {OUT_DIR / f"opportunities_per_day_{theme}.svg": render(series, theme) for theme in THEMES}


def main() -> None:
    for path, text in outputs().items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
