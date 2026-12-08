"""Predict, a day ahead, whether an arrival will be 6+ minutes late. Run after analyse.py.

Time order is strict, so nothing is learned from the future:
  fitting rows   May to Aug 2026, history features from Nov 2025 to Apr 2026
  test rows      Sep to Oct 2026, history features from Nov 2025 to Aug 2026
Cancelled arrivals are not predicted.
"""
import json
from pathlib import Path
import duckdb
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, roc_auc_score

ROOT = Path(__file__).parent
FIT = ("2026-05-01", "2026-09-01")
TEST = ("2026-09-01", "2026-11-01")
FIT_ROWS, TEST_ROWS = 1_500_000, 600_000

con = duckdb.connect(str(ROOT / "delays.duckdb"))

# Historical late rates, smoothed towards a wider group when a group is small.
HISTORY = """
CREATE OR REPLACE TEMP TABLE h_all AS
  SELECT avg((delay >= 6)::INT) AS r_all FROM arrivals WHERE NOT cancelled AND planned < '{end}';
CREATE OR REPLACE TEMP TABLE h_type AS
  SELECT train_type, avg((delay >= 6)::INT) AS r_type FROM arrivals WHERE NOT cancelled AND planned < '{end}' GROUP BY 1;
CREATE OR REPLACE TEMP TABLE h_group AS
  SELECT station, train_type, hour(planned) AS hr, sum((delay >= 6)::INT) AS late, count(*) AS n
  FROM arrivals WHERE NOT cancelled AND planned < '{end}' GROUP BY 1, 2, 3;
CREATE OR REPLACE TEMP TABLE h_station AS
  SELECT station, sum(late) / sum(n) AS r_station FROM h_group GROUP BY 1;
CREATE OR REPLACE TEMP TABLE h_train AS
  SELECT train_type, train_number, station, sum((delay >= 6)::INT) AS late, count(*) AS n
  FROM arrivals WHERE NOT cancelled AND planned < '{end}' GROUP BY 1, 2, 3;
"""

FEATURES = """
SELECT (a.delay >= 6)::INT AS late,
  hour(a.planned) AS hr, isodow(a.planned) AS weekday, a.position,
  coalesce(t.r_type, (SELECT r_all FROM h_all)) AS r_type,
  s.r_station,
  (coalesce(g.late, 0) + 50 * coalesce(t.r_type, (SELECT r_all FROM h_all))) / (coalesce(g.n, 0) + 50) AS r_group,
  (coalesce(x.late, 0) + 20 * coalesce(t.r_type, (SELECT r_all FROM h_all))) / (coalesce(x.n, 0) + 20) AS r_train,
  coalesce(x.n, 0) AS train_n
FROM (SELECT * FROM arrivals WHERE NOT cancelled AND planned >= '{start}' AND planned < '{stop}'
      ORDER BY hash(station, train_type, train_number, planned), station, train_type, train_number, planned, position, delay
      LIMIT {rows}) a
LEFT JOIN h_type t USING (train_type)
LEFT JOIN h_station s USING (station)
LEFT JOIN h_group g ON g.station = a.station AND g.train_type = a.train_type AND g.hr = hour(a.planned)
LEFT JOIN h_train x ON x.train_type = a.train_type AND x.train_number = a.train_number AND x.station = a.station
ORDER BY hash(a.station, a.train_type, a.train_number, a.planned), a.station, a.train_type, a.train_number, a.planned,
  a.position, a.delay
"""


def load(history_end, window, rows):
    con.execute(HISTORY.format(end=history_end))
    return con.execute(FEATURES.format(start=window[0], stop=window[1], rows=rows)).df()


fit = load(FIT[0], FIT, FIT_ROWS)
test = load(TEST[0], TEST, TEST_ROWS)
columns = [c for c in fit.columns if c != "late"]

model = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, max_leaf_nodes=63,
                                       min_samples_leaf=200, early_stopping=False, random_state=0)
model.fit(fit[columns], fit["late"])
predicted = model.predict_proba(test[columns])[:, 1]


def score(p):
    return {"brier": round(float(brier_score_loss(test["late"], p)), 4),
            "auc": round(float(roc_auc_score(test["late"], p)), 4)}


def calibration(p):
    out = []
    for i in range(10):
        m = (p >= i / 10) & (p < (i + 1) / 10 if i < 9 else p <= 1)
        if m.sum() >= 200:
            out.append({"predicted": round(float(p[m].mean()), 4),
                        "actual": round(float(test["late"][m].mean()), 4), "n": int(m.sum())})
    return out


constant = [fit["late"].mean()] * len(test)
result = {
    "fit_rows": len(fit), "test_rows": len(test), "test_late_pct": round(100 * float(test["late"].mean()), 2),
    "always_average": {"brier": score(constant)["brier"], "auc": 0.5},
    "baseline": score(test["r_group"].to_numpy()),
    "model": score(predicted),
    "calibration": calibration(predicted),
}
(ROOT / "results" / "model.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
print(json.dumps(result, indent=1))
