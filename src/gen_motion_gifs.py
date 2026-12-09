"""
Generate animated GIF visualizations of the Monad System motion tokens.

Reads colors.json for Motion and Default_Colors definitions, produces:
  build/motion_easing_curves.gif  — 4 easing curves with animated square marker
  build/motion_durations.gif      — 4 duration bars filling at real speed

Pure Pillow implementation — no matplotlib dependency required.
Usage:  python src/gen_motion_gifs.py
"""

import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "build"

LABELS = {
    "linear": "linear",
    "ease_out": "ease-out",
    "ease_in": "ease-in",
    "ease_in_out": "ease-in-out",
}


def _hex_rgb(hex_str: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 6:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return fallback


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("JetBrainsMono-Regular.ttf", "Consolas.ttf", "consola.ttf", "Menlo.ttc", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def parse_bezier(css_val: str) -> tuple[float, float, float, float] | None:
    m = re.match(r"cubic-bezier\(\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", css_val.strip())
    if not m:
        return None
    vals = [float(v) for v in m.groups()]
    return (vals[0], vals[1], vals[2], vals[3])


def bezier_y(pts: tuple[float, float, float, float] | None, x: float) -> float:
    if pts is None:
        return x
    x1, y1, x2, y2 = pts
    t = x
    for _ in range(12):
        bx = 3 * x1 * t * (1 - t) ** 2 + 3 * x2 * t**2 * (1 - t) + t**3
        dx = 3 * x1 * (1 - t) ** 2 - 6 * x1 * t * (1 - t) + 6 * x2 * t * (1 - t) - 3 * x2 * t**2 + 3 * t**2
        if abs(dx) < 1e-10:
            break
        t -= (bx - x) / dx
        t = max(0.0, min(1.0, t))
    return 3 * y1 * t * (1 - t) ** 2 + 3 * y2 * t**2 * (1 - t) + t**3


def _ui_hex(ui: dict | None, key: str, default: str) -> str:
    entry = ui.get(key, {}) if isinstance(ui, dict) else {}
    return entry.get("hex", default) if isinstance(entry, dict) else default


def gen_easing_gif(motion: dict, ui: dict, out_path: Path) -> None:
    easings = motion.get("easings") or {}
    if not easings:
        return
    keys = list(easings.keys())
    pts_map = {k: parse_bezier((v.get("css") if isinstance(v, dict) else None) or "linear") for k, v in easings.items()}

    bg = _hex_rgb(_ui_hex(ui, "Background", "#0D0D0C"), (13, 13, 12))
    panel = _hex_rgb(_ui_hex(ui, "Layer_01", "#151514"), (21, 21, 20))
    grid = _hex_rgb(_ui_hex(ui, "Border_Subtle", "#242421"), (36, 36, 33))
    rule = _hex_rgb(_ui_hex(ui, "Border", "#383734"), (56, 55, 52))
    ink = _hex_rgb(_ui_hex(ui, "Primary_Text", "#F2F0E8"), (242, 240, 232))
    sub = _hex_rgb(_ui_hex(ui, "Secondary_Text", "#A6A49D"), (166, 164, 157))

    w, h = 880, 250
    cell_size = 164
    gap = 36
    left_x = (w - (4 * cell_size + 3 * gap)) // 2
    top_y = 48
    font = _load_font(14)

    n_move = 32
    n_hold = 10
    total = n_move + n_hold
    frames = []

    curve_samples = {}
    for k in keys:
        pts = pts_map[k]
        curve_samples[k] = [(i / 80.0, bezier_y(pts, i / 80.0)) for i in range(81)]

    for frame_idx in range(total):
        t_norm = min(frame_idx / max(1, n_move - 1), 1.0)
        im = Image.new("RGB", (w, h), bg)
        dr = ImageDraw.Draw(im)

        for i, key in enumerate(keys):
            x0 = left_x + i * (cell_size + gap)
            y0 = top_y
            dr.text((x0, y0 - 24), LABELS.get(key, key), fill=sub, font=font)
            dr.rectangle((x0, y0, x0 + cell_size, y0 + cell_size), fill=panel, outline=rule, width=1)

            for g in (1, 2, 3):
                gx = x0 + int(cell_size * g / 4)
                gy = y0 + int(cell_size * g / 4)
                dr.line((gx, y0 + 1, gx, y0 + cell_size - 1), fill=grid, width=1)
                dr.line((x0 + 1, gy, x0 + cell_size - 1, gy), fill=grid, width=1)

            # Diagonal linear reference (dashed)
            for s in range(0, cell_size, 8):
                s2 = min(cell_size, s + 4)
                dr.line((x0 + s, y0 + cell_size - s, x0 + s2, y0 + cell_size - s2), fill=rule, width=1)

            poly = [(x0 + int(px * cell_size), y0 + cell_size - int(py * cell_size)) for px, py in curve_samples[key]]
            dr.line(poly, fill=ink, width=2)

            my = bezier_y(pts_map[key], t_norm)
            mx_px = x0 + int(t_norm * cell_size)
            my_px = y0 + cell_size - int(my * cell_size)
            dr.rectangle((mx_px - 4, my_px - 4, mx_px + 4, my_px + 4), fill=ink, outline=bg, width=1)

        frames.append(im)

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=40,
        loop=0,
        optimize=True,
    )
    print(f"Saved → {out_path}")


def gen_duration_gif(motion: dict, ui: dict, out_path: Path) -> None:
    durations = motion.get("durations") or {}
    if not durations:
        return
    keys = list(durations.keys())
    ms_map = {k: int((durations[k].get("ms") if isinstance(durations[k], dict) else 0) or 0) for k in keys}
    max_ms = max(ms_map.values())

    bg = _hex_rgb(_ui_hex(ui, "Background", "#0D0D0C"), (13, 13, 12))
    track = _hex_rgb(_ui_hex(ui, "Layer_01", "#151514"), (21, 21, 20))
    rule = _hex_rgb(_ui_hex(ui, "Border", "#383734"), (56, 55, 52))
    ink = _hex_rgb(_ui_hex(ui, "Primary_Text", "#F2F0E8"), (242, 240, 232))
    sub = _hex_rgb(_ui_hex(ui, "Secondary_Text", "#A6A49D"), (166, 164, 157))
    dis = _hex_rgb(_ui_hex(ui, "Disabled_Text", "#817F78"), (129, 127, 120))

    w, h = 880, 250
    bar_x = 128
    bar_w = 620
    bar_h = 28
    row_gap = 18
    top_y = 38
    font = _load_font(14)

    fps = 25
    frame_ms = 1000.0 / fps
    n_anim = int(max_ms / frame_ms) + 2
    n_hold = 14
    total = n_anim + n_hold
    frames = []

    for frame_idx in range(total):
        elapsed = frame_idx * frame_ms
        im = Image.new("RGB", (w, h), bg)
        dr = ImageDraw.Draw(im)

        for i, key in enumerate(keys):
            y0 = top_y + i * (bar_h + row_gap)
            ms = ms_map[key]
            progress = min(elapsed / max(1, ms), 1.0)

            dr.text((32, y0 + 6), key, fill=sub, font=font)
            dr.rectangle((bar_x, y0, bar_x + bar_w, y0 + bar_h), fill=track, outline=rule, width=1)
            fill_px = int((bar_w - 2) * progress)
            if fill_px > 0:
                dr.rectangle((bar_x + 1, y0 + 1, bar_x + 1 + fill_px, y0 + bar_h - 1), fill=ink)
            dr.text((bar_x + bar_w + 18, y0 + 6), f"{ms}ms", fill=dis, font=font)

        frames.append(im)

    frames[0].save(
        out_path,
        save_all=True,
        append_images=frames[1:],
        duration=int(frame_ms),
        loop=0,
        optimize=True,
    )
    print(f"Saved → {out_path}")


def main(json_path: Path | None = None, out_dir: Path | None = None) -> int:
    src_json = Path(json_path) if json_path is not None else (REPO / "colors.json")
    target_dir = Path(out_dir) if out_dir is not None else BUILD

    with open(src_json, encoding="utf-8") as f:
        data = json.load(f)

    motion = data.get("Motion")
    if not isinstance(motion, dict) or not motion:
        print("No Motion section in colors.json, skipping GIF generation.")
        return 0

    default_colors = data.get("Default_Colors")
    ui = (default_colors.get("General_UI_Colors") if isinstance(default_colors, dict) else None) or {}
    target_dir.mkdir(parents=True, exist_ok=True)

    gen_easing_gif(motion, ui, target_dir / "motion_easing_curves.gif")
    gen_duration_gif(motion, ui, target_dir / "motion_durations.gif")
    print("Done.")
    return 0


if __name__ == "__main__":  # pragma: no cover — CLI entrypoint; behavior tested via main()
    raise SystemExit(main())
