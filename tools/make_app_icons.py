"""Draws the app icons: the pixel-art "D" note with the retro rainbow glitch, one set per colour scheme.

The capital D's straight bar is the note stem, the note head hangs at its foot. Two rows of the D slip to the left
and six rainbow stripes streak out of its bowl. The note takes the scheme's dark accent, the tile its dark card
colour; the rainbow is the same in every scheme. The server sends the set of the scheme the admins chose (app.py).
The header logo in web/index.html is the same drawing as inline SVG (animated there).

    python3 tools/make_app_icons.py    # writes web/icons/<scheme>/… (needs Pillow, only for this script)
"""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent / "web" / "icons"
N = 20  # pixel grid of the tile

# capital D = note stem + note head, in grid coordinates; "+" = highlight on the note head
D = """
....................
....................
....................
......#######.......
......########......
......##....###.....
......##.....###....
......##......##....
......##......##....
......##......##....
......##......##....
......##.....###....
......##....###.....
...+####.######.....
..######.#####......
...####.............
....##..............
"""
SLICE = (8, 9)  # these rows slip 2 pixels to the left
SHIFT = -2
RAINBOW = ["#e23d3d", "#f08a24", "#f5c518", "#4cb04a", "#2f8fd8", "#8a4fd0"]  # top to bottom, rows 4–9
STRIPE = 3
# scheme: (tile = dark card colour, note = dark accent) – same values as PALETTES in web/index.html
SCHEMES = {
    "amber": ("#1c1c1f", "#f59e0b"),
    "ember": ("#1f1714", "#ff7a59"),
    "forest": ("#16201a", "#6fcf97"),
    "night": ("#1a1a28", "#a996ff"),
    "lagoon": ("#152022", "#3fd3c2"),
    "parchment": ("#221b14", "#e8899a"),
}


def mix(a, b, t):
    x = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    y = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def pixels(note):
    """{(x, y): colour} of the glitched note, centred on the grid."""
    out = {}
    for y, row in enumerate(D.strip("\n").split("\n")):
        dx = SHIFT if y in SLICE else 0
        for x, ch in enumerate(row):
            if ch != ".":
                out[(x + dx, y)] = mix(note, "#ffffff", 0.6) if ch == "+" else note
    for i, y in enumerate(range(4, 10)):
        right = max(x for (x, yy) in out if yy == y)
        for k in range(1, STRIPE + 1):
            out[(right + k, y)] = RAINBOW[i]
    for y in SLICE:  # red sliver where the slipped rows begin
        out[(min(x for (x, yy) in out if yy == y) - 1, y)] = RAINBOW[0]
    xs = [x for x, _ in out]
    ys = [y for _, y in out]
    ox = (N - (max(xs) - min(xs) + 1)) // 2 - min(xs)
    oy = (N - (max(ys) - min(ys) + 1)) // 2 - min(ys)
    return {(x + ox, y + oy): c for (x, y), c in out.items()}


def tile_cells(stepped=True):
    cells = {(x, y) for y in range(N) for x in range(N)}
    if stepped:  # pixel-rounded corners
        for cx, cy in ((0, 0), (N - 1, 0), (0, N - 1), (N - 1, N - 1)):
            sx, sy = (1 if cx == 0 else -1), (1 if cy == 0 else -1)
            for dx, dy in ((0, 0), (1, 0), (0, 1)):
                cells.discard((cx + sx * dx, cy + sy * dy))
    return cells


def runs(cells):
    """Horizontal runs as SVG path data (one rect per run)."""
    rows, d = {}, []
    for x, y in cells:
        rows.setdefault(y, []).append(x)
    for y, xs in sorted(rows.items()):
        xs.sort()
        start = prev = xs[0]
        for x in xs[1:] + [None]:
            if x is not None and x == prev + 1:
                prev = x
                continue
            d.append(f"M{start} {y}h{prev - start + 1}v1h-{prev - start + 1}z")
            if x is not None:
                start = prev = x
    return "".join(d)


def svg(tile, note):
    by = {}
    for k, c in pixels(note).items():
        by.setdefault(c, []).append(k)
    paths = "".join(f'<path fill="{c}" d="{runs(cells)}"/>' for c, cells in by.items())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {N} {N}" shape-rendering="crispEdges">'
            f'<path fill="{tile}" d="{runs(tile_cells())}"/>{paths}</svg>\n')


def png(size, tile, note, scale, stepped=True, full=False):
    """Pixels scaled by a whole number (crisp), centred; full=True fills the whole square with the tile colour."""
    rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    small = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    for k in tile_cells(stepped):
        small.putpixel(k, rgb(tile))
    for k, c in pixels(note).items():
        small.putpixel(k, rgb(c))
    big = small.resize((N * scale, N * scale), Image.NEAREST)
    im = Image.new("RGBA", (size, size), rgb(tile) if full else (0, 0, 0, 0))
    off = (size - N * scale) // 2
    im.alpha_composite(big, (off, off))
    return im


def main():
    for name, (tile, note) in SCHEMES.items():
        d = ROOT / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "icon.svg").write_text(svg(tile, note))
        png(192, tile, note, 9).save(d / "icon-192.png", optimize=True)
        png(512, tile, note, 25).save(d / "icon-512.png", optimize=True)
        # maskable: the launcher cuts its own shape, the drawing stays inside the inner 80 % (safe zone)
        png(512, tile, note, 18, stepped=False, full=True).save(d / "icon-maskable-512.png", optimize=True)
        png(180, tile, note, 9, stepped=False, full=True).convert("RGB").save(d / "apple-touch-icon.png", optimize=True)
        print("web/icons/" + name)


if __name__ == "__main__":
    main()
