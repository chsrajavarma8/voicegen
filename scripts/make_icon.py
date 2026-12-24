"""Draw the VoiceGen icon (rounded ultramarine square with five sound bars) as PNG and multi-size ICO."""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "desktop" / "build"
ACCENT = (47, 75, 216, 255)
BARS = [(8, 15, 17), (12, 11, 21), (16, 8, 24), (20, 12, 20), (24, 15, 17)]  # x, y1, y2 on a 32-unit grid


def draw(size: int) -> Image.Image:
    s = 8  # supersample
    n = size * s
    u = n / 32
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=9 * u, fill=ACCENT)
    w = 2.6 * u
    for x, y1, y2 in BARS:
        d.rounded_rectangle([x * u - w / 2, y1 * u - w / 2, x * u + w / 2, y2 * u + w / 2], radius=w / 2, fill="white")
    return img.resize((size, size), Image.LANCZOS)


OUT.mkdir(parents=True, exist_ok=True)
big = draw(512)
big.save(OUT / "icon.png")
draw(256).save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", OUT / "icon.png", OUT / "icon.ico")
