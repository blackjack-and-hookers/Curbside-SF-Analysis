# Curbside SF Analysis

Explore the full SFMTA citation archive, including street cleaning, residential permits, loading zones, meters, and every other published violation code. The dashboard includes a weekday-by-hour heatmap, time-series charts, and top-20 address and block rankings with CSV downloads. Select a specific date, weekday, hour, month, year, or the entire archive. [Open the archive explorer](https://blackjack-and-hookers.github.io/Curbside-SF-Analysis/) · [Open the parking guide and geographic heatmap](https://blackjack-and-hookers.github.io/Curbside-SF/)

## Publication

GitHub Actions checks DataSF four times a day. When the source revision changes, it downloads the complete citation export, recomputes the analysis and deploys the explorer, charts, and data to GitHub Pages. The repository records the source revision after deployment. A manual run regenerates the explorer on demand. [Workflow runs](https://github.com/blackjack-and-hookers/Curbside-SF-Analysis/actions/workflows/daily.yml)

## Counting and coverage

- Every downloaded row contributes to all-time totals and to its published violation-code total. Date and time graphs require a parseable issue timestamp on or before the publication revision. The explorer displays the number of rows with unusable issue times.
- Address rankings normalize case, whitespace, and trailing periods in numbered location text. Block rankings group house numbers by hundreds on the recorded street name and accept explicit block notation. Street-name variants and distinct source spellings can appear separately. Intersections and landmarks contribute to citation totals.
- Dates and hours use San Francisco local time. Early years are sparse, and the latest year, month, or day may be incomplete. Citation counts do not measure parked-vehicle exposure.
- Explorer files contain counts and normalized address or block text. The build uses the official DataSF public export as input. [DataSF Parking Citations & Fines](https://data.sf.gov/d/ab4h-6ztd)

## Reproduce the build

Use Python 3.11 or later and uv.

```sh
uv sync --locked
uv run --locked python full_history.py
uv run --locked python -m http.server 8080 --directory dist
```

To reproduce from an existing full Curbside SF import, pass `--database /path/to/parking.duckdb`. Tests run with `uv run --locked python -m unittest -v`. The earlier meter-only analysis remains available in the archive. [Archived meter analysis](reports/archive/2026-11/README.md)
