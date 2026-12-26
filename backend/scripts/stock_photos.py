"""Default photos for a trade, for owners who have none yet (app/stock, used by app/site_stock.py and app/page_kit.py).

Run from backend/:  .venv/bin/python -m scripts.stock_photos      (only makes missing ones; about $0.03 a picture)
"""
import io

from PIL import Image

from app import google_media
from app.site_stock import STOCK

STYLE = ("Photorealistic commercial photo for a small Indian business, natural light, shallow depth of field, honest and "
         "ordinary, not luxurious. No words, letters, numbers, logos or brand names anywhere.")
PICTURES = {
    "fashion": {"hero": "A smiling Indian shopkeeper woman showing a bright silk saree to a customer in a small saree shop, shelves of folded sarees behind",
                "g1": "Neatly folded colourful cotton and silk sarees stacked on a shop shelf, close-up"},
    "bakery": {"hero": "A home baker in an Indian kitchen finishing a pretty birthday cake with cream flowers, hands and cake in focus",
               "g1": "A birthday cake with candles on a table at an Indian family party, children blurred behind"},
    "repairs": {"hero": "An Indian technician in a plain blue uniform servicing a wall-mounted split air conditioner in a tidy flat",
                "g1": "A toolbox and an Indian technician's hands repairing a home appliance on a clean floor, close-up"},
}


def main() -> None:
    key = google_media.primary_key() or google_media._platform_key()
    for trade, shots in PICTURES.items():
        for slot, what in shots.items():
            out = STOCK / f"{trade}-{slot}.webp"
            if out.exists():
                continue
            img = Image.open(io.BytesIO(google_media.generate_images(key, f"{what}. {STYLE}", 1200, 900, 1)[0])).convert("RGB")
            img.thumbnail((1200, 900))
            img.save(out, "WEBP", quality=74, method=6)
            print(out.name, img.size, f"{out.stat().st_size // 1024} KB", flush=True)


if __name__ == "__main__":
    main()
