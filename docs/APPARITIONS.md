# Apparitions wallpaper pack

The optional ten-image pack is additive: it does not replace the existing
24 wallpapers or affect boot branding. Export all ten distinct, text-free
Canva pages as PNGs at full 1920x1080 or greater resolution. Do not use
thumbnails or screenshots. The import tool accepts the resulting ZIP or
folder, checks the image count and rejects near-duplicates and undersized
images. It records source and output hashes and preserves page order.

From the GhostOS repository, after verifying redistribution rights:

    python scripts/import-apparitions.py ~/Downloads/Apparitions.zip --confirm-rights
    python scripts/sync-profile.py --apply
    python scripts/check-ghost-wallpaper.py
    bash tools/ghost-wallpaper set apparition-01.png

Use Alt+Shift+W to rotate wallpapers, or use ghost-wallpaper menu.
Only commit the actual exported artwork and its credits after checking
the contact sheet. The importer refuses to overwrite an existing pack.
