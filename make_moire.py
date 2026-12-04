"""Generate a set of square Moire patterns as black-on-transparent PNGs.

Each pattern is a phase field p(x, y) measured in "cycles"; a line is drawn
wherever frac(p) falls inside the duty fraction. Edges are anti-aliased
analytically using the local gradient of p, so lines stay crisp at any density.

Usage:  python make_moire.py [size] [outdir] [coarseness]

coarseness scales line spacing (and divides ray/ring counts); 1 = 16 px period at 2048.
"""
import os
import sys

import numpy as np
from PIL import Image

SIZE = int(sys.argv[1]) if len(sys.argv) > 1 else 2160
OUT = sys.argv[2] if len(sys.argv) > 2 else "moire_patterns"
F = float(sys.argv[3]) if len(sys.argv) > 3 else 10.0
PERIOD = SIZE / 128 * F  # pixels per line pair for most patterns
DUTY = 0.5           # fraction of each period that is black

# Pixel coordinates centred on the square, in pixels.
c = (SIZE - 1) / 2
y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float64)
x -= c
y -= c
r = np.hypot(x, y)
theta = np.arctan2(y, x)


def stripes(p, duty=DUTY):
    """Anti-aliased coverage for the band field p (cycles)."""
    # Differences are wrapped to [-0.5, 0.5) so that whole-cycle jumps at the
    # theta branch cut (which frac() ignores) don't show up as huge gradients.
    def wrapped(d):
        return (d + 0.5) % 1.0 - 0.5
    gx = np.zeros_like(p)
    gy = np.zeros_like(p)
    dx = wrapped(np.diff(p, axis=1))
    dy = wrapped(np.diff(p, axis=0))
    gx[:, 1:-1] = (dx[:, 1:] + dx[:, :-1]) / 2
    gx[:, 0], gx[:, -1] = dx[:, 0], dx[:, -1]
    gy[1:-1] = (dy[1:] + dy[:-1]) / 2
    gy[0], gy[-1] = dy[0], dy[-1]
    w = np.clip(np.hypot(gx, gy), 1e-6, 0.5)  # cycles per pixel
    dist = np.abs(((p - duty / 2 + 0.5) % 1.0) - 0.5)  # cycles from band centre
    return np.clip((duty / 2 - dist) / w + 0.5, 0.0, 1.0)


def union(*alphas):
    return np.maximum.reduce(alphas)


def xor(a, b):
    return a + b - 2 * a * b


def dots(points_dist, radius):
    """points_dist: distance in px to nearest lattice point."""
    return np.clip(radius - points_dist + 0.5, 0.0, 1.0)


def square_lattice_dist(px, py, spacing):
    fx = (px / spacing) % 1.0 - 0.5
    fy = (py / spacing) % 1.0 - 0.5
    return np.hypot(fx, fy) * spacing


def hex_lattice_dist(px, py, spacing):
    # Two offset rectangular lattices make a hexagonal one.
    h = spacing * np.sqrt(3)
    d1 = np.hypot(((px / spacing) % 1 - 0.5) * spacing, ((py / h) % 1 - 0.5) * h)
    d2 = np.hypot((((px / spacing) + 0.5) % 1 - 0.5) * spacing,
                  (((py / h) + 0.5) % 1 - 0.5) * h)
    return np.minimum(d1, d2)


def rot(angle_deg):
    a = np.deg2rad(angle_deg)
    return x * np.cos(a) + y * np.sin(a)


