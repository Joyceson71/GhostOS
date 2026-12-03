from pathlib import Path
import argparse
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "branding/visitor"

def prepare(number, destination, regions, grub=False):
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

    if grub:
        result = result.resize(
            (960, 540), Image.Resampling.LANCZOS
        )
        # GRUB's PNG decoder has rejected packed 4-bit palette images.
        # Keep full RGB detail, with 8 bits per channel and no interlace.
        result = result.convert("RGB")

    result.save(destination, optimize=True)
    print(f"Created: {destination}")


parser = argparse.ArgumentParser(description="Prepare Visitor runtime artwork")
parser.add_argument("--grub-only", action="store_true",
                    help="Leave working Plymouth and SDDM assets untouched")
args = parser.parse_args()

prepare(
    1,
    ROOT / "branding/grub/obsidian/background.png",
    [
        (60, 420, 880, 520),
        (85, 525, 675, 580),
        (85, 595, 470, 655),
        (75, 980, 960, 1040),
    ],
    grub=True,
)

if not args.grub_only:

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
