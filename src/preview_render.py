from PIL import Image, ImageDraw, ImageFont
import math
import os


def _rgb(data, fallback=(0, 0, 0)):
    rgb = data.get("rgb")
    if isinstance(rgb, list) and len(rgb) >= 3:
        return tuple(rgb[:3])
    return fallback


def _draw_texture_pattern(img, x, y, w, h, texture_def, color, chip_bg):
    """Draw a clipped texture pattern into a rectangular region of *img*."""
    tid = texture_def["id"]
    sp = texture_def["spacing"]
    op = texture_def.get("opacity", 0.6)

    r = int(color[0] * op + chip_bg[0] * (1 - op))
    g = int(color[1] * op + chip_bg[1] * (1 - op))
    b = int(color[2] * op + chip_bg[2] * (1 - op))
    fill = (r, g, b)

    sp = max(sp, 6) * 2

    tile = Image.new("RGB", (w, h), chip_bg)
    td = ImageDraw.Draw(tile)

    if tid == "dot":
        radius = max(3, int(texture_def.get("radius", 1.5) * 2.5))
        for row in range(int(math.ceil(h / sp)) + 1):
            for col in range(int(math.ceil(w / sp)) + 1):
                cx = int(col * sp + sp / 2)
                cy = int(row * sp + sp / 2)
                td.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=fill)

    elif tid == "hatch-v":
        sw = max(1, texture_def.get("stroke_width", 1) * 2)
        for col in range(int(math.ceil(w / sp)) + 1):
            lx = int(col * sp + sp / 2)
            td.line((lx, 0, lx, h), fill=fill, width=sw)

    elif tid == "hatch-h":
        sw = max(1, texture_def.get("stroke_width", 1) * 2)
        for row in range(int(math.ceil(h / sp)) + 1):
            ly = int(row * sp + sp / 2)
            td.line((0, ly, w, ly), fill=fill, width=sw)

    elif tid == "hatch-x":
        sw = max(1, texture_def.get("stroke_width", 1) * 2)
        for col in range(int(math.ceil(w / sp)) + 1):
            lx = int(col * sp + sp / 2)
            td.line((lx, 0, lx, h), fill=fill, width=sw)
        for row in range(int(math.ceil(h / sp)) + 1):
            ly = int(row * sp + sp / 2)
            td.line((0, ly, w, ly), fill=fill, width=sw)

    elif tid == "hatch-fwd":
        sw = max(1, texture_def.get("stroke_width", 1) * 2)
        diag_range = int(math.ceil((w + h) / sp)) + 2
        for i in range(-diag_range, diag_range):
            x0 = int(i * sp)
            td.line((x0, h, x0 + h, 0), fill=fill, width=sw)

    elif tid == "hatch-bwd":
        sw = max(1, texture_def.get("stroke_width", 1) * 2)
        diag_range = int(math.ceil((w + h) / sp)) + 2
        for i in range(-diag_range, diag_range):
            x0 = int(i * sp)
            td.line((x0, 0, x0 + h, h), fill=fill, width=sw)

    img.paste(tile, (x, y))


