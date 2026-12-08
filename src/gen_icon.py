"""
Generate assets/icon.png — the Monad System icon.

Leibniz monad: a circle with a center point.
Rendered in warm white ink on carbon ground from colors.json.
Pure Python, no dependencies. Supersampled 4x for anti-aliasing.
"""

import json
import os
import struct
import zlib

SIZE = 512
SCALE = 4
S = SIZE * SCALE


def _hex_rgb(hex_str: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return fallback


def _load_theme_ink() -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    json_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "colors.json"))
    try:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)
        ui = data["Default_Colors"]["General_UI_Colors"]
        bg = _hex_rgb(ui["Background"]["hex"], (13, 13, 12))
        ink = _hex_rgb(ui["Primary_Text"]["hex"], (242, 240, 232))
        return bg, ink
    except Exception:
        return (13, 13, 12), (242, 240, 232)


def generate(out_path: str, size: int = SIZE) -> None:
    bg, ink = _load_theme_ink()
    s = size * SCALE
    cx = cy = s // 2
    outer_r = int(s * 0.35)
    stroke = int(s * 0.020)
    dot_r = int(s * 0.032)

    hi = []
    for y in range(s):
        row = []
        for x in range(s):
            dx, dy = x - cx, y - cy
            d = (dx * dx + dy * dy) ** 0.5
            if d <= dot_r or (outer_r - stroke / 2 <= d <= outer_r + stroke / 2):
                row.append(ink)
            else:
                row.append(bg)
        hi.append(row)

    scanlines = []
    for y in range(size):
        byte_row: list[int] = []
        for x in range(size):
            rs = gs = bs = 0
            for dy in range(SCALE):
                for dx in range(SCALE):
                    r, g, b = hi[y * SCALE + dy][x * SCALE + dx]
                    rs += r
                    gs += g
                    bs += b
            n = SCALE * SCALE
            byte_row.extend([rs // n, gs // n, bs // n])
        scanlines.append(bytes([0]) + bytes(byte_row))

    raw = zlib.compress(b"".join(scanlines), 9)

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", raw)
        + chunk(b"IEND", b"")
    )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(png)


def main(root_dir: str | None = None) -> int:
    root = root_dir if root_dir is not None else os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
    targets = [
        (os.path.join(root, "assets", "icon.png"), 512),
        (os.path.join(root, "assets", "icon_128.png"), 128),
        (os.path.join(root, "build", "themes", "vscode", "icon.png"), 128),
    ]
    for target_path, target_size in targets:
        generate(target_path, size=target_size)
        print(f"Icon saved ({target_size}x{target_size}) -> {target_path}")
    return 0


if __name__ == "__main__":  # pragma: no cover — CLI entrypoint; behavior tested via main()
    raise SystemExit(main())
