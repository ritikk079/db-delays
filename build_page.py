"""Put results/*.json into the template to make index.html (one self-contained page)."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
page = (ROOT / "page_template.html").read_text(encoding="utf-8")
check = pd.read_csv(ROOT / "results" / "official_comparison.csv").to_json(orient="records")
(ROOT / "results" / "official_comparison.json").write_text(check, encoding="utf-8")
for marker, name in (("/*DATA*/null", "page_data.json"), ("/*MODEL*/null", "model.json"), ("/*CHECK*/null", "official_comparison.json")):
    data = (ROOT / "results" / name).read_text(encoding="utf-8").replace("</", "<\\/")
    page = page.replace(marker, data)
(ROOT / "index.html").write_text(page, encoding="utf-8")
print("index.html", (ROOT / "index.html").stat().st_size // 1024, "KB")
