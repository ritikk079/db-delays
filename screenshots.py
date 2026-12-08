"""Save pictures of the page's sections into images/ with headless Microsoft Edge. Run after build_page.py."""
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).parent
EDGE = next(p for p in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")) if p.exists())
# name: (what to show, window height)
SHOTS = {"01_top": ("header", 560), "02_board": ("section:nth-of-type(1)", 900), "03_clock": ("section:nth-of-type(2)", 800),
         "04_transfer": ("section:nth-of-type(4)", 720), "05_official": ("section:nth-of-type(6)", 640)}

page = (ROOT / "index.html").read_text(encoding="utf-8")
(ROOT / "images").mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    for name, (keep, height) in SHOTS.items():
        css = f"<style>header,section,footer{{display:none}}{keep}{{display:block!important;border:0}}.flap{{animation:none!important}}</style></head>"
        copy = Path(tmp) / f"{name}.html"
        copy.write_text(page.replace("</head>", css), encoding="utf-8")
        target = ROOT / "images" / f"{name}.png"
        subprocess.run([str(EDGE), "--headless=new", "--no-first-run", "--disable-gpu", f"--user-data-dir={Path(tmp) / 'profile'}",
                        f"--window-size=1016,{height}", "--hide-scrollbars", "--virtual-time-budget=4000",
                        f"--screenshot={target}", copy.as_uri()], check=True, capture_output=True, timeout=90)
        for _ in range(60):  # Edge can return before the picture is written
            if target.exists() and target.stat().st_size:
                break
            time.sleep(1)
        print(target.name, target.stat().st_size // 1024, "KB")
