# Luna cinematic live wallpapers

Six original AI-generated landscape artworks, stored as quality-93 JPEG files
(1672 × 941). The original verse-bearing theme PNGs remain unchanged and serve
as fallbacks. All scenes are displaced locally by the Qt shader, not replaced
with generated geometry or decoded videos. The shader targets both desktop
GLSL and SPIR-V; the scripture is drawn as a separate, fixed text layer.
The Bible text uses KJV; excerpt labels identify partial verses.

| Theme | Verse | Motion |
| --- | --- | --- |
| luna-drift | Psalm 46:10 (excerpt) | Lake reflection and low clouds |
| faithful-witness | John 1:5 | Sea swells and storm clouds |
| lesser-light | Genesis 1:16 (excerpt) | Canyon mist and twilight |
| moonlit-refuge | Psalm 91:2 | Falls, pool ripples and mist |
| night-of-praise | Psalm 19:1 | Aurora and fjord reflection |
| eternal-light | Isaiah 60:19 (excerpt) | Ocean and cloud light |

Recompile shader after editing using Qt 6 shader tools:
```sh
qsb --glsl '100 es,120,150' -o ambient.frag.qsb ambient.frag
```
Run from the wallpaper configuration directory; on Arch the executable may
be at /usr/lib/qt6/bin/qsb. The checked-in shader is built with Qt 6.12.1.

The scene loader holds one active scene and one prospective scene. It
debounces repeated requests and discards superseded loads. Only one
transition is active; the verse changes through one typography layer.
Unknown wallpaper paths are rendered unchanged, and an unavailable cinematic
asset falls back to its original theme PNG.
