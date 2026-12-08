"""Build the analysis table for a fixed set of large stations and report data quality."""
from pathlib import Path
import duckdb

ROOT = Path(__file__).parent
N_STATIONS = 100

con = duckdb.connect(str(ROOT / "delays.duckdb"))
files = (ROOT / "data" / "data-*.parquet").as_posix()
con.execute(f"CREATE OR REPLACE VIEW raw AS SELECT * FROM read_parquet('{files}')")

# Same stations in every month, so trends are not caused by changing coverage.
con.execute(f"""
CREATE OR REPLACE TABLE stations AS
SELECT station_name, count(*) AS n
FROM raw
WHERE time >= '2025-11-01' AND time < '2026-11-01'
  AND train_type NOT IN ('S', 'Bus')  -- rank by long-distance and regional trains, or city S-Bahn stops dominate
GROUP BY station_name
HAVING count(DISTINCT date_trunc('month', time)) >= (SELECT count(DISTINCT date_trunc('month', time)) FROM raw)
ORDER BY n DESC, station_name
LIMIT {N_STATIONS}
""")
COLUMNS = """id, station_name, eva, train_type, train_number, line_number, train_line_ride_id, train_line_station_num,
delay_in_min, time, arrival_is_canceled, departure_is_canceled, is_additional_stop, is_replacement_train, has_plan_record,
arrival_planned_time, arrival_change_time, departure_planned_time, departure_change_time"""
con.execute(f"""CREATE OR REPLACE TABLE stops AS SELECT {COLUMNS} FROM raw
WHERE station_name IN (SELECT station_name FROM stations) AND time >= '2025-11-01' AND time < '2026-11-01'""")

CHECKS = {
    "rows": "SELECT count(*) FROM stops",
    "repeated ids": "SELECT count(*) - count(DISTINCT id) FROM stops",
    "missing delay": "SELECT count(*) FROM stops WHERE delay_in_min IS NULL",
    "missing train type": "SELECT count(*) FROM stops WHERE train_type IS NULL",
    "delay under -60 or over 600 min": "SELECT count(*) FROM stops WHERE delay_in_min < -60 OR delay_in_min > 600",
    "cancelled arrivals": "SELECT count(*) FROM stops WHERE arrival_is_canceled",
    "no planned time": "SELECT count(*) FROM stops WHERE arrival_planned_time IS NULL AND departure_planned_time IS NULL",
    "days covered": "SELECT count(DISTINCT CAST(time AS DATE)) FROM stops",
}
lines = ["| Check | Count |", "|---|---|"]
for name, sql in CHECKS.items():
    lines.append(f"| {name} | {con.execute(sql).fetchone()[0]:,} |")
report = "\n".join(lines) + "\n"
(ROOT / "data_quality.md").write_text(report, encoding="utf-8")
print(report)
