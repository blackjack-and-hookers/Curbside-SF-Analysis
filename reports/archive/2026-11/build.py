# /// script
# requires-python = ">=3.11"
# dependencies = ["duckdb==1.5.6", "matplotlib==3.11.2"]
# ///
"""Rebuild the San Francisco meter citation figures and aggregate tables."""
import calendar
import csv
from datetime import date, timedelta
from pathlib import Path

import duckdb

OUT = Path(__file__).resolve().parent
import os

DB = Path(os.environ.get("CURBSIDE_DB", "data/parking.duckdb"))
PRIOR, START, END = date(2024, 11, 1), date(2025, 11, 1), date(2026, 11, 1)
TIMESTAMP = """coalesce(
    try_strptime(citation_issued_datetime, ['%Y/%m/%d %I:%M:%S %p', '%m/%d/%Y %I:%M:%S %p']),
    try_cast(citation_issued_datetime AS TIMESTAMP))"""
METER = "regexp_matches(upper(violation_description), 'METER|MTR')"


def extract():
    with duckdb.connect(str(DB), read_only=True) as db:
        db.execute("SET threads=2")
        if db.execute("SELECT partial FROM coverage").fetchone()[0]:
            raise ValueError("The published database still contains a partial citation snapshot.")
        archive = db.execute("""
            SELECT dataset, records, timezone('America/Los_Angeles', to_timestamp(revision))
            FROM sources WHERE name='citations'
        """).fetchone()
        if archive[2].date() < END:
            raise ValueError("This source revision predates the end of the analysis.")
        audit = db.execute(f"""
            SELECT count(*), count(*) FILTER (WHERE t IS NULL),
                   count(*) FILTER (WHERE t > ?), max(t) FILTER (WHERE t <= ?)
            FROM (SELECT {TIMESTAMP} AS t FROM citations)
        """, [archive[2], archive[2]]).fetchone()
        assert audit[0] == archive[1]
        # The only ID used is the citation number, for an aggregate uniqueness check.
        # Every exported row is an aggregate. Temporary tables are connection-local.
        db.execute(f"""
            CREATE TEMP TABLE period AS
            SELECT t, citation_number, violation AS code, violation_description AS description,
                   {METER} AS meter, nullif(trim(analysis_neighborhood), '') AS neighborhood
            FROM (SELECT *, {TIMESTAMP} AS t FROM citations)
            WHERE t >= ? AND t < ?
        """, [PRIOR, END])

        def query(sql, params=()):
            cursor = db.execute(sql, params)
            keys = [col[0] for col in cursor.description]
            return [dict(zip(keys, row)) for row in cursor.fetchall()]

        checks = query("""
            SELECT t >= ? AS recent, count(*) AS all_rows,
                   count(DISTINCT citation_number) AS distinct_numbers,
                   count(*) FILTER (WHERE citation_number IS NULL OR trim(citation_number)='') AS missing_number,
                   count(*) FILTER (WHERE description IS NULL OR trim(description)='') AS missing_description,
                   count(*) FILTER (WHERE meter) AS meter_count,
                   count(DISTINCT t::DATE) AS dates_with_any_record,
                   count(DISTINCT t::DATE) FILTER (WHERE meter) AS dates_with_meter_record,
                   count(*) FILTER (WHERE meter AND neighborhood IS NULL) AS unknown_neighborhood
            FROM period GROUP BY 1 ORDER BY 1
        """, [START])
        months = query("""
            SELECT date_trunc('month', t)::DATE AS month, count(*) AS all_citations,
                   count(*) FILTER (WHERE meter) AS meter_citations,
                   count(DISTINCT t::DATE) AS dates_with_any_citation
            FROM period GROUP BY 1 ORDER BY 1
        """)
        grid = query("""
            SELECT isodow(t) AS weekday, hour(t) AS hour, count(*) AS n
            FROM period WHERE t >= ? AND meter GROUP BY 1,2
        """, [START])
        places = query("""
            SELECT neighborhood, count(*) AS meter_citations
            FROM period WHERE t >= ? AND meter GROUP BY 1 ORDER BY 2 DESC, 1
        """, [START])
        kinds = query("""
            SELECT code, description, count(*) FILTER (WHERE t < ?) AS prior_citations,
                   count(*) FILTER (WHERE t >= ?) AS recent_citations
            FROM period WHERE meter GROUP BY 1,2 ORDER BY 4 DESC,1,2
        """, [START, START])
    return archive, audit, checks, months, grid, places, kinds


