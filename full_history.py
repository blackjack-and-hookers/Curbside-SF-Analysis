"""Create privacy-preserving, full-archive charts and reported leaderboards."""

import argparse
import gzip
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import requests

ROOT = Path(__file__).resolve().parent
SF = ZoneInfo("America/Los_Angeles")
DATASET = "ab4h-6ztd"
META = f"https://data.sf.gov/api/views/{DATASET}"
EXPORT = f"https://data.sf.gov/api/v3/views/{DATASET}/export.csv"
PARSE_TIME = """coalesce(try_cast(citation_issued_datetime AS TIMESTAMP),
    try_strptime(citation_issued_datetime, ['%Y/%m/%d %I:%M:%S %p','%m/%d/%Y %I:%M:%S %p']))"""
GRAINS = {
    "all": "'all'",
    "weekday": "((isodow(issue)-1)::INTEGER)::VARCHAR",
    "hour": "local_hour::VARCHAR",
    "year": "year(issue)::VARCHAR",
    "month": "strftime(issue,'%Y-%m')",
    "date": "issue::VARCHAR",
}


def write_json(path, value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    if path.suffix == ".gz":
        data = gzip.compress(data, compresslevel=5, mtime=0)
    path.write_bytes(data)


def revision():
    response = requests.get(META, timeout=30)
    response.raise_for_status()
    return int(response.json()["rowsUpdatedAt"])


def download(path, stamp):
    print(f"Downloading the full DataSF export at revision {stamp}", flush=True)
    with requests.get(
        EXPORT, params={"accessType": "DOWNLOAD"}, timeout=(30, 240), stream=True
    ) as response:
        response.raise_for_status()
        with gzip.open(path, "wb", compresslevel=1) as target:
            for chunk in response.iter_content(1024 * 1024):
                target.write(chunk)
    if revision() != stamp:
        raise RuntimeError(
            "DataSF changed during download. Re-run for a single revision."
        )


def ingest(db, source, stamp, is_database):
    if is_database:
        escaped = str(source.resolve()).replace("'", "''")
        db.execute(f"ATTACH '{escaped}' AS imported (READ_ONLY)")
        if db.sql("SELECT partial FROM imported.coverage").fetchone()[0]:
            raise ValueError("The explorer requires a full citation archive")
        db.sql("CREATE TEMP VIEW raw AS SELECT * FROM imported.citations")
    else:
        # DuckDB projects only the public analysis fields from the CSV.
        db.read_csv(
            str(source),
            header=True,
            all_varchar=True,
            normalize_names=True,
            parallel=False,
            sample_size=2048,
        ).create_view("raw")
    desc = "violation_description"
    stamp_local = datetime.fromtimestamp(stamp, SF).replace(tzinfo=None)
    # A normalized exact address and 100-number block come from reported text.
    # Intersections, standalone street names and transit landmarks are retained
    # in all-volume charts and omitted from the address/block rankings.
    db.execute(
        f"""CREATE TABLE facts AS WITH clean AS (
        SELECT {PARSE_TIME} t,
            coalesce(nullif(trim(violation),''),'') code,
            nullif(trim({desc}),'') description,
            nullif(regexp_replace(upper(trim(citation_location)), '\\s+', ' ', 'g'),'') AS reported
        FROM raw
    ), street AS (
        SELECT *,
            CASE WHEN regexp_matches(reported, '^[0-9]{{1,6}}[A-Z]? +[A-Z0-9]')
              AND NOT regexp_matches(reported, ' (AND|AT|&|@|/) ')
              AND NOT regexp_matches(reported, '^[0-9]+ (BLK|BLOCK) ')
              THEN trim(trailing '.' FROM reported) END address,
            try_cast(regexp_extract(reported, '^([0-9]{{1,6}})[A-Z]? +',1) AS INTEGER) number,
            regexp_replace(regexp_replace(reported, '^[0-9]+[A-Z]? +', ''),
                           '^(BLK|BLOCK) (OF )?', '') street_name
        FROM clean
    )
    SELECT CASE WHEN t <= ? THEN t::DATE END issue,
           CASE WHEN t <= ? THEN hour(t)::UTINYINT END AS local_hour,
           code, description, address,
           CASE WHEN (address IS NOT NULL OR regexp_matches(reported, '^[0-9]+ (BLK|BLOCK) '))
             AND number IS NOT NULL AND length(street_name)>1
             THEN cast((number // 100) * 100 AS VARCHAR) || ' block ' || trim(trailing '.' FROM street_name) END block
    FROM street""",
        [stamp_local, stamp_local],
    )
    count, dated, first, latest, addressed, blocked = (
        db.sql("""SELECT count(*), count(issue), min(issue), max(issue),
        count(address), count(block) FROM facts""").fetchone()
    )
    if count < 1_000_000:
        raise ValueError("Export appears incomplete")
    if is_database:
        expected = db.sql(
            "SELECT records FROM imported.sources WHERE name='citations'"
        ).fetchone()[0]
        if count != expected:
            raise ValueError(
                "Citation archive count disagrees with its import metadata"
            )
    codes = db.sql("""SELECT code, first(description ORDER BY n DESC, description), sum(n)
        FROM (SELECT code,description,count(*) n FROM facts GROUP BY ALL)
        GROUP BY code ORDER BY sum(n) DESC, code""").fetchall()
    db.execute("CREATE TABLE code_ids(code VARCHAR, id USMALLINT)")
    db.executemany(
        "INSERT INTO code_ids VALUES (?,?)",
        [(row[0], i) for i, row in enumerate(codes)],
    )
    db.execute("""CREATE TABLE records AS SELECT issue, local_hour, id, address, block
        FROM facts JOIN code_ids USING (code) ORDER BY issue""")
    db.execute("DROP TABLE facts")
    return {
        "revision": stamp,
        "revisionDate": stamp_local.isoformat(),
        "dataset": DATASET,
        "records": count,
        "dated": dated,
        "first": str(first),
        "latest": str(latest),
        "addressed": addressed,
        "blocked": blocked,
        "types": codes,
    }


def rank(db, output, grain, group=None):
    period = GRAINS[grain]
    where = "true" if grain == "all" else "issue IS NOT NULL"
    if group:
        where += (
            f" AND issue >= DATE '{group}-01-01' AND issue < DATE '{group + 1}-01-01'"
        )
    for field in ("address", "block"):
        rows = db.sql(f"""WITH projected AS (
            SELECT {period} period, id, {field} place
            FROM records WHERE {where} AND {field} IS NOT NULL
        ), counts AS (
            SELECT period, CASE WHEN grouping(id)=1 THEN -1 ELSE id::INTEGER END AS type, place, count(*) n
            FROM projected GROUP BY GROUPING SETS ((period,place), (period,id,place))
        )
        SELECT period,type,place,n FROM counts
        QUALIFY row_number() OVER (PARTITION BY period,type ORDER BY n DESC,place) <= 20
        ORDER BY period,type,n DESC,place""").fetchall()
        name = f"top-{field}-{grain}" + (f"-{group}" if group else "")
        write_json(output / (name + ".json.gz"), rows)


def series(db, output, meta):
    month = "strftime(issue,'%Y-%m')"
    rows = db.sql(f"""SELECT id, {month} AS month, isodow(issue)-1 weekday, local_hour, count(*) n
        FROM records WHERE issue IS NOT NULL GROUP BY ALL
        ORDER BY id, month, weekday, local_hour""").fetchall()
    all_counts = {}
    groups = {}
    for code, period, day, hour, n in rows:
        key = (period, day, hour)
        all_counts[key] = all_counts.get(key, 0) + n
        groups.setdefault(code, []).append([*key, n])
    if sum(all_counts.values()) != meta["dated"]:
        raise ValueError("Time heatmaps do not reconcile with the dated archive")
    write_json(
        output / "time-all.json.gz",
        [[*key, n] for key, n in sorted(all_counts.items())],
    )
    for code, items in groups.items():
        write_json(output / f"time-{code}.json.gz", items)
    years = db.sql("""SELECT DISTINCT year(issue)::INTEGER FROM records
        WHERE issue IS NOT NULL ORDER BY 1""").fetchnumpy()
    meta["years"] = years[next(iter(years))].tolist()
    meta["datedTypes"] = sorted(groups)
    meta["months"] = sorted({key[0] for key in all_counts})
    for year in meta["years"]:
        daily = db.execute(
            """SELECT issue::VARCHAR, local_hour, id, count(*) n FROM records
            WHERE issue>=? AND issue<? GROUP BY ALL ORDER BY 1,2,3""",
            [f"{year}-01-01", f"{year + 1}-01-01"],
        ).fetchall()
        write_json(output / f"daily-{year}.json.gz", daily)
    # Stable all-archive figures are also downloadable outside the explorer.
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    annual = db.sql("""SELECT year(issue),count(*) FROM records WHERE issue IS NOT NULL
        GROUP BY 1 ORDER BY 1""").fetchall()
    annual_x, annual_y = zip(*annual)
    fig, ax = plt.subplots(figsize=(11, 4))
    ax.plot(annual_x, annual_y, color="#006b65", linewidth=2.3)
    ax.set(title="All SFMTA citations by issue year", xlabel="Year", ylabel="Citations")
    ax.grid(axis="y", alpha=0.2)
    ax.text(
        0.99,
        0.95,
        "Early years are sparse · latest year is partial",
        transform=ax.transAxes,
        ha="right",
        va="top",
    )
    fig.tight_layout()
    fig.savefig(output / "annual.png", dpi=140)
    plt.close(fig)
    heat = [[0] * 24 for _ in range(7)]
    for (_, day, hour), n in all_counts.items():
        heat[day][hour] += n
    fig, ax = plt.subplots(figsize=(11, 4))
    im = ax.imshow(heat, aspect="auto", cmap="YlOrRd")
    ax.set(
        title="All SFMTA citations by weekday and hour",
        xlabel="Pacific local hour",
        yticks=range(7),
        yticklabels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        xticks=range(24),
    )
    fig.colorbar(im, ax=ax, label="Citations")
    fig.tight_layout()
    fig.savefig(output / "weekday-hour.png", dpi=140)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database", type=Path, help="Use a full Curbside SF DuckDB import"
    )
    parser.add_argument("--output", default=ROOT / "dist", type=Path)
    parser.add_argument("--force", action="store_true")
    opts = parser.parse_args()
    if opts.database:
        with duckdb.connect(str(opts.database), read_only=True) as db:
            stamp = db.sql(
                "SELECT revision FROM sources WHERE name='citations'"
            ).fetchone()[0]
    else:
        stamp = revision()
    # Skipping is opt-in for automation with an already deployed revision.
    prior = ROOT / "reports/latest/full-source.json"
    if (
        os.getenv("CI")
        and not opts.force
        and prior.exists()
        and json.loads(prior.read_text())["revision"] == stamp
    ):
        print("This DataSF revision is already published.", flush=True)
        return
    opts.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".curbside-analysis-", dir=opts.output.parent
    ) as temp:
        work = Path(temp)
        source = opts.database or work / "citations.csv.gz"
        if not opts.database:
            download(source, stamp)
        site = work / "site"
        shutil.copytree(ROOT / "explorer", site)
        assets = site / "data"
        assets.mkdir()
        with duckdb.connect(str(work / "analysis.duckdb")) as db:
            db.execute("SET threads=3")
            db.execute("SET memory_limit='2GB'")
            db.execute("SET preserve_insertion_order=false")
            meta = ingest(db, source, stamp, bool(opts.database))
            print(
                f"Analyzing {meta['records']:,} citations across {meta['first']} to {meta['latest']}",
                flush=True,
            )
            series(db, assets, meta)
            for grain in ("all", "hour", "weekday", "year"):
                rank(db, assets, grain)
                print(f"Rankings ready: {grain}", flush=True)
            for year in meta["years"]:
                for grain in ("month", "date"):
                    rank(db, assets, grain, year)
                print(f"Month and date rankings ready: {year}", flush=True)
        write_json(assets / "source.json", meta)
        if opts.output.exists():
            shutil.rmtree(opts.output)
        os.replace(site, opts.output)


if __name__ == "__main__":
    main()