P = PERIOD
patterns = {
    "01_lines_vertical":       lambda: stripes(x / P),
    "02_lines_diagonal":       lambda: stripes(rot(45) / P),
    "03_lines_fine":           lambda: stripes(x / (P * 0.5)),
    "04_concentric_circles":   lambda: stripes(r / P),
    "05_radial_lines":         lambda: stripes(theta / (2 * np.pi) * round(180 / F)),
    "06_square_grid":          lambda: union(stripes(x / P, 0.25), stripes(y / P, 0.25)),
    "07_triangle_grid":        lambda: union(*(stripes(rot(a) / P, 0.2) for a in (0, 60, 120))),
    "08_checkerboard":         lambda: xor(stripes(x / P), stripes(y / P)),
    "09_dot_grid_square":      lambda: dots(square_lattice_dist(x, y, P), P * 0.3),
    "10_dot_grid_hex":         lambda: dots(hex_lattice_dist(x, y, P), P * 0.3),
    "11_spiral_archimedean":   lambda: stripes(r / P - theta / (2 * np.pi)),
    "12_spiral_8arm":          lambda: stripes(r / P - 8 * theta / (2 * np.pi)),
    "13_spiral_log":           lambda: stripes(round(24 / F) * (np.log(r + 1) - theta) / (2 * np.pi)),
    "14_zone_plate":           lambda: stripes((r / (SIZE / 2)) ** 2 * 90 / F),
    "15_wavy_lines":           lambda: stripes((y + P * 1.5 * np.sin(x / (P * 4))) / P),
    "16_concentric_squares":   lambda: stripes(np.maximum(np.abs(x), np.abs(y)) / P),
    "17_concentric_diamonds":  lambda: stripes((np.abs(x) + np.abs(y)) / P),
    "18_hyperbolic":           lambda: stripes(x * y / (P * SIZE / 8)),
    "19_polar_grid":           lambda: union(stripes(r / P, 0.25), stripes(theta / (2 * np.pi) * round(120 / F), 0.25)),
    "20_concentric_hexagons":  lambda: stripes(np.max([np.abs(x * np.cos(a) + y * np.sin(a))
                                                       for a in np.deg2rad([0, 60, 120])], axis=0) / P),
}


def save(name, alpha):
    a8 = (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
    rgba = np.zeros((SIZE, SIZE, 4), np.uint8)
    rgba[..., 3] = a8  # RGB stays black
    Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, name + ".png"), optimize=True)
    return a8


def contact_sheet(alphas, cols=5, thumb=256):
    names = list(alphas)
    rows = -(-len(names) // cols)
    sheet = Image.new("RGB", (cols * thumb, rows * thumb), "white")
    for i, n in enumerate(names):
        a = Image.fromarray(alphas[n]).resize((thumb, thumb), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (thumb, thumb), "white")
        tile.paste((0, 0, 0), (0, 0), a)
        sheet.paste(tile.crop((4, 4, thumb - 4, thumb - 4)), ((i % cols) * thumb + 4, (i // cols) * thumb + 4))
    sheet.save(os.path.join(OUT, "_contact_sheet.png"))


def overlay_demo(a, b, angle=4, shift=(0, 0)):
    """Overlay two patterns (second rotated/shifted) to preview the moire."""
    base = Image.fromarray(a)
    top = Image.fromarray(b).rotate(angle, resample=Image.Resampling.BICUBIC, translate=shift)
    combined = np.maximum(np.asarray(base), np.asarray(top))
    img = Image.new("RGB", (SIZE, SIZE), "white")
    img.paste((0, 0, 0), (0, 0), Image.fromarray(combined))
    return img.resize((768, 768), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    alphas = {}
    for name, fn in patterns.items():
        alphas[name] = save(name, fn())
        print("wrote", name)
    contact_sheet(alphas)
    demos = [("01_lines_vertical", "01_lines_vertical", 5, (0, 0)),
             ("04_concentric_circles", "04_concentric_circles", 0, (60, 0)),
             ("05_radial_lines", "05_radial_lines", 0, (40, 30)),
             ("10_dot_grid_hex", "10_dot_grid_hex", 3, (0, 0))]
    row = Image.new("RGB", (768 * len(demos), 768), "white")
    for i, (a, b, ang, sh) in enumerate(demos):
        row.paste(overlay_demo(alphas[a], alphas[b], ang, sh), (768 * i, 0))
    row.save(os.path.join(OUT, "_overlay_examples.png"))
    print("done")
