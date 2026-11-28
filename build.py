"""Refresh the rolling report and publish only reconciled aggregate results."""

import calendar
import csv
import json
import os
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker

from source import DATASET, download

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "reports/latest"
TEAL = "#00675e"


def reconcile(prior, start, end, rows):
    days = [prior + timedelta(days=i) for i in range((end - prior).days)]
    def daily(key):
        return {date.fromisoformat(r["day"][:10]): r["n"] for r in rows[key]}
    all_days, meter = daily("all_days"), daily("meter_days")
    if set(all_days) != set(days):
        raise ValueError("Missing citywide issue dates. Keeping the previous report.")
    if any(v > all_days.get(d, 0) or v < 0 for d, v in meter.items()):
        raise ValueError("Invalid daily meter count")
    months = {}
    for d in days:
        key = d.strftime("%Y-%m")
        month = months.setdefault(key, {"month": key, "all_citations": 0, "meter_citations": 0})
        month["all_citations"] += all_days[d]
        month["meter_citations"] += meter.get(d, 0)
    calendar_days = Counter(d.weekday() for d in days if d >= start)
    hours = {((int(r["dow"]) + 6) % 7, int(r["hour"])): r["n"] for r in rows["hours"]}
    grid = []
    for day, name in enumerate(calendar.day_name):
        for hour in range(24):
            n = hours.get((day, hour), 0)
            grid.append({"weekday": name, "hour_start": hour, "meter_citations": n,
                         "calendar_occurrences": calendar_days[day],
                         "mean_per_occurrence": round(n / calendar_days[day], 4)})
    def rank(key, label):
        counts = Counter()
        for row in rows[key]:
            counts[(row.get(label) or "").strip()] += row["n"]
        return [{label: name, "meter_citations": n} for name, n in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))]
    areas, types = rank("places", "area"), rank("types", "description")
    total = sum(v for d, v in meter.items() if d >= start)
    for table in (grid, areas, types):
        if not total or sum(r["meter_citations"] for r in table) != total:
            raise ValueError("Meter breakdowns disagree with the daily count")
    return list(months.values()), grid, areas, types


def plot(folder, period, months, grid, areas, types):
    for font in (ROOT / "assets/barlow").glob("*.ttf"):
        font_manager.fontManager.addfont(font)
    plt.rcParams.update({"font.family": "Barlow", "font.size": 12, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False, "axes.spines.bottom": False,
                         "text.color": "#18343b", "axes.labelcolor": "#18343b"})
    def finish(fig, name):
        fig.text(.01, .015, "SFMTA · DataSF Parking Citations (ab4h-6ztd)", fontsize=10, color="#536568")
        fig.tight_layout(rect=(0, .055, 1, .99))
        fig.savefig(folder / f"{name}.png", dpi=144)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 4.7))
    cells = [[r["meter_citations"] for r in grid[i:i+24]] for i in range(0, 168, 24)]
    im = ax.imshow(cells, cmap="BuGn", aspect="auto", vmin=0)
    ax.set_yticks(range(7), calendar.day_abbr)
    ax.set_xticks(range(24))
    ax.set_xlabel("Hour beginning · San Francisco time")
    ax.set_title(f"Meter tickets by weekday and hour\n{period}", loc="left", fontweight="bold")
    fig.colorbar(im, ax=ax, label="Tickets", shrink=.8)
    finish(fig, "weekday-hour")

    for name, data, key, title in [
        ("neighborhoods", [r for r in areas if r["area"]][:10], "area", "Ten neighborhoods with the most meter tickets"),
        ("violations", types[:10], "description", "Meter tickets by recorded violation description"),
    ]:
        fig, ax = plt.subplots(figsize=(10.3, 5.2))
        data = data[::-1]
        bars = ax.barh([r[key] for r in data], [r["meter_citations"] for r in data], color=TEAL)
        ax.bar_label(bars, labels=[f"{v.get_width():,.0f}" for v in bars], padding=4)
        ax.margins(x=.14)
        ax.xaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
        ax.set_xlabel("Tickets")
        ax.set_title(f"{title}\n{period}", loc="left", fontweight="bold")
        finish(fig, name)

    fig, ax = plt.subplots(figsize=(10.3, 4.6))
    for group, color, style in [(months[:12], "#657883", "--"), (months[12:], TEAL, "-")]:
        ax.plot(range(12), [r["meter_citations"] for r in group], color=color, ls=style, marker="o",
                label=f"{group[0]['month']} through {group[-1]['month']}")
    ax.set_xticks(range(12), [calendar.month_abbr[int(r["month"][5:])] for r in months[:12]])
    ax.set_ylim(bottom=0)
    ax.yaxis.set_major_formatter(ticker.StrMethodFormatter("{x:,.0f}"))
    ax.set_ylabel("Tickets")
    ax.set_title("Monthly meter citations compared with one year earlier", loc="left", fontweight="bold")
    ax.legend(frameon=False, ncol=2)
    finish(fig, "monthly-trend")


