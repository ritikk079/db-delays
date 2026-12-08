"""Aggregate arrivals at the fixed stations into results/. Run after prepare.py."""
import json
from pathlib import Path
import duckdb

ROOT = Path(__file__).parent
OUT = ROOT / "results"
LATE = 6                       # minutes; DB counts a stop as punctual below this
MAX_T = 30                     # longest transfer time offered on the page
GAP = 0.10                     # an hour with under 10% of its usual arrivals is a collection hole
MIN_BOARD = 3000               # smallest station group that is ranked
MIN_TRANSFER = 1000            # smallest group offered in the transfer checker
MIN_N = 300                    # smallest group that is shown
START, END = "2025-11-01", "2026-11-01"
LONG_DISTANCE = ("ICE", "IC", "EC", "ECE", "RJ", "RJX", "NJ", "EN", "TGV", "FLX", "EST", "WB", "ES")

con = duckdb.connect(str(ROOT / "delays.duckdb"))

# One row per planned train arrival. Rail replacement buses are not trains and are left out.
# Cancelled arrivals get no delay, so they can never count as on time.
con.execute(f"""
CREATE OR REPLACE TABLE arrivals AS
SELECT station_name AS station, train_type, train_number,
  CASE WHEN train_type IN {LONG_DISTANCE} THEN 'Long distance'
       WHEN train_type = 'S' THEN 'S-Bahn' ELSE 'Regional' END AS category,
  train_line_station_num AS position,
  arrival_planned_time AS planned,
  arrival_is_canceled AS cancelled,
  CASE WHEN NOT arrival_is_canceled
       THEN date_diff('minute', arrival_planned_time, arrival_change_time) END AS delay
FROM stops
WHERE arrival_planned_time >= '{START}' AND arrival_planned_time < '{END}'
  AND train_type IS NOT NULL AND train_type <> 'Bus'
""")

# Remove hours the archive largely missed (compared with the same weekday and hour across the year).
con.execute(f"""
CREATE OR REPLACE TABLE gaps AS
WITH seen AS (SELECT CAST(planned AS DATE) AS d, hour(planned) AS h, count(*) AS n FROM arrivals GROUP BY 1, 2),
grid AS (SELECT d, h FROM (SELECT DISTINCT d FROM seen), (SELECT unnest(range(24)) AS h)),
filled AS (SELECT d, h, coalesce(n, 0) AS n, isodow(d) AS w FROM grid LEFT JOIN seen USING (d, h)),
usual AS (SELECT w, h, median(n) AS med FROM filled GROUP BY 1, 2)
SELECT d, h, n, med FROM filled JOIN usual USING (w, h) WHERE n < {GAP} * med AND med >= 300
""")
removed = con.execute("""SELECT count(*) FROM arrivals WHERE (CAST(planned AS DATE), hour(planned)) IN (SELECT (d, h) FROM gaps)""").fetchone()[0]
con.execute("DELETE FROM arrivals WHERE (CAST(planned AS DATE), hour(planned)) IN (SELECT (d, h) FROM gaps)")
gap_hours = con.execute("SELECT count(*) FROM gaps").fetchone()[0]
con.execute(f"COPY (SELECT * FROM gaps ORDER BY d, h) TO '{(ROOT / 'gaps.csv').as_posix()}' (HEADER)")
print("removed", gap_hours, "gap hours,", removed, "arrivals")

MEASURES = f"""
count(*) AS planned,
round(100.0 * avg(cancelled::INT), 2) AS cancelled_pct,
round(100.0 * avg((delay >= {LATE})::INT), 2) AS late_pct,
quantile_cont(delay, 0.9) AS p90_delay
"""


