"""Generate wallpapers, home-screen icons and splash screens in web/ (stdlib only; uses macOS sips for JPEG).

Run from the repository root:  python3 tools/make_assets.py
"""
import math
import os
import shutil
import struct
import subprocess
import zlib

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web')
SPLASH_BG = (12, 10, 30)

# Each wallpaper: a sky gradient plus wave layers from back to front.
# Layer: (base height 0-1, [(amplitude, frequency, phase)...], top colour, bottom colour)
WALLPAPERS = {
    'dusk': ((18, 14, 52), (64, 30, 104), [
        (0.30, [(0.06, 0.8, 0.10), (0.025, 2.1, 0.70)], (112, 52, 158), (52, 24, 98)),
        (0.48, [(0.07, 0.6, 0.55), (0.020, 1.7, 0.20)], (206, 70, 132), (110, 34, 104)),
        (0.64, [(0.06, 0.9, 0.30), (0.030, 1.9, 0.90)], (250, 138, 92), (186, 64, 100)),
        (0.80, [(0.05, 0.7, 0.80), (0.020, 2.3, 0.40)], (52, 24, 84), (16, 10, 38)),
    ]),
    'ocean': ((6, 20, 46), (14, 52, 96), [
        (0.32, [(0.06, 0.7, 0.20), (0.020, 2.0, 0.60)], (24, 92, 160), (12, 48, 104)),
        (0.50, [(0.07, 0.5, 0.65), (0.025, 1.6, 0.10)], (30, 150, 196), (14, 84, 140)),
        (0.66, [(0.05, 0.9, 0.40), (0.030, 2.2, 0.80)], (90, 214, 220), (24, 130, 168)),
        (0.82, [(0.05, 0.6, 0.90), (0.020, 2.4, 0.30)], (10, 40, 78), (4, 16, 36)),
    ]),
    'forest': ((8, 24, 22), (20, 60, 52), [
        (0.30, [(0.05, 0.8, 0.35), (0.020, 2.2, 0.10)], (30, 100, 84), (16, 58, 52)),
        (0.48, [(0.07, 0.6, 0.80), (0.020, 1.5, 0.50)], (52, 156, 110), (24, 92, 74)),
        (0.65, [(0.06, 0.8, 0.15), (0.030, 2.0, 0.65)], (164, 214, 120), (52, 140, 92)),
        (0.81, [(0.05, 0.7, 0.55), (0.020, 2.5, 0.85)], (14, 46, 40), (6, 20, 18)),
    ]),
    'graphite': ((14, 15, 18), (34, 36, 42), [
        (0.32, [(0.05, 0.7, 0.25), (0.020, 2.1, 0.75)], (58, 62, 72), (34, 36, 42)),
        (0.50, [(0.06, 0.5, 0.70), (0.020, 1.8, 0.30)], (88, 94, 108), (50, 54, 62)),
        (0.66, [(0.05, 0.9, 0.45), (0.025, 2.2, 0.95)], (128, 136, 152), (70, 76, 88)),
        (0.82, [(0.05, 0.6, 0.10), (0.020, 2.4, 0.60)], (24, 26, 30), (10, 10, 12)),
    ]),
}


def write_png(path, width, height, rows):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)

    raw = b''.join(b'\x00' + bytes(row) for row in rows)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 9)))
        f.write(chunk(b'IEND', b''))


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def render_wallpaper(spec, width, height):
    sky_top, sky_bottom, layers = spec
    soft = 1.5 / height  # anti-aliased wave edges
    # Wave heights only depend on x, so compute them once per column.
    edges = [[base + sum(a * math.sin(2 * math.pi * (f * x / width + p)) for a, f, p in waves)
              for x in range(width)] for base, waves, _, _ in layers]
    rows = []
    for y in range(height):
        v = y / height
        row = bytearray(width * 3)
        sky = mix(sky_top, sky_bottom, v)
        for x in range(width):
            c = sky
            for i, (_, _, top, bottom) in enumerate(layers):
                edge = edges[i][x]
                if v < edge - soft:
                    continue
                t = (v - edge) / max(1.0 - edge, 0.01)
                lc = mix(top, bottom, min(max(t, 0.0), 1.0))
                glow = 1.0 + 0.18 * math.exp(-(v - edge) / 0.025) if v > edge else 1.18  # rim light
                lc = (lc[0] * glow, lc[1] * glow, lc[2] * glow)
                a = min(1.0, (v - edge + soft) / (2 * soft))
                c = mix(c, lc, a)
            j = x * 3
            row[j] = min(255, int(c[0]))
            row[j + 1] = min(255, int(c[1]))
            row[j + 2] = min(255, int(c[2]))
        rows.append(row)
    return rows


