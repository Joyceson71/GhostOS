#!/usr/bin/env python3
"""Import ten distinct, user-authorized full-resolution horror wallpaper exports."""
import argparse
import hashlib
import io
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "branding/wallpapers/apparitions"
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
LIMIT = 25 * 1024 * 1024

def sort_key(name):
    return [int(p) if p.isdigit() else p.casefold()
            for p in re.split(r"(\d+)", name)]

def inputs(source):
    if source.is_dir():
        files = sorted((p for p in source.iterdir()
                        if p.is_file() and p.suffix.lower() in EXTENSIONS),
                       key=lambda p: sort_key(p.name))
        if len(files) != 10:
            raise ValueError("Expected exactly ten wallpaper image files")
        for p in files:
            if p.stat().st_size > LIMIT:
                raise ValueError(f"Image too large: {p.name}")
            yield p.name, p.read_bytes()
    elif zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as archive:
            files = sorted((f for f in archive.infolist()
                            if not f.is_dir() and "__MACOSX" not in f.filename
                            and Path(f.filename).suffix.lower() in EXTENSIONS),
                           key=lambda f: sort_key(f.filename))
            if len(files) != 10:
                raise ValueError("Expected exactly ten wallpaper images in ZIP")
            for f in files:
                if f.file_size > LIMIT:
                    raise ValueError(f"Image too large: {f.filename}")
                yield f.filename, archive.read(f)
    else:
        raise ValueError("Choose a folder of ten images or a ZIP export")

def signature(im):
    gray = im.convert("L").resize((17, 16), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    return sum((pixels[y*17+x] > pixels[y*17+x+1]) << (y*16+x)
               for y in range(16) for x in range(16))

def prepare(source, dest, source_url=""):
    if dest.exists():
        raise ValueError("Apparitions already imported; back up before replacing")
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".apparitions-", dir=dest.parent))
    try:
        records = []
        signatures = []
        for index, (name, data) in enumerate(inputs(source)):
            with Image.open(io.BytesIO(data)) as original:
                im = ImageOps.exif_transpose(original).convert("RGB")
                w,h = im.size
                if w < 1920 or h < 1080 or abs(w/h - 16/9) > .05:
                    raise ValueError(f"{name}: export full-resolution 16:9 artwork (1920x1080 or higher)")
                im = ImageOps.fit(im, (1920,1080), Image.Resampling.LANCZOS)
            sig = signature(im)
            for previous, old in signatures:
                if (sig ^ old).bit_count() < 22:
                    raise ValueError(f"Near-duplicate scenes: {previous} and {name}")
            signatures.append((name,sig))
            # Neutral IDs preserve page order without asserting what a scene depicts.
            output = f"apparition-{index+1:02}.png"
            target = staging / output
            im.save(target, compress_level=3)
            records.append({"file": output, "original": name,
                            "source_sha256": hashlib.sha256(data).hexdigest(),
                            "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
        if len(records) != 10:
            raise ValueError("Exactly ten distinct images are required")
        (staging/"credits.json").write_text(json.dumps({
            "source": "User-supplied generated artwork export",
            "source_url": source_url,
            "rights": "Importer confirmed permission to redistribute; no third-party license asserted.",
            "wallpapers": records}, indent=2)+"\n")
        staging.rename(dest)
    finally:
        if staging.exists():
            shutil.rmtree(staging)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--source-url", default="")
    parser.add_argument("--confirm-rights", action="store_true",
                        help="Confirm permission to redistribute exported artwork")
    args = parser.parse_args()
    if not args.confirm_rights:
        parser.error("--confirm-rights is required for artwork added to the repository")
    try:
        prepare(args.source, DEST, args.source_url)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Import refused: {exc}\n")
    print("Imported ten wallpapers. Run scripts/sync-profile.py --apply and source validation.")

if __name__ == "__main__":
    main()