def rows(sql):
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def save(name, keys, where="true", having="true"):
    order = ", ".join(str(i + 1) for i in range(len(keys)))
    group = f"GROUP BY {order}" if keys else ""
    sort = f"ORDER BY {order}" if keys else ""
    select = ", ".join(keys + [MEASURES])
    sql = f"SELECT {select} FROM arrivals WHERE {where} {group} HAVING {having} {sort}"
    con.execute(f"COPY ({sql}) TO '{(OUT / (name + '.csv')).as_posix()}' (HEADER)")
    print("saved", name)
    return rows(sql)


OUT.mkdir(exist_ok=True)
big = f"count(*) >= {MIN_N}"
data = {
    "late_minutes": LATE,
    "overall": save("overall", [])[0],
    "category": save("by_category", ["category"]),
    "type": save("by_train_type", ["train_type", "category"], having="count(*) >= 20000"),
    "month": save("by_month", ["strftime(planned, '%Y-%m') AS month", "category"]),
    "station": save("by_station", ["station", "category"], having=f"count(*) >= {MIN_BOARD}"),
    "station_all": save("by_station_all", ["station"]),
    "clock": save("by_weekday_hour", ["isodow(planned) AS weekday", "hour(planned) AS hour"]),
    "route": save("by_route_position", ["category", "position"], where="position BETWEEN 1 AND 25", having=big),
    "daily": save("by_day", ["strftime(planned, '%Y-%m-%d') AS day"]),
}

# Transfer checker: for each group, how many arrivals were at least t minutes late, t = 1..MAX_T.
shares = ", ".join(f"count(*) FILTER (WHERE delay >= {t})" for t in range(1, MAX_T + 1))
BAND = """CASE WHEN hour(planned) BETWEEN 5 AND 9 THEN 'Morning (05-10)'
 WHEN hour(planned) BETWEEN 10 AND 14 THEN 'Midday (10-15)'
 WHEN hour(planned) BETWEEN 15 AND 19 THEN 'Afternoon (15-20)'
 ELSE 'Night (20-05)' END"""
transfer = {}
for band in (BAND, "'All day'"):
    cur = con.execute(f"""SELECT station, train_type, {band}, count(*), count(*) FILTER (WHERE cancelled), {shares}
                          FROM arrivals GROUP BY 1, 2, 3 HAVING count(*) >= {MIN_TRANSFER} ORDER BY 1, 2, 3""")
    for station, kind, b, n, cancelled, *late in cur.fetchall():
        transfer.setdefault(station, {}).setdefault(kind, {})[b] = [n, cancelled, *late]
data["transfer"] = transfer
data["minimum"] = {"board": MIN_BOARD, "transfer": MIN_TRANSFER}

# 95% margin for each ranked late share. Trains on the same day share their troubles, so whole days
# (not single arrivals) are treated as the independent units.
margins = {(r[0], r[1]): r[2] for r in con.execute("""
WITH days AS (SELECT station, category, CAST(planned AS DATE) AS d, count(delay) AS n, count(*) FILTER (WHERE delay >= 6) AS late
              FROM arrivals GROUP BY 1, 2, 3),
tot AS (SELECT station, category, sum(late) / sum(n) AS p, sum(n) AS total, count(*) AS k FROM days WHERE n > 0 GROUP BY 1, 2)
SELECT station, category, 196 * sqrt(sum(power(late - p * n, 2)) * k / (k - 1)) / total
FROM days JOIN tot USING (station, category) WHERE n > 0 AND k > 1 GROUP BY station, category, k, total
""").fetchall()}
for r in data["station"]:
    r["margin"] = round(margins[(r["station"], r["category"])], 1)
data["gaps"] = {"hours": gap_hours, "arrivals": removed}

(OUT / "page_data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(data["overall"])
for r in data["category"]:
    print(r)
for r in sorted(data["type"], key=lambda r: -r["planned"]):
    print(r)
days = sorted(data["daily"], key=lambda r: r["planned"])
print("fewest-arrival days", [(d["day"], d["planned"]) for d in days[:8]])
print("median day", days[len(days) // 2]["planned"])
