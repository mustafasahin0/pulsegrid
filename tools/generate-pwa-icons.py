#!/usr/bin/env python3
"""Generate PulseGrid PWA icons deterministically, stdlib only.

Draws the brand mark — an emerald pulse polyline on the zinc-950 app
shell colour — into PNG files under ``frontend/public/icons/``:

* ``icon-192.png`` / ``icon-512.png`` — ``purpose: any`` icons with a
  subtle inset zinc-800 rounded-square panel behind the mark.
* ``icon-maskable-512.png`` — full-bleed background, mark kept inside
  the central 80% safe zone (no panel, so launcher masks clip cleanly).
* ``apple-touch-icon-180.png`` — 180x180, full-bleed, mark inside the
  safe zone (iOS applies its own corner rounding).
* ``favicon-32.png`` — 32x32 favicon variant.

Only ``zlib`` + ``struct`` are used (hand-rolled PNG encoder), so the
output is byte-stable across machines and needs no new dependency.
Re-running this script overwrites the icons with identical bytes
(no timestamps or ancillary metadata chunks are written).

Run from anywhere: ``python3 tools/generate-pwa-icons.py``
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

# Brand palette: zinc-950 shell + emerald-500 accent (see
# frontend/src/app/globals.css / dashboard shell).
BG = (0x09, 0x09, 0x0B)  # zinc-950 (#09090b)
PANEL = (0x1F, 0x1F, 0x23)  # zinc-800 (#27272a) softened for the panel
ACCENT = (0x10, 0xB9, 0x81)  # emerald-500 (#10b981)

# Pulse polyline in normalised coordinates (x, y), y growing downward.
PULSE_POINTS = [
    (0.08, 0.55),
    (0.28, 0.55),
    (0.38, 0.28),
    (0.48, 0.74),
    (0.58, 0.48),
    (0.66, 0.55),
    (0.92, 0.55),
]

# Central safe zone for maskable / apple-touch icons (maskable spec:
# the central 80% circle is guaranteed unclipped by launcher masks).
SAFE_ZONE_FRACTION = 0.80


def _chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_png(path: Path, pixels: bytearray, width: int, height: int) -> None:
    """Write an 8-bit RGBA PNG, filter byte 0 per row, no timestamps."""
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(pixels[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
        + _chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


class Canvas:
    """RGBA pixel buffer with filled shapes; opaque, last-draw wins."""

    def __init__(self, width: int, height: int, colour: tuple[int, int, int]) -> None:
        self.width = width
        self.height = height
        self.pixels = bytearray()
        for _ in range(width * height):
            self.pixels.extend((*colour, 255))

    def _set(self, x: int, y: int, colour: tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = (y * self.width + x) * 4
            self.pixels[idx : idx + 3] = bytes(colour)

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, colour) -> None:
        for y in range(max(0, y0), min(self.height, y1 + 1)):
            for x in range(max(0, x0), min(self.width, x1 + 1)):
                self._set(x, y, colour)

    def fill_circle(self, cx: float, cy: float, radius: float, colour) -> None:
        r2 = radius * radius
        x0 = max(0, int(cx - radius - 1))
        x1 = min(self.width - 1, int(cx + radius + 1))
        y0 = max(0, int(cy - radius - 1))
        y1 = min(self.height - 1, int(cy + radius + 1))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= r2:
                    self._set(x, y, colour)

    def fill_rounded_rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        radius: float,
        colour,
    ) -> None:
        for y in range(max(0, int(y0)), min(self.height, int(y1) + 1)):
            for x in range(max(0, int(x0)), min(self.width, int(x1) + 1)):
                px, py = x + 0.5, y + 0.5
                if x0 <= px <= x1 and y0 <= py <= y1:
                    # Distance to the nearest inner (shrunk) rect edge.
                    dx = max(x0 + radius - px, 0.0, px - (x1 - radius))
                    dy = max(y0 + radius - py, 0.0, py - (y1 - radius))
                    if dx * dx + dy * dy <= radius * radius:
                        self._set(x, y, colour)

    def thick_line(
        self, ax: float, ay: float, bx: float, by: float, width: float, colour
    ) -> None:
        """Draw a line of the given pixel width by stamping circles."""
        steps = max(1, int(max(abs(bx - ax), abs(by - ay)) * 2) + 1)
        radius = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.fill_circle(ax + (bx - ax) * t, ay + (by - ay) * t, radius, colour)


def render(size: int, *, panel: bool, safe_zone: bool) -> bytearray:
    canvas = Canvas(size, size, BG)
    if panel:
        inset = max(2, round(size * 0.06))
        radius = max(4, round(size * 0.16))
        canvas.fill_rounded_rect(
            inset, inset, size - inset, size - inset, radius, PANEL
        )
    span = SAFE_ZONE_FRACTION if safe_zone else 1.0
    origin = (1.0 - span) / 2.0
    # Stroke width scales with the icon; keep small icons legible.
    stroke = max(2.0, round(size * 0.075))
    points = [
        (
            (origin + span * nx) * size,
            (origin + span * ny) * size,
        )
        for nx, ny in PULSE_POINTS
    ]
    for (ax, ay), (bx, by) in zip(points, points[1:], strict=False):
        canvas.thick_line(ax, ay, bx, by, stroke, ACCENT)
    return canvas.pixels


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    out_dir = root / "frontend" / "public" / "icons"
    specs = [
        ("icon-192.png", 192, True, False),
        ("icon-512.png", 512, True, False),
        ("icon-maskable-512.png", 512, False, True),
        ("apple-touch-icon-180.png", 180, False, True),
        ("favicon-32.png", 32, False, False),
    ]
    for name, size, panel, safe_zone in specs:
        write_png(out_dir / name, render(size, panel=panel, safe_zone=safe_zone), size, size)
        print(f"wrote {out_dir / name} ({size}x{size})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
