# Curbside SF Analysis

What time of day are San Francisco meter tickets written? Which neighborhoods account for the most citations, and how has that changed over the past year? This repository publishes a daily report using the San Francisco Municipal Transportation Agency's parking citation dataset. Open the latest report for exact counts, the data revision, and downloadable CSVs. [Read the latest report](reports/latest/README.md) · [Explore the parking application](https://github.com/blackjack-and-hookers/Curbside-SF)

![Heatmap of meter-related tickets for the latest reporting year](reports/latest/weekday-hour.png)

| View | What you can compare | Download |
| --- | --- | --- |
| [Weekday and hour](reports/latest/weekday-hour.png) | All 168 local weekday-hour combinations and the mean per occurrence | [CSV](reports/latest/weekday-hour.csv) |
| [Neighborhoods](reports/latest/neighborhoods.png) | Ten leading named neighborhoods in the figure, all recorded groups in the table | [CSV](reports/latest/neighborhoods.csv) |
| [Monthly change](reports/latest/monthly-trend.png) | The latest 12 complete months and the preceding 12, with all tickets as a denominator | [CSV](reports/latest/monthly-trend.csv) |
| [Violation descriptions](reports/latest/violations.png) | How much each recorded violation description contributes to meter tickets | [CSV](reports/latest/violations.csv) |

## Daily publication

GitHub Actions requests the public DataSF API at **15:27 UTC daily** (7:27 a.m. Pacific standard time or 8:27 a.m. daylight time). GitHub may start scheduled jobs later. The workflow also supports manual runs and refreshes after source-code changes on main. Pull requests run the tests. The refresh job downloads aggregated records, rebuilds the figures and report, and commits changes in `reports/latest/` with the repository's built-in Actions token. No personal access token or LFS download is required. Past publications remain available in Git history. [Workflow runs](https://github.com/blackjack-and-hookers/Curbside-SF-Analysis/actions/workflows/daily.yml)

## Source and method

- **Reporting period.** The script reads the dataset revision and the latest local issue timestamp on or before that revision. It excludes the month containing that timestamp and compares the preceding 12 calendar months with the 12 before them. This conservative cutoff avoids treating a partial month as complete. Recent tickets and later corrections appear on the city's publication schedule. The report records both source freshness and its period. [Source metadata](reports/latest/source.json)
- **Meter definition.** A citation qualifies when its violation description contains `METER` or `MTR`, ignoring case. All matching rows count, including those without coordinates. Other violations issued at a metered space can fall outside this definition. Counts measure issued tickets. The dataset supplies no denominator for parking occupancy or individual ticket probability. [DataSF Parking Citations](https://data.sf.gov/d/ab4h-6ztd)
- **API downloads.** The report requests daily counts for all citations and for meter citations, then the recent year's breakdowns by weekday/hour, neighborhood and violation description. The code maps Socrata's Sunday-first weekday numbers to a Monday-first display. Blank neighborhoods are preserved. Only aggregate counts are downloaded by the daily workflow. [Queries](source.py)
- **Validation.** Every day in the comparison must have a citywide record. The daily meter count must fit within that day's total. Recent weekday/hour, neighborhood and violation counts must each sum to the same annual meter total. The script checks the source revision again after download. A failed check leaves the previous committed publication available.
- **Baseline.** The November 2026 archive contains the original analysis and figures derived independently from the full DuckDB snapshot. Its per-ticket audit and year-over-year comparisons provide a reference for the rolling API report. [Original analysis](reports/archive/2026-11/README.md)

## Reproduce locally

Install uv and Git. From this repository, run:

```sh
uv sync --locked --python 3.13
uv run --locked python -m unittest -v
uv run --locked python build.py
```

Open `reports/latest/README.md`. Each chart has a same-named CSV. The source timestamp and reporting bounds are recorded in `source.json`. Running the script locally writes outputs to disk. The daily workflow handles commits on GitHub.
