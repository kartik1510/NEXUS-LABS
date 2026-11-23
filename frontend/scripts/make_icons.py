"""Draw the SkillBridge app icons (a suspension bridge). Run from the repo root:

    cd backend && uv run python ../frontend/scripts/make_icons.py

Writes public/icons/*.png and src/app/icon.png. Requires Pillow (installed with pdfplumber).
"""

from pathlib import Path

from PIL import Image, ImageDraw

NAVY = (11, 59, 91, 255)
TEAL = (20, 184, 166, 255)
WHITE = (255, 255, 255, 255)
FRONTEND = Path(__file__).resolve().parents[1]


def draw_icon(size: int, *, maskable: bool) -> Image.Image:
    scale = 4  # draw big, then downsample for smooth edges
    canvas = size * scale
    image = Image.new("RGBA", (canvas, canvas), NAVY if maskable else (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if not maskable:
        draw.rounded_rectangle((0, 0, canvas - 1, canvas - 1), radius=canvas // 5, fill=NAVY)

    inset = 0.24 if maskable else 0.17  # maskable icons keep their content in the safe zone
    left, right = canvas * inset, canvas * (1 - inset)
    deck_y = canvas * 0.66
    top_y = canvas * 0.30
    sag_y = canvas * 0.56
    t1, t2 = canvas * 0.36, canvas * 0.64  # tower x positions
    stroke = max(canvas // 30, 2)

    # main cable: a parabola between the tower tops, sagging towards the deck
    half = (t2 - t1) / 2
    centre = (t1 + t2) / 2
    steps = 48
    cable = [
        (t1 + (t2 - t1) * i / steps, sag_y - (sag_y - top_y) * (((t1 + (t2 - t1) * i / steps) - centre) / half) ** 2)
        for i in range(steps + 1)
    ]
    # hangers: thin verticals from the main cable down to the deck
    for x, y in cable[4:-3:4]:
        draw.line((x, y, x, deck_y), fill=WHITE, width=max(stroke // 3, 1))
    draw.line(cable, fill=TEAL, width=stroke, joint="curve")
    # side stays: straight lines from each tower top down to the deck ends
    draw.line((left, deck_y, t1, top_y), fill=TEAL, width=stroke)
    draw.line((t2, top_y, right, deck_y), fill=TEAL, width=stroke)
    # towers and deck
    for x in (t1, t2):
        draw.rectangle((x - stroke, top_y - stroke, x + stroke, deck_y + stroke), fill=WHITE)
    draw.rectangle((left - stroke, deck_y, right + stroke, deck_y + stroke * 1.6), fill=WHITE)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    out = FRONTEND / "public" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    draw_icon(192, maskable=False).save(out / "icon-192.png")
    draw_icon(512, maskable=False).save(out / "icon-512.png")
    draw_icon(512, maskable=True).save(out / "icon-maskable-512.png")
    draw_icon(180, maskable=True).save(out / "apple-touch-icon.png")
    draw_icon(64, maskable=False).save(FRONTEND / "src" / "app" / "icon.png")
    print("icons written")


if __name__ == "__main__":
    main()
