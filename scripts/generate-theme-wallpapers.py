import json
from pathlib import Path
from PIL import Image, ImageDraw

themes = json.loads(
    Path("config/ghostos/themes.json").read_text()
)

output = Path("branding/wallpapers/themes")
output.mkdir(parents=True, exist_ok=True)

def rgb(value):
    return tuple(bytes.fromhex(value.lstrip("#")))

width, height = 1920, 1080

for name, theme in themes.items():
    bg = rgb(theme["background"])
    surface = rgb(theme["surface"])
    accent = rgb(theme["accent"])

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)

    for y in range(height):
        t = y / (height - 1)
        color = tuple(
            int(bg[i] * (1 - t) + surface[i] * t)
            for i in range(3)
        )
        draw.line((0, y, width, y), fill=color)

    cx, cy = width // 2, height // 2

    for radius in (220, 180, 140):
        draw.polygon(
            [
                (cx, cy - radius),
                (cx + radius, cy),
                (cx, cy + radius),
                (cx - radius, cy)
            ],
            outline=accent,
            width=2
        )

    img.save(output / f"{name}.png")
    print(f"[OK] Wallpaper: {name}")