def box_blur(rows, width, height, radius):
    """One horizontal + vertical box blur pass on RGB rows."""
    def blur_line(values, n):
        out = []
        for i in range(n):
            lo, hi = max(0, i - radius), min(n, i + radius + 1)
            out.append(sum(values[lo:hi]) / (hi - lo))
        return out

    chans = [[[row[x * 3 + c] for x in range(width)] for row in rows] for c in range(3)]
    for c in range(3):
        chans[c] = [blur_line(line, width) for line in chans[c]]
        cols = [blur_line([chans[c][y][x] for y in range(height)], height) for x in range(width)]
        chans[c] = [[cols[x][y] for x in range(width)] for y in range(height)]
    return [bytearray(int(chans[c][y][x]) for x in range(width) for c in range(3)) for y in range(height)]


def rounded_rect(rows, x0, y0, size, radius, color, alpha=1.0):
    for dy in range(size):
        # Inset each row near the top and bottom edges to round the corners.
        edge = min(dy, size - 1 - dy)
        inset = 0
        if edge < radius:
            offset = radius - edge - 0.5
            inset = int(round(radius - (radius * radius - offset * offset) ** 0.5))
        row = rows[y0 + dy]
        for x in range(x0 + inset, x0 + size - inset):
            for c in range(3):
                row[x * 3 + c] = int(row[x * 3 + c] * (1 - alpha) + color[c] * alpha)


def logo(rows, cx, cy, size):
    """A 2x2 grid of frosted tiles: the deck."""
    gap = max(1, size // 10)
    tile = (size - gap) // 2
    radius = max(1, tile // 4)
    left, top = cx - size // 2, cy - size // 2
    for i, alpha in enumerate((0.92, 0.55, 0.55, 0.30)):
        rounded_rect(rows, left + (i % 2) * (tile + gap), top + (i // 2) * (tile + gap),
                     tile, radius, (255, 255, 255), alpha)


def to_jpeg(png, jpg):
    if shutil.which('sips'):
        subprocess.run(['sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '85', png, '--out', jpg],
                       check=True, capture_output=True)
        os.remove(png)
    else:
        os.replace(png, jpg)  # browsers sniff the PNG anyway


def main():
    wall_dir = os.path.join(WEB, 'wallpapers')
    icon_dir = os.path.join(WEB, 'icons')
    os.makedirs(wall_dir, exist_ok=True)
    os.makedirs(icon_dir, exist_ok=True)

    for name, spec in WALLPAPERS.items():
        size = 768
        png = os.path.join(wall_dir, name + '.png')
        write_png(png, size, size, render_wallpaper(spec, size, size))
        to_jpeg(png, os.path.join(wall_dir, name + '.jpg'))
        # Tiny pre-blurred copy: the browser's smooth upscaling finishes the frosted-glass blur.
        small = 96
        write_png(os.path.join(wall_dir, name + '-blur.png'), small, small,
                  box_blur(box_blur(render_wallpaper(spec, small, small), small, small, 3), small, small, 3))
        print('wallpaper', name)

    for size in (76, 152, 180):
        rows = render_wallpaper(WALLPAPERS['dusk'], size, size)
        logo(rows, size // 2, size // 2, int(size * 0.56))
        write_png(os.path.join(icon_dir, 'icon-%d.png' % size), size, size, rows)

    # iOS 9 iPad startup images; the landscape ones are stored rotated (portrait-shaped).
    for width, height in ((768, 1004), (1536, 2008), (748, 1024), (1496, 2048)):
        rows = [bytearray(bytes(SPLASH_BG) * width) for _ in range(height)]
        logo(rows, width // 2, height // 2, width // 5)
        write_png(os.path.join(icon_dir, 'splash-%dx%d.png' % (width, height)), width, height, rows)
    print('Wrote assets to', WEB)


if __name__ == '__main__':
    main()