def write_report(folder, result):
    stamp, latest, prior, start, end, rows = result
    months, grid, areas, types = reconcile(prior, start, end, rows)
    label = f"{start:%b %Y} – {end - timedelta(days=1):%b %Y}"
    current = sum(r["meter_citations"] for r in months[12:])
    previous = sum(r["meter_citations"] for r in months[:12])
    peaks = [r for r in grid if r["meter_citations"] == max(v["meter_citations"] for v in grid)]
    peak_text = ", ".join(f"{r['weekday']} {r['hour_start']:02d}:00" for r in peaks)
    counts = {"monthly-trend": months, "weekday-hour": grid, "neighborhoods": areas, "violations": types}
    for name, table in counts.items():
        with (folder / f"{name}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, table[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
    plot(folder, label, months, grid, areas, types)
    described = next((r for r in areas if r["area"]), None)
    location = (f"{described['area']} accounted for {described['meter_citations']:,} tickets "
                f"({described['meter_citations']/current:.1%} of the citywide total)." if described else "All neighborhoods were unassigned.")
    unknown = sum(r["meter_citations"] for r in areas if not r["area"])
    report = f"""# San Francisco meter citations · {label}

SFMTA recorded **{current:,} meter-related tickets** over the latest 12 complete calendar months in this report. The preceding 12 months had **{previous:,}**, a change of **{current-previous:+,}**. The source revision was published on **{stamp:%Y-%m-%d}** Pacific. Its latest eligible issue date was **{latest[:10]}**.

## When tickets were issued

The highest weekday-hour count was **{peaks[0]['meter_citations']:,}** for **{peak_text}** local time. Each cell counts all matching dates. The CSV also divides the count by the number of occurrences of that weekday. [Weekday-hour counts and averages](weekday-hour.csv)

![Citywide meter citation counts by weekday and local issue hour](weekday-hour.png)

## Where tickets were issued

{location} The city assigned no neighborhood to **{unknown:,}** meter tickets. The chart shows up to ten named neighborhoods. The CSV includes the unassigned group. [Neighborhood counts](neighborhoods.csv)

![Ranked bar chart of neighborhoods by meter citation count](neighborhoods.png)

## Change over time

Each month is paired with the same calendar month one year earlier. The CSV includes all cited violations as a denominator. [Monthly meter and all-citation counts](monthly-trend.csv)

![Monthly meter citations compared with the preceding year](monthly-trend.png)

## What the tickets were for

The most frequent recorded description was **{types[0]['description']}**, with **{types[0]['meter_citations']:,}** tickets. Descriptions are reproduced as published. [Violation counts](violations.csv)

![Counts by recorded meter violation description](violations.png)

The source measures issued tickets. Estimating a driver's chance of receiving one would require parked-vehicle or occupied-meter hours. [Source and refresh metadata](source.json)
"""
    (folder / "README.md").write_text(report)
    meta = {"dataset": DATASET, "publisher": "SFMTA via DataSF", "revision": stamp.isoformat(),
            "latest_eligible_issue_time": latest, "prior_start": str(prior), "start": str(start),
            "end_exclusive": str(end), "timezone": "America/Los_Angeles",
            "meter_citations": current, "preceding_meter_citations": previous}
    (folder / "source.json").write_text(json.dumps(meta, indent=2) + "\n")


def main():
    result = download()
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT.parent) as temp:
        stage = Path(temp)
        write_report(stage, result)
        OUT.mkdir(exist_ok=True)
        for path in stage.iterdir():
            os.replace(path, OUT / path.name)


if __name__ == "__main__":
    main()