def render_palette(data: dict, out_path: str, width: int = 2200, height: int = 2400):
    """Render a square-cornered Swiss/NASA swatch board for dark/light base layers and semantic tokens."""

    d = data["Default_Colors"]
    g_dark = d["General_UI_Colors"]
    g_light = data["Light_Mode"]["General_UI_Colors"]
    sig = d["Signal_Colors"]
    textures = data.get("Textures", {})

    canvas_bg = _rgb(g_dark["Background"], (13, 13, 12))
    panel_bg = _rgb(g_dark["Layer_01"], (21, 21, 20))
    border_rgb = _rgb(g_dark["Border"], (56, 55, 52))
    ink_rgb = _rgb(g_dark["Primary_Text"], (242, 240, 232))
    sub_rgb = _rgb(g_dark["Secondary_Text"], (166, 164, 157))
    paper_ink = _rgb(g_light["Primary_Text"], (18, 18, 16))

    img = Image.new("RGB", (width, height), canvas_bg)
    draw = ImageDraw.Draw(img)

    try:
        font_title = ImageFont.truetype("Helvetica", 52)
        font_head = ImageFont.truetype("Helvetica", 32)
        font_body = ImageFont.truetype("Helvetica", 24)
        font_small = ImageFont.truetype("Helvetica", 19)
    except Exception:
        try:
            font_title = ImageFont.truetype("arial.ttf", 52)
            font_head = ImageFont.truetype("arial.ttf", 32)
            font_body = ImageFont.truetype("arial.ttf", 24)
            font_small = ImageFont.truetype("arial.ttf", 19)
        except Exception:
            font_title = ImageFont.load_default()
            font_head = ImageFont.load_default()
            font_body = ImageFont.load_default()
            font_small = ImageFont.load_default()

    draw.text((60, 36), "Monad System — Color Palette", fill=ink_rgb, font=font_title)
    draw.text((60, 98), "Dark and light base tokens · Five signal colors · Six pattern fills", fill=sub_rgb, font=font_body)
    draw.rectangle((60, 136, 2140, 139), fill=ink_rgb)

    def draw_chip(x, y, w, h, name, token, color, text_color):
        draw.rectangle((x, y, x + w, y + h), fill=color, outline=border_rgb, width=1)
        draw.text((x + 14, y + 12), name, fill=text_color, font=font_body)
        draw.text((x + 14, y + 44), token, fill=text_color, font=font_small)

    chip_h = 84
    chip_gap = 12
    col_top = 166
    col_title_y = 186
    col_chip_start = 244

    def _col_bottom(token_count):
        chips_height = token_count * chip_h + max(0, token_count - 1) * chip_gap
        return col_chip_start + chips_height + 80

    def draw_column(title, base_x, tokens, sample_bg, text_rgb):
        col_bottom = _col_bottom(len(tokens))
        draw.rectangle((base_x, col_top, base_x + 1010, col_bottom), fill=panel_bg, outline=border_rgb, width=1)
        draw.text((base_x + 24, col_title_y), title, fill=ink_rgb, font=font_head)
        y = col_chip_start
        for entry in tokens:
            name, token_name, node = entry
            color = _rgb(node)
            lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
            chip_text = ink_rgb if lum < 138 else paper_ink
            draw_chip(base_x + 24, y, 962, chip_h, name, token_name, color, chip_text)
            y += chip_h + chip_gap

        draw.rectangle((base_x + 24, col_bottom - 66, base_x + 986, col_bottom - 14), fill=sample_bg, outline=border_rgb, width=1)
        draw.text((base_x + 36, col_bottom - 58), "Primary text sample", fill=text_rgb, font=font_small)
        draw.text((base_x + 520, col_bottom - 58), "Secondary text sample", fill=_rgb(tokens[5][2]), font=font_small)

        return col_bottom

    dark_tokens = [
        ("Background", "--strata-bg", g_dark["Background"]),
        ("Layer 01", "--strata-layer-01", g_dark["Layer_01"]),
        ("Layer 02", "--strata-layer-02", g_dark["Layer_02"]),
        ("Layer 03", "--strata-layer-03", g_dark["Layer_03"]),
        ("Primary Text", "--strata-text-primary", g_dark["Primary_Text"]),
        ("Secondary Text", "--strata-text-secondary", g_dark["Secondary_Text"]),
        ("Disabled Text", "--strata-text-disabled", g_dark["Disabled_Text"]),
        ("Border", "--strata-border", g_dark["Border"]),
        ("Border Subtle", "--strata-border-subtle", g_dark["Border_Subtle"]),
    ]

    light_tokens = [
        ("Background", "--strata-bg", g_light["Background"]),
        ("Layer 01", "--strata-layer-01", g_light["Layer_01"]),
        ("Layer 02", "--strata-layer-02", g_light["Layer_02"]),
        ("Layer 03", "--strata-layer-03", g_light["Layer_03"]),
        ("Primary Text", "--strata-text-primary", g_light["Primary_Text"]),
        ("Secondary Text", "--strata-text-secondary", g_light["Secondary_Text"]),
        ("Disabled Text", "--strata-text-disabled", g_light["Disabled_Text"]),
        ("Border", "--strata-border", g_light["Border"]),
        ("Border Subtle", "--strata-border-subtle", g_light["Border_Subtle"]),
    ]

    dark_col_bottom = draw_column("1. Dark Base Layer (Carbon)", 60, dark_tokens, _rgb(g_dark["Background"]), _rgb(g_dark["Primary_Text"]))
    light_col_bottom = draw_column("2. Light Base Layer (Warm Paper)", 1130, light_tokens, _rgb(g_light["Layer_01"]), _rgb(g_light["Primary_Text"]))
    base_section_bottom = max(dark_col_bottom, light_col_bottom)

    semantic_top = base_section_bottom + 36
    semantic_title_y = semantic_top + 22
    semantic_cards_y = semantic_top + 78

    semantic = [
        ("Information (Blue)", "--strata-info", sig["Information"]),
        ("Warn / Highlight (Amber)", "--strata-warning", sig["Warning"]),
        ("Start (Green)", "--strata-start", sig["Start"]),
        ("End (Violet)", "--strata-end", sig["End"]),
        ("Alert (NASA Red)", "--strata-error", sig["Alert"]),
        ("Disabled", "--strata-disabled", g_dark["Disabled_Text"]),
    ]

    x = 84
    y = semantic_cards_y
    w = 668
    h = 104
    gap_x = 14
    gap_y = 16
    per_row = 3

    semantic_rows = (len(semantic) + per_row - 1) // per_row
    semantic_bottom = y + semantic_rows * h + max(0, semantic_rows - 1) * gap_y + 44
    draw.rectangle((60, semantic_top, 2140, semantic_bottom), fill=panel_bg, outline=border_rgb, width=1)
    draw.text((84, semantic_title_y), "3. Signal Colors", fill=ink_rgb, font=font_head)

    for i, (name, token_name, node) in enumerate(semantic):
        color = _rgb(node)
        hex_val = (node.get("hex") or "").upper()
        lum = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
        # NASA Red always pairs with warm near-white per 1976 manual rule 1.4
        if hex_val == "#E4002B" or lum < 138:
            chip_text = ink_rgb
        else:
            chip_text = paper_ink
        cx = x + (i % per_row) * (w + gap_x)
        cy = y + (i // per_row) * (h + gap_y)
        draw_chip(cx, cy, w, h, name, f"{token_name} · {hex_val}", color, chip_text)

    # ── Textures section ──────────────────────────────────────────────────
    if textures:
        texture_top = semantic_bottom + 36
        texture_title_y = texture_top + 22
        texture_chips_y = texture_top + 78

        texture_order = ["dot", "hatch_v", "hatch_h", "hatch_x", "hatch_fwd", "hatch_bwd"]
        texture_list = [(k, textures[k]) for k in texture_order if k in textures]

        tex_w = 324
        tex_h = 136
        tex_gap_x = 14
        tex_gap_y = 18
        tex_per_row = 6

        tex_rows = (len(texture_list) + tex_per_row - 1) // tex_per_row
        texture_bottom = texture_chips_y + tex_rows * tex_h + max(0, tex_rows - 1) * tex_gap_y + 36

        if texture_bottom + 60 != img.height:
            new_height = texture_bottom + 60
            if new_height > img.height:
                new_img = Image.new("RGB", (width, new_height), canvas_bg)
                new_img.paste(img, (0, 0))
                img = new_img
            else:
                img = img.crop((0, 0, width, new_height))
            draw = ImageDraw.Draw(img)

        draw.rectangle((60, texture_top, 2140, texture_bottom), fill=panel_bg, outline=border_rgb, width=1)
        draw.text((84, texture_title_y), "4. Pattern Fills", fill=ink_rgb, font=font_head)

        for i, (key, tdef) in enumerate(texture_list):
            cx = 84 + (i % tex_per_row) * (tex_w + tex_gap_x)
            cy = texture_chips_y + (i // tex_per_row) * (tex_h + tex_gap_y)

            draw.rectangle((cx, cy, cx + tex_w, cy + tex_h), fill=canvas_bg, outline=border_rgb, width=1)
            _draw_texture_pattern(img, cx + 4, cy + 4, tex_w - 8, tex_h - 36, tdef, ink_rgb, canvas_bg)
            draw.text((cx + 12, cy + tex_h - 28), tdef["name"], fill=sub_rgb, font=font_small)

    else:
        img = img.crop((0, 0, width, semantic_bottom + 60))

    img.save(os.path.join(out_path, "rendered_palette.png"), "PNG")
