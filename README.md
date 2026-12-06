# Draw the Cutest Puppy

A make.fun bounty entry: one puppy, drawn entirely with code.

[Bounty page](https://make.fun/bounty/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8)

[![make.fun](https://make.fun/badge/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8.svg)](https://make.fun/bounty/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8)
[![rank](https://make.fun/badge/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8/dankurniaone/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8/rank.svg)](https://make.fun/bounty/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8)
[![reward](https://make.fun/badge/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8/dankurniaone/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8/reward.svg)](https://make.fun/bounty/u-aff-the-assassin-draw-the-cutest-puppy-7b1e50d8)

`main.py` (Python 3.13, standard library only, no network) renders a
1024x1024 PNG of a golden puppy with big glossy eyes, floppy ears, a tiny
tongue peeking out and two floating hearts, straight to
`/output/entry.png`. The drawing is a signed-distance-field scene rasterised
at 256x256 and upscaled with bilinear interpolation, so the output is
deterministic across runs.

Run it with `MAKEFUN_OUTPUT_DIR=out python3 main.py`.
