"""Check the page's numbers against an independent pandas calculation and basic rules."""
import json
import unittest
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
DATA = json.loads((ROOT / "results" / "page_data.json").read_text(encoding="utf-8"))
MODEL = json.loads((ROOT / "results" / "model.json").read_text(encoding="utf-8"))


def from_source(station, train_type):
    """Recompute one group straight from the downloaded files, without DuckDB or our SQL."""
    columns = ["station_name", "train_type", "arrival_planned_time", "arrival_change_time", "arrival_is_canceled"]
    frames = [pd.read_parquet(f, columns=columns, filters=[("station_name", "==", station), ("train_type", "==", train_type)])
              for f in sorted((ROOT / "data").glob("data-*.parquet"))]
    a = pd.concat(frames)
    t = a.arrival_planned_time
    a = a[(t >= "2025-11-01") & (t < "2026-11-01")]
    gaps = pd.read_csv(ROOT / "gaps.csv", parse_dates=["d"])
    holes = set(gaps.d + pd.to_timedelta(gaps.h, unit="h"))
    a = a[~a.arrival_planned_time.dt.floor("h").isin(holes)]
    ran = a[~a.arrival_is_canceled]
    # whole minutes between clock minutes, the same rule as SQL date_diff
    delay = (ran.arrival_change_time.dt.floor("min") - ran.arrival_planned_time.dt.floor("min")).dt.total_seconds() / 60
    return len(a), int(a.arrival_is_canceled.sum()), delay


class PageNumbers(unittest.TestCase):
    @unittest.skipUnless(any((ROOT / "data").glob("data-*.parquet")), "source data missing: run python download.py")
    def test_transfer_checker_matches_source(self):
        for station, kind in (("Köln Hbf", "ICE"), ("Hannover Hbf", "RE")):
            planned, cancelled, delay = from_source(station, kind)
            group = DATA["transfer"][station][kind]["All day"]
            self.assertEqual(group[:2], [planned, cancelled])
            self.assertEqual(group[2:], [int((delay >= t).sum()) for t in range(1, 31)])

    def test_categories_add_up(self):
        self.assertEqual(sum(r["planned"] for r in DATA["category"]), DATA["overall"]["planned"])
        self.assertEqual(sum(r["planned"] for r in DATA["clock"]), DATA["overall"]["planned"])
        self.assertEqual(sum(r["planned"] for r in DATA["station_all"]), DATA["overall"]["planned"])

    def test_100_stations_and_clock_is_complete(self):
        self.assertEqual(len(DATA["station_all"]), 100)
        self.assertEqual(len(DATA["clock"]), 7 * 24)

    def test_longer_delays_are_never_more_common(self):
        for types in DATA["transfer"].values():
            for bands in types.values():
                for planned, cancelled, *late in bands.values():
                    self.assertEqual(late, sorted(late, reverse=True))
                    self.assertLessEqual(late[0] + cancelled, planned)

    def test_small_groups_are_hidden_and_margins_shown(self):
        for r in DATA["station"]:
            self.assertGreaterEqual(r["planned"], 3000)
            self.assertGreater(r["margin"], 0)
        for types in DATA["transfer"].values():
            for bands in types.values():
                for group in bands.values():
                    self.assertGreaterEqual(group[0], 1000)

    def test_tracks_official_figures(self):
        c = pd.read_csv(ROOT / "results" / "official_comparison.csv")
        self.assertEqual(len(c), 12)
        self.assertGreater(c.all_stations_long.corr(c.official_long), 0.9)

    def test_model_beats_baseline(self):
        self.assertLess(MODEL["model"]["brier"], MODEL["baseline"]["brier"])


if __name__ == "__main__":
    unittest.main()
