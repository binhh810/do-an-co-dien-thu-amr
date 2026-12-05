"""A clearly marked schematic for practicing the annotation UI, never training."""

from PIL import Image, ImageDraw


def ensure_practice_image(raw):
    path = raw / "practice_only" / "practice_box.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGB", (800, 500), "#ececec")
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 799, 80), fill="#ffd966")
        draw.text((25, 20), "PRACTICE ONLY - schematic, NOT a training photo", fill="black", font_size=24)
        draw.rectangle((220, 150, 570, 400), fill="#b9783c", outline="#633c1c", width=5)
        draw.rectangle((375, 150, 410, 400), fill="#e2bc80")
        draw.text((245, 260), "cardboard_box", fill="black", font_size=26)
        draw.text((25, 450), "Choose class 1, draw a box around the rectangle, then press S.", fill="black", font_size=20)
        image.save(path)
    return path
