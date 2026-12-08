"""Why was long-distance lateness higher in July 2026 than in April? Run after analyse.py. Writes results/july_vs_april.json."""
import json
from pathlib import Path
import duckdb

ROOT = Path(__file__).parent
con = duckdb.connect(str(ROOT / "delays.duckdb"), read_only=True)
LD = "category = 'Long distance' AND year(planned) = 2026 AND month(planned) IN (4, 7)"
LATE = "100.0 * avg((delay >= 6)::INT)"
# Days around the late-June and late-July heat waves that DB named, falling in July.
HEAT = "(day(planned) <= 3 OR day(planned) >= 28)"


def rows(sql):
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


out = {
    "months": rows(f"""SELECT month(planned) AS month, round({LATE}, 1) AS late_pct,
        round(100.0 * avg(cancelled::INT), 1) AS cancelled_pct,
        round(100.0 * avg((delay >= 60)::INT), 1) AS hour_or_more_pct
        FROM arrivals WHERE {LD} GROUP BY 1 ORDER BY 1"""),
    "categories": rows("""SELECT category, month(planned) AS month, round(100.0 * avg((delay >= 6)::INT), 1) AS late_pct
        FROM arrivals WHERE year(planned) = 2026 AND month(planned) IN (4, 7) GROUP BY 1, 2 ORDER BY 1, 2"""),
    "july_without_heat_days": rows(f"SELECT round({LATE}, 1) AS late_pct FROM arrivals WHERE {LD} AND month(planned) = 7 AND NOT {HEAT}")[0],
    "days_55_or_more": rows(f"""SELECT month, count(*) FILTER (WHERE late >= 55) AS days, count(*) AS of_days FROM
        (SELECT month(planned) AS month, CAST(planned AS DATE) AS d, {LATE} AS late FROM arrivals WHERE {LD} GROUP BY 1, 2)
        GROUP BY 1 ORDER BY 1"""),
    # Would July look different with April's station mix?
    "station_mix": rows(f"""WITH s AS (SELECT station, month(planned) AS m, count(*) FILTER (WHERE NOT cancelled) AS n,
          avg((delay >= 6)::INT) AS r FROM arrivals WHERE {LD} GROUP BY 1, 2),
        j AS (SELECT a.n AS na, a.r AS ra, b.n AS nb, b.r AS rb FROM s a JOIN s b ON a.station = b.station AND a.m = 4 AND b.m = 7)
        SELECT round(100 * sum(na * ra) / sum(na), 1) AS april, round(100 * sum(nb * rb) / sum(nb), 1) AS july,
          round(100 * sum(na * rb) / sum(na), 1) AS july_rates_april_mix,
          count(*) FILTER (WHERE na >= 200) AS stations, count(*) FILTER (WHERE na >= 200 AND rb > ra) AS stations_worse FROM j""")[0],
    "route": rows(f"""SELECT CASE WHEN position <= 3 THEN '1-3' WHEN position <= 7 THEN '4-7' ELSE '8+' END AS stops,
        month(planned) AS month, round({LATE}, 1) AS late_pct FROM arrivals WHERE {LD} GROUP BY 1, 2 ORDER BY 1, 2"""),
}
(ROOT / "results" / "july_vs_april.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out))
