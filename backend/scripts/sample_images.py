"""Makes the pictures on the public site's sample pages with AIMVA's own picture engine (the platform Google key).

Run from backend/:  python -m scripts.sample_images        (only makes pictures that are missing; --force remakes all)
Then:               python -m scripts.landing_samples      and  node ../frontend/scripts/sample-shots.cjs
About $0.03 a picture. The businesses are fictional, so every prompt asks for no words, logos or brand names.
"""
import io
import sys
from pathlib import Path

from PIL import Image

from app import google_media

OUT = Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples" / "img"
STYLE = ("Photorealistic commercial photo for a small Indian business website, natural light, shallow depth of field, "
         "warm and inviting. No text, no words, no logos, no watermarks, no brand names.")

# key -> [(name, (width, height), what the picture shows)]. Keys match scripts/landing_samples.py.
PICTURES = {
    "dental": [
        ("hero", (1600, 1200), "A bright modern dental clinic treatment room in Hyderabad, teal accents, a smiling Indian woman dentist in scrubs welcoming a patient"),
        ("g1", (1200, 900), "Close-up of a calm Indian patient smiling in a dental chair after treatment, soft clinic light"),
        ("g2", (1200, 900), "A clean, modern dental clinic reception with plants and comfortable seating"),
        ("g3", (1200, 900), "A gentle dentist showing a child a toothbrush, kids' dentistry, cheerful room"),
    ],
    "coaching": [
        ("hero", (1600, 1200), "Indian high-school students in a small bright classroom solving physics problems with a teacher at a whiteboard covered in diagrams"),
        ("g1", (1200, 900), "A teacher helping a student one-on-one with maths at a desk, evening light"),
        ("g2", (1200, 900), "Students writing a mock test in a quiet classroom, rows of desks"),
        ("g3", (1200, 900), "A small group of Indian teenagers discussing notes together, laughing"),
    ],
    "homes": [
        ("hero", (1600, 1200), "A modern residential apartment tower in Bengaluru at golden hour, landscaped garden and swimming pool in front"),
        ("g1", (1200, 900), "A bright living room of a new 3 BHK apartment with a balcony and city view, warm interiors"),
        ("g2", (1200, 900), "A rooftop clubhouse with a swimming pool at dusk, lounge chairs"),
        ("g3", (1200, 900), "A kids' play area in a gated community garden, trees and walking paths"),
    ],
    "cafe": [
        ("hero", (1600, 1200), "South Indian breakfast on a banana leaf: crispy ghee dosa, idli, coconut chutney and sambar, with filter coffee in a steel tumbler and dabarah"),
        ("g1", (1200, 900), "Filter coffee being poured between a steel tumbler and dabarah, frothy, morning light"),
        ("g2", (1200, 900), "A cosy small tiffin cafe interior in Bengaluru with wooden tables and a busy counter"),
        ("g3", (1200, 900), "Soft idlis and pongal served on a plate with chutneys, top-down"),
    ],
    "salon": [
        ("hero", (1600, 1200), "A stylish modern unisex salon in Pune with green plants, warm lights, a stylist cutting an Indian man's hair"),
        ("g1", (1200, 900), "A relaxing hair spa treatment, Indian woman with eyes closed, soft towels"),
        ("g2", (1200, 900), "Bridal makeup in progress, Indian bride in red and gold, makeup artist applying finishing touches"),
        ("g3", (1200, 900), "Salon styling stations with round mirrors and plants, clean and bright"),
    ],
    "fitness": [
        ("hero", (1600, 1200), "A bright modern fitness studio in Chennai, a group of Indian adults doing a high-energy workout class with a coach"),
        ("g1", (1200, 900), "A personal trainer guiding an Indian woman doing kettlebell squats"),
        ("g2", (1200, 900), "A morning yoga class on mats in a studio with large windows"),
        ("g3", (1200, 900), "Clean gym floor with dumbbells and rowing machines, morning light"),
    ],
}


def path_for(key: str, name: str) -> Path:
    return OUT / f"{key}-{name}.webp"


def main(force: bool = False) -> None:
    key = google_media.primary_key() or google_media._platform_key()
    if not key:
        sys.exit("No Google key: set GEMINI_API_KEY (or GOOGLE_MEDIA_API_KEY) in backend/.env.")
    OUT.mkdir(parents=True, exist_ok=True)
    made = 0
    for sample, pics in PICTURES.items():
        for name, (w, h), what in pics:
            out = path_for(sample, name)
            if out.exists() and not force:
                continue
            data = google_media.generate_images(key, f"{what}. {STYLE}", w, h, 1)[0]
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((w, h), Image.LANCZOS)
            img.save(out, "WEBP", quality=74, method=6)
            made += 1
            print(out.name, img.size, f"{out.stat().st_size // 1024} KB", flush=True)
    print(f"made {made} picture(s)")


if __name__ == "__main__":
    main("--force" in sys.argv)
