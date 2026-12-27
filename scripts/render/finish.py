"""backend/.venv/bin/python scripts/render/finish.py <folder from render.mjs>: takes the last grain out and writes backend/app/stock/*.webp."""
import sys
from pathlib import Path

import cv2

OUT = Path(__file__).resolve().parents[2] / "backend" / "app" / "stock"
for f in sorted(Path(sys.argv[1]).glob("*.png")):
    im = cv2.fastNlMeansDenoisingColored(cv2.imread(str(f)), None, 3, 6, 5, 15)
    cv2.imwrite(str(OUT / f"{f.stem}.webp"), im, [cv2.IMWRITE_WEBP_QUALITY, 80])
    print(f.stem, (OUT / f"{f.stem}.webp").stat().st_size // 1024, "KB")
