from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

img = Image.new("RGB", (640, 480), "#09090B")
draw = ImageDraw.Draw(img)

font_path = "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"

title_font = ImageFont.truetype(font_path, 46)
subtitle_font = ImageFont.truetype(font_path, 18)

draw.text(
    (320, 65),
    "GHOSTOS",
    font=title_font,
    fill="#A78BFA",
    anchor="mm"
)

draw.text(
    (320, 110),
    "P H A N T O M",
    font=subtitle_font,
    fill="#F4F4F5",
    anchor="mm"
)

path = Path("iso/ghostos/syslinux/splash.png")
img.save(path)

print("GhostOS boot artwork created.")
print(f"Saved to: {path}")
