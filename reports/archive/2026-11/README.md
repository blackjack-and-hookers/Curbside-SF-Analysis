# San Francisco parking meter citations

San Francisco recorded **203,553 meter-related citations** from November 1, 2025 through October 31, 2026, down **6,072 (2.9%)** from the preceding 12 months. Saturday had the most tickets. Financial District/South Beach accounted for 13.0% of the citywide total, more than any other neighborhood.

## Weekday and hour

Across 53 Saturdays, the city recorded **38,116** meter tickets, an average of **719 per Saturday**. Tuesday ranked second with **34,812** across 52 Tuesdays, or **669 per Tuesday**. Sunday had **4,552** across 52 Sundays, or **88 per Sunday**.

Saturday from **11 a.m. to noon** was the largest weekday-hour group, with **8,533 tickets**, or **161 per Saturday**. Pooling all seven days moves the peak one hour later. Noon to 1 p.m. accounted for **34,469 tickets (16.9%)**. Across the year, **192,613 (94.6%)** were issued between 9 a.m. inclusive and 6 p.m. exclusive.

![Heatmap of meter tickets by local weekday and hour. Saturday at 11 a.m. is the darkest cell. The right column lists totals for each weekday.](weekday-hour.png)

The heatmap counts tickets over the entire year. For a typical occurrence, the CSV also divides each cell by the number of calendar dates with that weekday, including dates with zero recorded meter tickets. All times use San Francisco local wall time. [Exact counts and averages for all 168 cells](weekday-hour.csv)

## Neighborhood concentration

**Financial District/South Beach** recorded **26,501** meter tickets, followed by **Mission (17,490)** and **South of Market (16,242)**. Together with Marina and Mission Bay, the five highest-count neighborhoods accounted for **87,794 tickets (43.1%)**. The remaining **115,759** include **768** with no assigned neighborhood.

![Horizontal bar chart showing meter citations in the ten highest-count neighborhoods. Financial District/South Beach leads at 26,501, followed by Mission at 17,490.](neighborhoods.png)

Shares use all **203,553** meter tickets as the denominator. The CSV lists every neighborhood with a recorded meter ticket and retains the unassigned group as a blank neighborhood. [Neighborhood counts and citywide shares](neighborhoods.csv)

## Change over time

Meter tickets were above the prior year's count in November, December and January. December had the largest increase, from **12,703 to 17,249**. Each of the next nine months, February through October 2026, fell below its year-earlier count. July had the largest decrease, from **21,244 to 18,424**.

![Two lines compare monthly citation counts from November through October. The recent year starts above the prior year and remains below it from February onward.](monthly-trend.png)

| Citywide measure | Nov 2024 – Oct 2025 | Nov 2025 – Oct 2026 | Change |
|---|---:|---:|---:|
| Meter-related citations | 209,625 | 203,553 | −6,072 (−2.9%) |
| All citations | 1,347,488 | 1,284,698 | −62,790 (−4.7%) |
| Meter share of all citations | 15.56% | 15.84% | +0.29 percentage points |

All citations declined faster than meter citations, so meters made up a slightly larger share of the total. The percentage-point change uses unrounded shares. [Monthly counts, denominator and date coverage](monthly-trend.csv)

## Source, definitions and gaps

- **Archive and period.** The local read-only snapshot of DataSF Parking Citations contains 24,223,264 rows. Its citation revision is November 27, 2026 at 12:06 a.m. Pacific, and DuckDB reports `coverage.partial = false`. The latest issue time on or before the revision was November 22, 2026 at 7:57 p.m. October was the latest completed issue month. Comparing two November–October periods gives each month a seasonal match and both years 365 calendar dates. [DataSF Parking Citations](https://data.sf.gov/d/ab4h-6ztd)
- **Ticket count.** Each row in either window has a nonblank citation number that is unique within that window. Counts use the raw `citations` table so tickets without coordinates remain eligible. Output tables contain aggregates only.
- **Meter definition.** Following the workspace's meter filter, a ticket qualifies when its violation description contains `METER` or `MTR`, ignoring case. The recent counts comprise 156,505 marked `MTR OUT DT`, 46,882 marked `METER DTN`, 163 marked `OT MTR PK`, and 3 with other matching descriptions. A citation issued at a metered space can carry another violation description. Blank descriptions (2,315 recent, 16 prior) remain in the all-citation denominator and cannot enter the meter count.
- **Date coverage.** The archive has 210 missing or unparseable issue times and 18 times later than its source revision. Neither group enters the analysis. Every date in both windows has at least one citation of some kind. Three dates in each year have zero recorded meter tickets. The recent dates were November 27 and December 25, 2025, and January 1, 2026. Date presence alone cannot establish that every issued ticket reached the archive. Later releases may revise counts.
- **Geography and exposure.** The source's `analysis_neighborhood` field is missing for 768 recent meter tickets (0.38%). These records remain in every citywide total and share denominator. The archive counts issued citations. It supplies no count of parked vehicles, parking sessions, occupied meter-hours or enforcement hours for these comparisons, so the figures cannot estimate the chance of receiving a ticket.

## Reproduce the figures

From the analysis repository root, set `CURBSIDE_DB` to the expanded application snapshot and run `uv run --no-project reports/archive/2026-11/build.py`. The script opens `data/parking.duckdb` read-only, checks source coverage and reconciles all three breakdowns before writing the PNGs and CSVs in this directory. The findings above describe the November 27 archive revision. [Calculation and plotting script](build.py)
