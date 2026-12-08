"""Compare our on-time shares with Deutsche Bahn's published monthly figures. Run after analyse.py.

Official figures (reference/db_official.csv) were read on 2 Dec 2026 from
https://www.deutschebahn.com/de/konzern/konzernprofil/zahlen_fakten/puenktlichkeitswerte-6878476
They count all intermediate and final stops of DB passenger trains; on time means under 6 minutes late.
"""
from pathlib import Path
import duckdb

ROOT = Path(__file__).parent
con = duckdb.connect(str(ROOT / "delays.duckdb"))
FILES = (ROOT / "data" / "data-*.parquet").as_posix()
# DB's own long-distance train types, leaving out other operators such as FLX.
DB_LONG = "('ICE', 'IC', 'EC', 'ECE')"
ONTIME = "round(100.0 * avg((date_diff('minute', arrival_planned_time, arrival_change_time) < 6)::INT), 1)"

con.execute(f"""
CREATE OR REPLACE TEMP TABLE every_station AS
SELECT strftime(arrival_planned_time, '%Y-%m') AS month, {ONTIME} AS ontime, count(*) AS n
FROM read_parquet('{FILES}')
WHERE train_type IN {DB_LONG} AND NOT arrival_is_canceled
  AND arrival_planned_time >= '2025-11-01' AND arrival_planned_time < '2026-11-01'
  AND (CAST(arrival_planned_time AS DATE), hour(arrival_planned_time)) NOT IN (SELECT (d, h) FROM gaps)
GROUP BY 1
""")
con.execute(f"""
CREATE OR REPLACE TEMP TABLE every_regional AS
SELECT strftime(arrival_planned_time, '%Y-%m') AS month, {ONTIME} AS ontime
FROM read_parquet('{FILES}')
WHERE train_type NOT IN ('ICE','IC','EC','ECE','RJ','RJX','NJ','EN','TGV','FLX','EST','WB','ES','Bus') AND NOT arrival_is_canceled
  AND arrival_planned_time >= '2025-11-01' AND arrival_planned_time < '2026-11-01'
  AND (CAST(arrival_planned_time AS DATE), hour(arrival_planned_time)) NOT IN (SELECT (d, h) FROM gaps)
GROUP BY 1
""")
sql = f"""
WITH hubs AS (
  SELECT strftime(planned, '%Y-%m') AS month,
    round(100.0 * avg((delay < 6)::INT) FILTER (WHERE train_type IN {DB_LONG}), 1) AS hubs_long,
    round(100.0 * avg((delay < 6)::INT) FILTER (WHERE category <> 'Long distance'), 1) AS hubs_regional
  FROM arrivals WHERE NOT cancelled GROUP BY 1)
SELECT o.month, o.long_distance_ontime AS official_long, e.ontime AS all_stations_long, h.hubs_long,
  o.regional_and_sbahn_ontime AS official_regional, r.ontime AS all_stations_regional, h.hubs_regional
FROM read_csv('{(ROOT / "reference" / "db_official.csv").as_posix()}', types={{'month': 'VARCHAR'}}) o
JOIN every_station e USING (month) JOIN every_regional r USING (month) JOIN hubs h USING (month) ORDER BY 1
"""
(ROOT / "results").mkdir(exist_ok=True)
con.execute(f"COPY ({sql}) TO '{(ROOT / 'results' / 'official_comparison.csv').as_posix()}' (HEADER)")
table = con.execute(sql).df()
print(table.to_string(index=False))
print("\naverage gap to official, percentage points")
for column, base in (("all_stations_long", "official_long"), ("hubs_long", "official_long"), ("all_stations_regional", "official_regional"), ("hubs_regional", "official_regional")):
    print(f"  {column:18} {(table[column] - table[base]).mean():+.1f}   correlation {table[column].corr(table[base]):.2f}")
