"""Turn the tower illustration into a dot-matrix (halftone) SVG, one per theme.
usage: python make_tower_dots.py tower.png out_dir
"""
import sys, os
import numpy as np
from PIL import Image

SRC = sys.argv[1]
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)

H_CSS = 720          # design height of the artwork in CSS px
SP = 6.0             # grid spacing in CSS px
R_MIN, R_MAX = 0.55, 2.55   # dot radius range (CSS px); R_MAX < SP/2 so dots never merge

def hex2rgb(h):
    h = h.lstrip("#"); return np.array([int(h[i:i+2], 16) for i in (0, 2, 4)], dtype=float)

THEMES = {   # ink ramp: low -> high
    "dark":  dict(lo="2A52B8", hi="B4D0FF", invert=False),   # light parts = big, bright dots
    "light": dict(lo="3F78E0", hi="0B2263", invert=True),    # dark parts  = big, navy dots (like ink on paper)
}

im = Image.open(SRC).convert("RGB")
a = np.array(im).astype(float)
land = a.min(axis=2) < 238                       # everything that is not the white page
ys, xs = np.where(land)
x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
im = im.crop((x0, y0, x1, y1))
land_im = Image.fromarray((land[y0:y1, x0:x1] * 255).astype(np.uint8))

h_css = H_CSS
w_css = h_css * im.width / im.height
cols, rows = int(round(w_css / SP)), int(round(h_css / SP))
cell = im.resize((cols, rows), Image.BOX)          # mean colour per cell
cov = np.array(land_im.resize((cols, rows), Image.BOX)).astype(float) / 255.0
rgb = np.array(cell).astype(float)
lum = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]) / 255.0
# the cream facade sits around 0.80 to 0.92; the windows around 0.15 to 0.30: stretch that range
t = np.clip((lum - 0.14) / (0.90 - 0.14), 0, 1) ** 1.15

for name, th in THEMES.items():
    k = 1 - t if th["invert"] else t               # k = how much "ink" a cell gets
    lo, hi = hex2rgb(th["lo"]), hex2rgb(th["hi"])
    dots = []
    for r in range(rows):
        for c in range(cols):
            if cov[r, c] < 0.5:
                continue
            rad = R_MIN + (R_MAX - R_MIN) * k[r, c]
            col = lo + (hi - lo) * k[r, c]
            dots.append((c, r, rad, col))
    w_vb, h_vb = cols * SP, rows * SP
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w_vb:.0f} {h_vb:.0f}" width="{w_vb:.0f}" height="{h_vb:.0f}" aria-hidden="true" focusable="false">']
    for c, r, rad, col in dots:
        svg.append('<circle cx="%.1f" cy="%.1f" r="%.2f" fill="#%02x%02x%02x"/>' % ((c + .5) * SP, (r + .5) * SP, rad, *[int(v) for v in col]))
    svg.append("</svg>")
    path = os.path.join(OUT, f"tower-dots-{name}.svg")
    open(path, "w").write("\n".join(svg))
    print(name, len(dots), "dots", round(os.path.getsize(path) / 1024), "KB", f"{w_vb:.0f}x{h_vb:.0f}")
