"""The numbers quoted in the README must follow from the shipped result files.

These tests recompute each headline figure from ``results/`` and check both the
summary files and the README text against it, and they regenerate the README
figure and compare it with the committed SVG files.
"""
import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from pycson_scan import figures

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
BACKTEST = RESULTS / "backtest_351_days"
README = (ROOT / "README.md").read_text(encoding="utf-8")


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))[1:]


def test_backtest_summary_follows_from_the_daily_file():
    summary = json.loads((BACKTEST / "summary.json").read_text(encoding="utf-8"))["scenarios"]
    daily = rows(BACKTEST / "by_day.csv")
    assert set(summary) == {r[0] for r in daily}
    for scenario, stated in summary.items():
        counts = [int(r[2]) for r in daily if r[0] == scenario]
        with_family = sum(c > 0 for c in counts)
        assert len(counts) == stated["days_computed"] == 351
        assert with_family == stated["days_with_a_qualifying_family"]
        assert round(with_family / len(counts), 3) == stated["share_of_days"]
        assert sum(counts) == stated["family_days_total"]


def test_family_and_month_tables_add_up_to_the_same_totals():
    summary = json.loads((BACKTEST / "summary.json").read_text(encoding="utf-8"))["scenarios"]
    families = rows(BACKTEST / "families.csv")
    months = rows(BACKTEST / "by_month.csv")
    for scenario, stated in summary.items():
        mine = [r for r in families if r[0] == scenario]
        assert len(mine) == stated["distinct_families"]
        assert sum(int(r[4]) for r in mine) == stated["family_days_total"]
        assert sum(int(r[3]) for r in months if r[0] == scenario) == stated["family_days_total"]


def test_readme_backtest_share_matches_the_data():
    summary = json.loads((BACKTEST / "summary.json").read_text(encoding="utf-8"))["scenarios"]
    low, high = sorted(round(s["share_of_days"] * 100) for s in summary.values())
    assert f"on {low}–{high}% of 351 backtested days" in README


def test_live_check_ratios_are_ask_over_break_even():
    table = rows(RESULTS / "live_market_check_2026-11-29" / "summary.csv")
    assert len(table) == 4
    ratios = []
    for row in table:
        ask, break_even, stated = float(row[4]), float(row[5]), float(row[6])
        assert round(ask / break_even, 2) == stated
        assert float(row[3]) < break_even < ask  # floor < model value < cheapest qualifying ask
        ratios.append(stated)
    typical = sorted(r for r in ratios if r < 1.5)
    assert len(typical) == 3
    assert f"{typical[0]:.2f}–{typical[-1]:.2f}× the model's break-even value in 3 of 4 items" in README


def test_benchmark_speed_ups_are_before_over_after():
    table = rows(RESULTS / "benchmarks.csv")
    checked = 0
    for row in table:
        if row[2] and row[4]:
            ratio = float(row[2]) / float(row[3])
            assert abs(float(row[4].rstrip("x")) - ratio) / ratio < 0.02
            checked += 1
    assert checked == 3
    first = table[0]
    assert f"{first[2]} s → {first[3]} s on one core ({first[1].split(' offers')[0]} offers)" in README


def test_snapshot_summary_matches_its_contract_file():
    summary = json.loads((RESULTS / "snapshot_2026-11-27" / "run_summary.json").read_text(encoding="utf-8"))
    with open(RESULTS / "snapshot_2026-11-27" / "contracts.csv", encoding="utf-8-sig", newline="") as handle:
        table = list(csv.DictReader(handle))
    profits = [float(r["期望利润"]) for r in table]
    assert len(table) == summary["contracts"] == 71
    assert sum(p >= 20 for p in profits) == summary["profit_ge_20"] == 0
    assert all(p > 0 for p in profits)
    assert "61–71 positive contracts each and none above ¥20" in README


def test_ledger_report_is_internally_consistent():
    report = json.loads((RESULTS / "ledger_report_2026-11-29.json").read_text(encoding="utf-8"))["all"]
    assert round(report["held_mean"] / report["predicted_mean"], 2) == report["kept_share_of_prediction"]
    assert (f"{report['signals']} recorded signals re-valued 1–2 days later: predicted mean "
            f"¥{report['predicted_mean']}, later value ¥{report['held_mean']}") in README


def test_figure_files_are_regenerated_exactly_from_the_data():
    produced = figures.outputs()
    assert len(produced) == 2
    for path, text in produced.items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale: run python3 -m pycson_scan.figures"
        root = ET.fromstring(text)
        assert root.tag.endswith("svg")
        assert root.find("{http://www.w3.org/2000/svg}title").text
        assert root.find("{http://www.w3.org/2000/svg}desc").text


def test_figure_series_is_the_conservative_scenario_of_the_daily_file():
    series = figures.load_series()
    daily = [int(r[2]) for r in rows(BACKTEST / "by_day.csv") if r[0] == figures.SCENARIO]
    assert list(series.counts) == daily
    assert len(series.days) == 351
    assert series.average[6] == sum(daily[:7]) / 7
    assert series.average[-1] == sum(daily[-7:]) / 7
    peak = series.peak_index
    assert series.average[peak] == max(series.average)
    assert figures.RULE_CHANGE < series.days[peak]
    text = figures.render(series, "light")
    assert f"peak {series.average[peak]:.1f} a day" in text
    assert f"{series.average[-1]:.1f} a day" in text


def test_light_and_dark_figures_differ_only_in_colour():
    series = figures.load_series()
    light, dark = figures.render(series, "light"), figures.render(series, "dark")
    for name, value in figures.THEMES["light"].items():
        light = light.replace(value, "{" + name + "}")
    for name, value in figures.THEMES["dark"].items():
        dark = dark.replace(value, "{" + name + "}")
    assert light == dark
