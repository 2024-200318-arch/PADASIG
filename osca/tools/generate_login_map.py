#!/usr/bin/env python3
"""Generate light and dark dot-matrix SVGs from the Pasig barangay map.

The decoder intentionally uses only Python's standard library so this build tool
does not add a runtime dependency to the Django project.
"""

from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def paeth(a: int, b: int, c: int) -> int:
    estimate = a + b - c
    distances = (abs(estimate - a), abs(estimate - b), abs(estimate - c))
    return (a, b, c)[distances.index(min(distances))]


def read_rgb_png(path: Path) -> tuple[int, int, list[list[tuple[int, int, int]]]]:
    data = path.read_bytes()
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError(f"{path} is not a PNG file")

    offset = len(PNG_SIGNATURE)
    compressed = bytearray()
    width = height = colour_type = bit_depth = interlace = None
    while offset < len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        chunk = data[offset + 8 : offset + 8 + length]
        offset += 12 + length
        if chunk_type == b"IHDR":
            width, height, bit_depth, colour_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif chunk_type == b"IDAT":
            compressed.extend(chunk)
        elif chunk_type == b"IEND":
            break

    if bit_depth != 8 or colour_type not in (2, 6) or interlace != 0:
        raise ValueError("Expected a non-interlaced 8-bit RGB or RGBA PNG")

    channels = 3 if colour_type == 2 else 4
    stride = width * channels
    raw = zlib.decompress(bytes(compressed))
    rows: list[list[tuple[int, int, int]]] = []
    previous = bytearray(stride)
    cursor = 0
    for _ in range(height):
        filter_type = raw[cursor]
        cursor += 1
        scanline = bytearray(raw[cursor : cursor + stride])
        cursor += stride
        restored = bytearray(stride)
        for index, value in enumerate(scanline):
            left = restored[index - channels] if index >= channels else 0
            above = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 0:
                predictor = 0
            elif filter_type == 1:
                predictor = left
            elif filter_type == 2:
                predictor = above
            elif filter_type == 3:
                predictor = (left + above) // 2
            elif filter_type == 4:
                predictor = paeth(left, above, upper_left)
            else:
                raise ValueError(f"Unsupported PNG filter {filter_type}")
            restored[index] = (value + predictor) & 0xFF
        pixels = []
        for x in range(width):
            start = x * channels
            pixels.append(tuple(restored[start : start + 3]))
        rows.append(pixels)
        previous = restored
    return width, height, rows


def mix_with_white(channel: int, amount: float) -> int:
    return round(channel + (255 - channel) * amount)


def edge_opacity(x: float, y: float, width: int, height: int) -> float:
    # Elliptical falloff keeps the geographic silhouette readable while fading
    # naturally in every direction and more strongly near the bottom.
    dx = (x - width * 0.5) / (width * 0.58)
    dy = (y - height * 0.40) / (height * 0.66)
    radial = max(0.0, 1.0 - (dx * dx + dy * dy)) ** 0.72
    bottom = 1.0
    if y > height * 0.67:
        bottom = max(0.0, 1.0 - ((y / height - 0.67) / 0.33) ** 1.45)
    return radial * bottom


def build_svg(
    width: int,
    height: int,
    rows: list[list[tuple[int, int, int]]],
    *,
    dark: bool,
    grid: int = 10,
    radius: int = 2,
) -> str:
    circles: list[str] = []
    for top in range(0, height, grid):
        for left in range(0, width, grid):
            cell = [
                rows[y][x]
                for y in range(top, min(top + grid, height))
                for x in range(left, min(left + grid, width))
            ]
            # The source has an off-white background; only map-coloured pixels
            # participate in coverage and mean-colour calculations.
            coloured = [pixel for pixel in cell if min(pixel) < 225 and max(pixel) - min(pixel) > 18]
            if len(coloured) / len(cell) < 0.45:
                continue
            red = round(sum(pixel[0] for pixel in coloured) / len(coloured))
            green = round(sum(pixel[1] for pixel in coloured) / len(coloured))
            blue = round(sum(pixel[2] for pixel in coloured) / len(coloured))
            if dark:
                red, green, blue = (mix_with_white(value, 0.28) for value in (red, green, blue))
            cx = min(left + grid / 2, width)
            cy = min(top + grid / 2, height)
            opacity = edge_opacity(cx, cy, width, height)
            if opacity < 0.035:
                continue
            colour = f"#{red:02x}{green:02x}{blue:02x}"
            circles.append(
                f'<circle cx="{cx:g}" cy="{cy:g}" r="{radius}" fill="{colour}" fill-opacity="{opacity:.3f}"/>'
            )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="Decorative Pasig barangay map">\n'
        + "\n".join(circles)
        + "\n</svg>\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("light_output", type=Path)
    parser.add_argument("dark_output", type=Path)
    args = parser.parse_args()
    width, height, rows = read_rgb_png(args.source)
    args.light_output.write_text(build_svg(width, height, rows, dark=False), encoding="utf-8")
    args.dark_output.write_text(build_svg(width, height, rows, dark=True), encoding="utf-8")


if __name__ == "__main__":
    main()
