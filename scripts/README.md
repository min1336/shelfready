# Scripts

These are development and build tools, not part of the engine. They need a few
packages that the runtime does not:

| script | needs | makes |
|---|---|---|
| `make_visuals.py` | `Pillow`, `reportlab`, `matplotlib` | `presentation/cover.png`, `three-labels.png`, `fibre-threshold.png`, `slides.pdf` |
| `make_video.py` | `Pillow`, `ffmpeg` | `demo/shelfready-demo.mp4` (from real CLI output) |
| `snapshot.py` | — (engine only) | `docs/ui-*.html`, self-contained page snapshots |
| `wellknown_submit.py` | — (stdlib) | an index record after deployment |
| `publish_github.sh` | `gh`, `git` | the public repository (asks first) |

Everything the engine needs is in the Python standard library.

```bash
pip install pillow reportlab matplotlib   # only for the build scripts
python scripts/make_visuals.py
python scripts/make_video.py
python scripts/snapshot.py
```