def calendar_days():
    dates = [START + timedelta(days=i) for i in range((END - START).days)]
    return [sum(d.weekday() == i for d in dates) for i in range(7)]


def write_table(name, records):
    with (OUT / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def figures(grid, places, months):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle
    from matplotlib.ticker import StrMethodFormatter

    ink, teal, muted, gridline = "#182e39", "#00665f", "#526570", "#dbe3e5"
    fonts = OUT.parents[2] / "assets" / "barlow"
    for font in fonts.glob("*.ttf"):
        font_manager.fontManager.addfont(font)
    plt.rcParams.update({
        "font.family": "Barlow" if (fonts / "400.ttf").exists() else "DejaVu Sans",
        "font.size": 12, "text.color": ink, "axes.labelcolor": muted,
        "xtick.color": muted, "ytick.color": ink, "axes.spines.top": False,
        "axes.spines.right": False, "axes.spines.left": False,
        "axes.spines.bottom": False, "axes.axisbelow": True,
    })

    def sheet(title, subtitle, size):
        fig = plt.figure(figsize=size, facecolor="white")
        fig.text(.045, .95, title, va="top", fontsize=24, weight="bold")
        fig.text(.045, .865, subtitle, va="top", fontsize=14, color=muted)
        return fig

    def finish(fig, name, note):
        fig.text(.045, .04, note, color=muted, fontsize=10)
        fig.savefig(OUT / name, dpi=160)
        plt.close(fig)

    source = "DataSF · Parking Citations (ab4h-6ztd)"
    fig = sheet("Saturday leads, with the most tickets from 11 a.m. to noon",
                "San Francisco meter-related citations by local issue hour, November 2025 – October 2026",
                (13.2, 6.4))
    ax = fig.add_axes([.095, .29, .768, .46])
    counts = [[r["meter_citations"] for r in grid[i:i+24]] for i in range(0, len(grid), 24)]
    colors = LinearSegmentedColormap.from_list("ticket_counts", ["#e2f0e9", "#81c1ac", "#329484", "#005c59", "#073637"])
    colors.set_under("#f1f3f4")
    img = ax.imshow(counts, cmap=colors, aspect="auto", vmin=1,
                    vmax=max(max(row) for row in counts), interpolation="nearest")
    ax.set_yticks(range(7), calendar.day_abbr)
    ax.set_xticks(range(24), [f"{h:02d}" for h in range(24)])
    ax.set_xticks([h-.5 for h in range(25)], minor=True)
    ax.set_yticks([d-.5 for d in range(8)], minor=True)
    ax.grid(which="minor", color="white", linewidth=.9)
    ax.tick_params(which="both", length=0)
    ax.set_xlabel("Local hour beginning (24-hour clock)", labelpad=7)
    ax.text(24, -.7, "Day total", weight="bold", va="bottom")
    for d, row in enumerate(counts):
        ax.text(24, d, f"{sum(row):,}", va="center", weight="bold")
    peak = max(grid, key=lambda r: r["meter_citations"])
    x, y = peak["hour_start"], list(calendar.day_name).index(peak["weekday"])
    ax.add_patch(Rectangle((x-.48, y-.48), .96, .96, lw=1.8, ec="#e4a53c", fill=False))
    ax.text(x, y, f'{peak["meter_citations"]:,}', color="white", weight="bold", fontsize=9,
            ha="center", va="center")
    legend = fig.add_axes([.095, .12, .36, .021])
    bar = fig.colorbar(img, cax=legend, orientation="horizontal", ticks=[1, 2000, 4000, 6000, 8000])
    bar.outline.set_visible(False)
    bar.ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    fig.text(.475, .123, "Tickets per cell over 12 months", fontsize=11)
    fig.text(.715, .123, "Gray = 0 recorded", fontsize=11, color=muted)
    finish(fig, "weekday-hour.png", f"{source}   ·   All 365 calendar dates included")

    total = sum(r["meter_citations"] for r in places)
    ranked = [r for r in places if r["neighborhood"] is not None][:10]
    share = sum(r["meter_citations"] for r in ranked[:5]) / total
    fig = sheet(f"Five neighborhoods account for {share:.1%} of meter tickets",
                "Ten highest counts in San Francisco, November 2025 – October 2026",
                (11.4, 7.1))
    ax = fig.add_axes([.30, .165, .54, .57])
    vals = [r["meter_citations"] for r in ranked]
    bars = ax.barh(range(10), vals, color=[teal]*5 + ["#88aaa8"]*5, height=.65)
    ax.set_yticks(range(10), [r["neighborhood"] for r in ranked])
    ax.set_ylim(9.65, -.65)
    ax.set_xlim(0, max(vals)*1.09)
    ax.set_xticks([0, 5000, 10000, 15000, 20000, 25000])
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.grid(axis="x", color=gridline, linewidth=.7)
    ax.tick_params(length=0, pad=6)
    ax.set_xlabel("Meter-related citations", labelpad=8)
    ax.bar_label(bars, labels=[f"{v:,}" for v in vals], padding=5, fontsize=11)
    ax.text(1.14, 1.025, "City share", transform=ax.transAxes, ha="right", weight="bold")
    for i, v in enumerate(vals):
        ax.text(1.14, i, f"{v / total:.1%}", transform=ax.get_yaxis_transform(), va="center", ha="right")
    finish(fig, "neighborhoods.png", f"{source}   ·   Shares include all {total:,} meter citations, including those without a neighborhood.")

    fig = sheet("Monthly meter tickets fell below the prior year in February",
                "San Francisco meter-related citations, comparing the same month across two years",
                (11.4, 6.4))
    ax = fig.add_axes([.105, .185, .85, .47])
    for records, label, color, style, mark in [
        (months[:12], "Nov 2024 – Oct 2025", muted, "--", "s"),
        (months[12:], "Nov 2025 – Oct 2026", teal, "-", "o"),
    ]:
        ax.plot(range(12), [r["meter_citations"] for r in records], ls=style, marker=mark,
                color=color, lw=2.6, ms=7, label=label)
    ax.set_xticks(range(12), [r["month"].strftime("%b") for r in months[:12]])
    ax.set_xlim(-.25, 11.25)
    ax.set_ylim(0, 24000)
    ax.set_yticks(range(0,24001,4000))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_ylabel("Meter-related citations", labelpad=10)
    ax.grid(axis="y", color=gridline)
    ax.tick_params(length=0, pad=7)
    ax.legend(loc="lower left", bbox_to_anchor=(0,1.04), frameon=False, ncol=2,
              borderaxespad=0)
    finish(fig, "monthly-trend.png", f"{source}   ·   Each point counts citations issued in one full calendar month.")


def main():
    archive, audit, checks, months, sparse_grid, places, kinds = extract()
    prior, recent = checks
    for check in checks:
        assert check["all_rows"] == check["distinct_numbers"] and not check["missing_number"]
        assert check["dates_with_any_record"] == 365
    assert len(months) == 24
    assert all(row["dates_with_any_citation"] == calendar.monthrange(row["month"].year, row["month"].month)[1]
               for row in months)
    for check, window in [(prior, months[:12]), (recent, months[12:])]:
        assert sum(r["meter_citations"] for r in window) == check["meter_count"]
        assert sum(r["all_citations"] for r in window) == check["all_rows"]

    days = calendar_days()
    counts = {(r["weekday"], r["hour"]): r["n"] for r in sparse_grid}
    grid = []
    for day, label in enumerate(calendar.day_name):
        for hour in range(24):
            n = counts.get((day + 1, hour), 0)
            grid.append(dict(weekday=label, hour_start=hour, meter_citations=n,
                             calendar_occurrences=days[day], mean_per_occurrence=round(n / days[day], 4)))
    n = recent["meter_count"]
    assert sum(r["meter_citations"] for r in grid) == sum(r["meter_citations"] for r in places) == n
    assert sum(r["recent_citations"] for r in kinds) == n
    assert sum(r["prior_citations"] for r in kinds) == prior["meter_count"]
    for r in places:
        r["share_all_meter_pct"] = round(100 * r["meter_citations"] / n, 4)
    for r in months:
        r["meter_share_all_pct"] = round(100 * r["meter_citations"] / r["all_citations"], 4)

    write_table("weekday-hour.csv", grid)
    write_table("neighborhoods.csv", places)
    write_table("monthly-trend.csv", months)
    figures(grid, places, months)
    print("Source and timestamp coverage:", archive, audit)
    for row in checks:
        print(row)


if __name__ == "__main__":
    main()
