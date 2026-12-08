"""Download 12 monthly files (about 4.3 GB) from the public archive. Safe to re-run."""
from pathlib import Path
import requests

BASE = "https://huggingface.co/datasets/piebro/deutsche-bahn-data/resolve/main/monthly_processed_data"
MONTHS = ["2025-11", "2025-12"] + [f"2026-{m:02d}" for m in range(1, 11)]
OUT = Path(__file__).parent / "data"


def download(month):
    target = OUT / f"data-{month}.parquet"
    if target.exists():
        print("have", target.name)
        return
    part = target.with_suffix(".part")
    with requests.get(f"{BASE}/{target.name}", stream=True, timeout=60) as r:
        r.raise_for_status()
        expected = int(r.headers.get("content-length", 0))
        with open(part, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    if expected and part.stat().st_size != expected:
        raise IOError(f"{target.name} is incomplete, run again")
    part.rename(target)
    print("done", target.name)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for month in MONTHS:
        download(month)
