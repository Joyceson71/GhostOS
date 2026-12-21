# Luna cinematic live wallpapers

Six original AI-generated landscape artworks, stored as quality-93 JPEG files
(1672 × 941). The original verse-bearing theme PNGs remain unchanged and serve
as fallbacks. All scenes are displaced locally by the Qt shader, not replaced
with generated geometry or decoded videos. The shader targets both desktop
GLSL and SPIR-V; the scripture is drawn as a separate, fixed text layer.
The motion uses staggered texture advection and cross-faded directional mist,
with stronger localized water flow, waterfall motion and aurora shimmer.
The ten-second clock drives multiple faster, seamless cycles.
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

### Physical motion verification
On the 1366 × 768 laptop display, comparison of frames 1.1 seconds apart
in selected environmental regions detected the following percentages of
pixels changing by at least 8/255 in luminance:

| Theme | Changed pixels |
| --- | ---: |
| Luna Drift | 23.7% |
| Faithful Witness | 45.8% |
| Lesser Light | 24.3% |
| Moonlit Refuge | 36.1% |
| Night of Praise | 36.7% |
| Eternal Light | 32.3% |

These are localized physical-display samples, not whole-screen averages.
Run `python3 scripts/check-live-wallpaper-motion.py --region "810,140 530x590"`
on an empty workspace showing the selected theme to reproduce a motion check.
The test stops if the workspace or theme changes, and does not retain captures.
