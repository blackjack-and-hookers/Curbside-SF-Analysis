"""Download aggregate records from the public SFMTA citation dataset on DataSF."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DATASET = "ab4h-6ztd"
API = f"https://data.sf.gov/resource/{DATASET}.json"
META = f"https://data.sf.gov/api/views/{DATASET}"
METER = "(upper(violation_desc) like '%METER%' OR upper(violation_desc) like '%MTR%')"
ISSUED = "citation_issued_datetime"
SF = ZoneInfo("America/Los_Angeles")


def get(url, params=None):
    with requests.Session() as http:
        retry = Retry(total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        http.mount("https://", HTTPAdapter(max_retries=retry))
        result = http.get(url, params=params, timeout=(15, 180))
        result.raise_for_status()
        return result.json()


def grouped(fields, where):
    expressions = [expr for expr, alias in fields]
    columns = [f"{expr} as {alias}" for expr, alias in fields]
    rows = get(API, {"$select": ", ".join(columns + ["count(*) as n"]),
                     "$where": where, "$group": ", ".join(expressions),
                     "$order": ", ".join(expressions), "$limit": 50000})
    if len(rows) >= 50000:
        raise ValueError("Aggregate query reached its row cap")
    return [dict(row, n=int(row["n"])) for row in rows]


def period(latest):
    end = latest.replace(day=1)
    return end.replace(year=end.year - 2), end.replace(year=end.year - 1), end


def download():
    revision = int(get(META)["rowsUpdatedAt"])
    stamp = datetime.fromtimestamp(revision, SF)
    latest = get(API, {"$select": f"max({ISSUED}) as latest",
                       "$where": f"{ISSUED} <= '{stamp:%Y-%m-%dT%H:%M:%S}'"})[0]["latest"]
    prior, start, end = period(date.fromisoformat(latest[:10]))
    def window(first):
        return f"{ISSUED} >= '{first}' AND {ISSUED} < '{end}'"
    recent = window(start) + " AND " + METER
    day = [(f"date_trunc_ymd({ISSUED})", "day")]
    queries = {
        "all_days": (day, window(prior)),
        "meter_days": (day, window(prior) + " AND " + METER),
        "hours": ([(f"date_extract_dow({ISSUED})", "dow"), (f"date_extract_hh({ISSUED})", "hour")], recent),
        "places": ([("analysis_neighborhood", "area")], recent),
        "types": ([("violation_desc", "description")], recent),
    }
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {key: pool.submit(grouped, *args) for key, args in queries.items()}
        rows = {key: job.result() for key, job in jobs.items()}
    if int(get(META)["rowsUpdatedAt"]) != revision:
        raise ValueError("The city published a new revision during this download. Rerun to use it consistently.")
    return stamp, latest, prior, start, end, rows
