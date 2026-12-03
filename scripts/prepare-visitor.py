from pathlib import Path
from io import BytesIO
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "branding/visitor"

def prepare(number, destination, regions, indexed=False):
    image = cv2.imread(str(SOURCE / f"{number}.png"))

    if image is None:
        raise RuntimeError(f"Missing image {number}.png")

    mask = np.zeros(image.shape[:2], dtype=np.uint8)

    for x1, y1, x2, y2 in regions:
        mask[y1:y2, x1:x2] = 255

    result = cv2.inpaint(image, mask, 5, cv2.INPAINT_TELEA)

    result = Image.fromarray(
        cv2.cvtColor(result, cv2.COLOR_BGR2RGB)
    )

    destination.parent.mkdir(parents=True, exist_ok=True)

    if indexed:
        result = result.resize(
            (960, 540), Image.Resampling.LANCZOS
        )
        for colors in (128, 96, 64, 48, 32, 24, 16):
            buffer = BytesIO()
            result.quantize(colors=colors, dither=Image.Dither.NONE).save(
                buffer, format="PNG", optimize=True
            )
            if len(buffer.getvalue()) < 200 * 1024:
                destination.write_bytes(buffer.getvalue())
                print(f"Created: {destination}")
                return
        raise RuntimeError("GRUB background exceeds size budget")

    result.save(destination, optimize=True)
    print(f"Created: {destination}")


prepare(
    1,
    ROOT / "branding/grub/obsidian/background.png",
    [
        (60, 420, 880, 520),
        (85, 525, 675, 580),
        (85, 595, 470, 655),
        (75, 980, 960, 1040),
    ],
    indexed=True,
)

prepare(
    2,
    ROOT / "branding/plymouth/ghostos/visitor.png",
    [
        (200, 540, 455, 630),
        (195, 935, 1725, 980),
    ],
)

prepare(
    3,
    ROOT / "branding/sddm/ghostos/visitor.png",
    [
        (80, 175, 390, 315),
        (80, 315, 550, 445),
        (80, 440, 655, 980),
    ],
)

print("Visitor runtime backgrounds prepared.")
