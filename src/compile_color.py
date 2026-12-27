import argparse
import json
import os

from templates.beamer_template import create_beamer_demo, create_beamer_readme, create_beamer_theme
from templates.c_sharp_template import create_csharp_template
from templates.cpp_template import (
    create_cpp_keywords,
    create_cpp_library_properties,
    create_cpp_motion_header,
    create_cpp_palette_header,
    create_cpp_umbrella_header,
)
from templates.css_template import create_css_template, create_monad_system
from templates.drawio_template import (
    create_drawio_example_diagram,
    create_drawio_readme,
    create_drawio_styles_json,
    create_drawio_stylesheet,
)
from templates.ghostty_template import (
    create_ghostty_dark_theme,
    create_ghostty_light_theme,
)
from templates.js_template import create_js_template
from templates.motion_template import (
    create_motion_csharp,
    create_motion_css_reduced,
    create_motion_css_tokens,
    create_motion_js,
    create_motion_python,
    create_motion_swiftui,
)
from templates.python_template import create_python_template
from templates.streamlit_template import (
    create_streamlit_config,
    create_streamlit_config_light,
    create_streamlit_helper,
    create_streamlit_readme,
)
from templates.sublime_template import (
    build_sublime_palette,
    create_sublime_color_scheme,
    create_sublime_readme,
    create_sublime_texture_png,
    create_sublime_ui_theme,
)
from templates.swiftui_template import create_swiftui_strata
from templates.texture_template import (
    create_texture_csharp,
    create_texture_css_fragment,
    create_texture_python,
    create_texture_swiftui,
)
from templates.vscode_template import (
    build_dark_palette as vsc_dark_palette,
)
from templates.vscode_template import (
    build_light_palette as vsc_light_palette,
)
from templates.vscode_template import (
    create_vscode_dark_theme,
    create_vscode_license,
    create_vscode_light_theme,
    create_vscode_package_json,
    create_vscode_readme,
)
from templates.xcode_template import (
    create_xcode_dark_theme,
    create_xcode_light_theme,
)
from version_check import load_local_manifest, load_local_version


def load_json(json_path):
    with open(json_path, encoding="utf-8") as file:
        data = json.load(file)
    return data


# ─── Color math helpers ───────────────────────────────────────────────────────


def _darken(hex_color, factor=0.85):
    """Multiply each RGB channel by factor to darken or brighten. Clamped 0-255."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = min(255, max(0, int(r * factor)))
    g = min(255, max(0, int(g * factor)))
    b = min(255, max(0, int(b * factor)))
    return f"#{r:02X}{g:02X}{b:02X}"


def _blend(hex_fg, hex_bg, fg_opacity=0.3):
    """
    Blend hex_fg over hex_bg at fg_opacity — returns a solid 6-digit hex.
    Replaces alpha-suffix colors (#RRGGBBAA) for environments that don't
    support transparency in color values (e.g. Ghostty selection-background).
    """
    fh = hex_fg.lstrip("#")
    bh = hex_bg.lstrip("#")
    fr, fg, fb = int(fh[0:2], 16), int(fh[2:4], 16), int(fh[4:6], 16)
    br, bg_, bb = int(bh[0:2], 16), int(bh[2:4], 16), int(bh[4:6], 16)
    r = min(255, max(0, round(fr * fg_opacity + br * (1 - fg_opacity))))
    g = min(255, max(0, round(fg * fg_opacity + bg_ * (1 - fg_opacity))))
    b = min(255, max(0, round(fb * fg_opacity + bb * (1 - fg_opacity))))
    return f"#{r:02X}{g:02X}{b:02X}"


def _shift_bg(hex_color, amount=30):
    """Add amount to each channel to derive a lighter dark-mode surface."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = min(255, max(0, r + amount))
    g = min(255, max(0, g + amount))
    b = min(255, max(0, b + amount))
    return f"#{r:02X}{g:02X}{b:02X}"


def _rgba_alpha(color_value, default=0.5):
    """Extract alpha from rgba(r,g,b,a) strings; return default for other formats."""
    if not isinstance(color_value, str):
        return default
    value = color_value.strip().lower()
    if not value.startswith("rgba(") or not value.endswith(")"):
        return default
    parts = value[5:-1].split(",")
    if len(parts) != 4:
        return default
    try:
        alpha = float(parts[3].strip())
    except ValueError:
        return default
    return max(0.0, min(1.0, alpha))


def prepare_templates(json_data):
    d = json_data.get("Default_Colors", {})
    dm = d.get("General_UI_Colors", {})
    sig = d.get("Signal_Colors", {})
    light_root = json_data.get("Light_Mode", {})
    lm = light_root.get("General_UI_Colors", {})
    lm_sig = light_root.get("Signal_Text_Colors", {})
    textures = json_data.get("Textures", {})
    motion = json_data.get("Motion", None)

    # Dark theme ground, ink, and structural rules from Default_Colors
    background_color = dm.get("Background", {}).get("hex", "#0D0D0C")
    primary_text_color = dm.get("Primary_Text", {}).get("hex", "#F2F0E8")
    secondary_text_color = dm.get("Secondary_Text", {}).get("hex", "#A6A49D")
    layer01_dark = dm.get("Layer_01", {}).get("hex", _shift_bg(background_color, 18))
    layer02_dark = dm.get("Layer_02", {}).get("hex", _shift_bg(background_color, 26))
    layer03_dark = dm.get("Layer_03", {}).get("hex", _shift_bg(background_color, 33))
    disabled_color = dm.get("Disabled_Text", {}).get("hex", "#817F78")
    text_disabled_dark = disabled_color
    border_dark = dm.get("Border", {}).get("hex", _shift_bg(background_color, 49))
    border_subtle_dark = dm.get("Border_Subtle", {}).get("hex", _shift_bg(background_color, 24))
    overlay_dark = dm.get("Overlay", {}).get("hex", "rgba(0,0,0,0.72)")

    # Five canonical agnostic signals from Default_Colors.Signal_Colors
    info_color = sig.get("Information", {}).get("hex", "#3586E8")
    warning_color = sig.get("Warning", {}).get("hex", "#E0A419")
    start_color = sig.get("Start", {}).get("hex", "#2FA35E")
    end_color = sig.get("End", {}).get("hex", "#9B6BE0")
    alert_color = sig.get("Alert", {}).get("hex", "#E4002B")
    error_text_dark = sig.get("Alert_Text_Dark", {}).get("hex", "#FF5263")
    highlight_color = warning_color

    # Light theme values from Light_Mode
    bg_light = lm.get("Background", {}).get("hex", "#F4F2EC")
    layer01_light = lm.get("Layer_01", {}).get("hex", "#FAF9F5")
    layer02_light = lm.get("Layer_02", {}).get("hex", "#EAE7DF")
    layer03_light = lm.get("Layer_03", {}).get("hex", "#DDD9CE")
    text_primary_light = lm.get("Primary_Text", {}).get("hex", "#121210")
    text_secondary_light = lm.get("Secondary_Text", {}).get("hex", "#5A5A56")
    text_disabled_light = lm.get("Disabled_Text", {}).get("hex", "#706E68")
    border_light = lm.get("Border", {}).get("hex", "#B8B4A8")
    border_subtle_light = lm.get("Border_Subtle", {}).get("hex", _shift_bg(border_light, 26))
    overlay_light = lm.get("Overlay", {}).get("hex", "rgba(18,18,16,0.32)")
    overlay_dark_alpha = _rgba_alpha(overlay_dark, default=0.72)
    overlay_light_alpha = _rgba_alpha(overlay_light, default=0.32)

    # Light-mode contrast-verified signal inks (fall back to darkened base signals)
    info_text_light = lm_sig.get("Information_Text", {}).get("hex", _darken(info_color, 0.65))
    warning_text_light = lm_sig.get("Warning_Text", {}).get("hex", _darken(warning_color, 0.55))
    start_text_light = lm_sig.get("Start_Text", {}).get("hex", _darken(start_color, 0.60))
    end_text_light = lm_sig.get("End_Text", {}).get("hex", _darken(end_color, 0.65))
    error_text_light = lm_sig.get("Alert_Text", {}).get("hex", _darken(alert_color, 0.85))
    interactive_text_light = info_text_light
    success_text_light = start_text_light

    # ── Derived interactive hover/active shades ───────────────────────────────
    ia_hover = _darken(info_color, 0.85)
    ia_active = _darken(info_color, 0.75)

    # --- Build: raw tokens CSS (ColorPalette.css) ---
    css_tokens = create_css_template(
        background_color=background_color,
        layer01_color=layer01_dark,
        layer02_color=layer02_dark,
        layer03_color=layer03_dark,
        primary_text_color=primary_text_color,
        secondary_text_color=secondary_text_color,
        disabled_color=disabled_color,
        border_color=border_dark,
        border_subtle_color=border_subtle_dark,
        information_color=info_color,
        warning_color=warning_color,
        highlight_color=highlight_color,
        start_color=start_color,
        end_color=end_color,
        alert_color=alert_color,
    )

    # --- Build: Texture CSS fragment (injected into monad.css) ---
    texture_css = create_texture_css_fragment(textures) if textures else ""

    # --- Build: Motion CSS tokens (injected into monad.css :root) ---
    motion_css = create_motion_css_tokens(motion)
    motion_reduced = create_motion_css_reduced() if motion else ""

    # --- Build: Monad System CSS (monad.css) ---
    css_library = create_monad_system(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        overlay_dark=overlay_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        overlay_light=overlay_light,
        interactive=info_color,
        interactive_hover=ia_hover,
        interactive_active=ia_active,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        start=start_color,
        end=end_color,
        error_text_dark=error_text_dark,
        interactive_text_light=interactive_text_light,
        info_text_light=info_text_light,
        success_text_light=success_text_light,
        warning_text_light=warning_text_light,
        start_text_light=start_text_light,
        end_text_light=end_text_light,
        error_text_light=error_text_light,
        highlight=highlight_color,
        disabled=disabled_color,
        texture_css_fragment=texture_css,
        motion_css_tokens=motion_css,
        motion_css_reduced=motion_reduced,
    )

    # --- Build: C# (dark theme) ---
    csharp_dark = create_csharp_template(
        background_color=background_color,
        primary_text_color=primary_text_color,
        secondary_text_color=secondary_text_color,
        disabled_color=disabled_color,
        border_color=border_dark,
        border_subtle_color=border_subtle_dark,
        layer01_color=layer01_dark,
        layer02_color=layer02_dark,
        layer03_color=layer03_dark,
        information_color=info_color,
        warning_color=warning_color,
        highlight_color=highlight_color,
        start_color=start_color,
        end_color=end_color,
        alert_color=alert_color,
    )

    # --- Build: C# (light theme) ---
    csharp_light = create_csharp_template(
        background_color=bg_light,
        primary_text_color=text_primary_light,
        secondary_text_color=text_secondary_light,
        disabled_color=text_disabled_light,
        border_color=border_light,
        border_subtle_color=border_subtle_light,
        layer01_color=layer01_light,
        layer02_color=layer02_light,
        layer03_color=layer03_light,
        information_color=info_color,
        warning_color=warning_color,
        highlight_color=highlight_color,
        start_color=start_color,
        end_color=end_color,
        alert_color=alert_color,
        class_name="ColorPaletteLight",
    )

    # --- Build: Python seaborn/matplotlib helpers ---
    python_code = create_python_template(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        interactive=info_color,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        start=start_color,
        end=end_color,
        highlight=highlight_color,
        disabled=disabled_color,
        interactive_text_light=interactive_text_light,
        info_text_light=info_text_light,
        success_text_light=success_text_light,
        warning_text_light=warning_text_light,
        start_text_light=start_text_light,
        end_text_light=end_text_light,
        error_text_light=error_text_light,
    )

    motion_js = create_motion_js(motion)
    js_code = create_js_template(motion_js=motion_js)

    # ── Derived dark surface layers (or explicit overrides) ───────────────────
    activity_bar_dark = _shift_bg(background_color, -5) if background_color != "#121212" else "#0d0d0d"

    # ── VS Code themes ────────────────────────────────────────────────────────
    dark_pal = vsc_dark_palette(
        bg=background_color,
        text_primary=primary_text_color,
        text_secondary=secondary_text_color,
        text_disabled=text_disabled_dark,
        border=border_dark,
        border_subtle=border_subtle_dark,
        interactive=info_color,
        interactive_hover=ia_hover,
        interactive_active=ia_active,
        info=info_color,
        success=start_color,
        warning=warning_color,
        error=alert_color,
        highlight=highlight_color,
        start=start_color,
        end=end_color,
        layer01=layer01_dark,
        layer02=layer02_dark,
        layer03=layer03_dark,
        activity_bar_bg=activity_bar_dark,
    )

    ia_light_hover = _darken(interactive_text_light, 0.85)
    ia_light_active = _darken(interactive_text_light, 0.72)

    light_pal = vsc_light_palette(
        bg=bg_light,
        layer01=layer01_light,
        layer02=layer02_light,
        layer03=layer03_light,
        text_primary=text_primary_light,
        text_secondary=text_secondary_light,
        text_disabled=text_disabled_light,
        border=border_light,
        border_subtle=border_subtle_light,
        # Light theme reads contrast-verified Signal_Text_Colors from colors.json
        interactive=interactive_text_light,
        interactive_hover=ia_light_hover,
        interactive_active=ia_light_active,
        info=info_text_light,
        success=success_text_light,
        warning=warning_text_light,
        error=error_text_light,
        highlight=warning_text_light,
        start=start_text_light,
        end=end_text_light,
        vivid_interactive=info_color,
        vivid_info=info_color,
        vivid_success=start_color,
        vivid_warning=warning_color,
        vivid_error=alert_color,
        vivid_end=end_color,
    )

    monad_version = load_local_version()
    version_manifest = json.dumps(load_local_manifest(), indent=2) + "\n"

    vscode_dark = create_vscode_dark_theme(palette=dark_pal)
    vscode_light = create_vscode_light_theme(palette=light_pal)
    vscode_pkg = create_vscode_package_json(version=monad_version)
    vscode_readme = create_vscode_readme(dark_pal, light_pal)
    vscode_license = create_vscode_license()

    # ── Ghostty themes ────────────────────────────────────────────────────────
    ghostty_dark = create_ghostty_dark_theme(
        background=background_color,
        foreground=primary_text_color,
        cursor_color=info_color,
        cursor_text=background_color,
        selection_background=_blend(info_color, background_color, 0.30),
        selection_foreground=primary_text_color,
        ansi_black=background_color,
        ansi_red=alert_color,
        ansi_green=start_color,
        ansi_yellow=warning_color,
        ansi_blue=info_color,
        ansi_magenta=end_color,
        ansi_cyan=info_color,
        ansi_white=secondary_text_color,
        ansi_bright_black=layer03_dark,
        ansi_bright_red=_darken(alert_color, 1.05),
        ansi_bright_green=_shift_bg(start_color, 20),
        ansi_bright_yellow=_shift_bg(warning_color, 20),
        ansi_bright_blue=_shift_bg(info_color, 20),
        ansi_bright_magenta=_shift_bg(end_color, 24),
        ansi_bright_cyan=_shift_bg(info_color, 24),
        ansi_bright_white=primary_text_color,
    )

    ghostty_light = create_ghostty_light_theme(
        background=bg_light,
        foreground=text_primary_light,
        cursor_color=interactive_text_light,
        cursor_text=layer01_light,
        selection_background=_blend(interactive_text_light, bg_light, 0.22),
        selection_foreground=text_primary_light,
        ansi_black=text_primary_light,
        ansi_red=error_text_light,
        ansi_green=start_text_light,
        ansi_yellow=warning_text_light,
        ansi_blue=interactive_text_light,
        ansi_magenta=end_text_light,
        ansi_cyan=info_text_light,
        ansi_white=text_secondary_light,
        ansi_bright_black=text_disabled_light,
        ansi_bright_red=alert_color,
        ansi_bright_green=start_color,
        ansi_bright_yellow=warning_color,
        ansi_bright_blue=info_color,
        ansi_bright_magenta=end_color,
        ansi_bright_cyan=info_color,
        ansi_bright_white=layer01_light,
    )

    # ── Xcode themes ──────────────────────────────────────────────────────────
    xcode_dark = create_xcode_dark_theme(
        background=background_color,
        line_highlight=layer01_dark,
        insertion_point=info_color,
        invisibles=layer03_dark,
        selection=_blend(info_color, background_color, 0.30),
        plain_text=primary_text_color,
        comment=disabled_color,
        comment_doc=disabled_color,
        comment_doc_keyword=info_color,
        keyword=info_color,
        preprocessor=end_color,
        string=start_color,
        character=start_color,
        number=warning_color,
        url=info_color,
        identifier_class=info_color,
        identifier_class_system=info_color,
        identifier_type=info_color,
        identifier_type_system=info_color,
        identifier_function=info_color,
        identifier_function_system=info_color,
        identifier_constant=highlight_color,
        identifier_constant_system=highlight_color,
        identifier_variable=primary_text_color,
        identifier_variable_system=primary_text_color,
        identifier_macro=end_color,
        identifier_macro_system=end_color,
        declaration_other=primary_text_color,
        declaration_type=info_color,
        attribute=secondary_text_color,
        gutter_bg=activity_bar_dark,
        gutter_fg=disabled_color,
        console_bg=background_color,
        console_fg=primary_text_color,
        console_input=info_color,
        console_output=secondary_text_color,
        console_exec_status=disabled_color,
        console_cursor=info_color,
    )

    # SwiftUI Strata — layers/borders match create_monad_system defaults (monad.css)
    swiftui_strata = create_swiftui_strata(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        overlay_dark_alpha=overlay_dark_alpha,
        overlay_light_alpha=overlay_light_alpha,
        interactive=info_color,
        interactive_hover=ia_hover,
        interactive_active=ia_active,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        start=start_color,
        end=end_color,
        error_text_dark=error_text_dark,
        interactive_text_light=interactive_text_light,
        info_text_light=info_text_light,
        success_text_light=success_text_light,
        warning_text_light=warning_text_light,
        start_text_light=start_text_light,
        end_text_light=end_text_light,
        error_text_light=error_text_light,
        highlight=highlight_color,
        disabled=disabled_color,
    )

    xcode_light = create_xcode_light_theme(
        background=bg_light,
        line_highlight=layer02_light,
        insertion_point=interactive_text_light,
        invisibles=border_light,
        selection=_blend(interactive_text_light, bg_light, 0.22),
        plain_text=text_primary_light,
        comment=text_disabled_light,
        comment_doc=text_disabled_light,
        comment_doc_keyword=interactive_text_light,
        keyword=interactive_text_light,
        preprocessor=end_text_light,
        string=start_text_light,
        character=start_text_light,
        number=warning_text_light,
        url=interactive_text_light,
        identifier_class=info_text_light,
        identifier_class_system=info_text_light,
        identifier_type=info_text_light,
        identifier_type_system=info_text_light,
        identifier_function=info_text_light,
        identifier_function_system=info_text_light,
        identifier_constant=warning_text_light,
        identifier_constant_system=warning_text_light,
        identifier_variable=text_primary_light,
        identifier_variable_system=text_primary_light,
        identifier_macro=end_text_light,
        identifier_macro_system=end_text_light,
        declaration_other=text_primary_light,
        declaration_type=info_text_light,
        attribute=text_secondary_light,
        gutter_bg=layer01_light,
        gutter_fg=text_disabled_light,
        console_bg=bg_light,
        console_fg=text_primary_light,
        console_input=interactive_text_light,
        console_output=text_secondary_light,
        console_exec_status=text_disabled_light,
        console_cursor=interactive_text_light,
    )

    # --- Build: Texture artifacts (Python, C#, SwiftUI) ---
    texture_python = create_texture_python(textures) if textures else ""
    texture_csharp = create_texture_csharp(textures) if textures else ""
    texture_swiftui = create_texture_swiftui(textures) if textures else ""

    # --- Build: Motion artifacts (Python, C#, SwiftUI) ---
    motion_python = create_motion_python(motion)
    motion_csharp = create_motion_csharp(motion)
    motion_swiftui = create_motion_swiftui(motion)

    # --- Build: C++ / Arduino headers (palette + motion + lib metadata) ---
    cpp_palette = create_cpp_palette_header(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        interactive=info_color,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        start=start_color,
        end=end_color,
        highlight=highlight_color,
        disabled=disabled_color,
    )
    cpp_motion = create_cpp_motion_header(motion)
    cpp_umbrella = create_cpp_umbrella_header()
    cpp_library_properties = create_cpp_library_properties(version=monad_version)
    cpp_keywords = create_cpp_keywords()

    # --- Build: Streamlit theme (config.toml + helper module) ────────────────
    streamlit_config = create_streamlit_config(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        text_primary_dark=primary_text_color,
        border_dark=border_dark,
        interactive=info_color,
        interactive_hover=ia_hover,
        support_error=alert_color,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        text_primary_light=text_primary_light,
        border_light=border_light,
        interactive_light=interactive_text_light,
    )
    streamlit_config_light = create_streamlit_config_light(
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        text_primary_light=text_primary_light,
        border_light=border_light,
        interactive_light=interactive_text_light,
    )
    streamlit_helper = create_streamlit_helper(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        interactive=info_color,
        interactive_hover=ia_hover,
        interactive_active=ia_active,
        interactive_light=interactive_text_light,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        start=start_color,
        end=end_color,
        highlight=highlight_color,
        disabled=disabled_color,
    )
    streamlit_readme = create_streamlit_readme()

    # --- Build: draw.io exporter (styles JSON + stylesheet + example) ────────
    drawio_styles_json = create_drawio_styles_json(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        interactive=info_color,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        highlight=highlight_color,
        disabled=disabled_color,
        start=start_color,
        end=end_color,
    )
    drawio_stylesheet = create_drawio_stylesheet(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        interactive=info_color,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        highlight=highlight_color,
        disabled=disabled_color,
        start=start_color,
        end=end_color,
    )
    drawio_example = create_drawio_example_diagram(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        interactive=info_color,
        support_info=info_color,
        support_success=start_color,
        support_warning=warning_color,
        support_error=alert_color,
        highlight=highlight_color,
        disabled=disabled_color,
        start=start_color,
        end=end_color,
    )
    drawio_readme = create_drawio_readme()

    # --- Build: LaTeX Beamer theme (theme .sty + demo deck) ──────────────────
    beamer_theme = create_beamer_theme(
        bg_dark=background_color,
        layer01_dark=layer01_dark,
        layer02_dark=layer02_dark,
        layer03_dark=layer03_dark,
        text_primary_dark=primary_text_color,
        text_secondary_dark=secondary_text_color,
        text_disabled_dark=text_disabled_dark,
        border_dark=border_dark,
        border_subtle_dark=border_subtle_dark,
        bg_light=bg_light,
        layer01_light=layer01_light,
        layer02_light=layer02_light,
        layer03_light=layer03_light,
        text_primary_light=text_primary_light,
        text_secondary_light=text_secondary_light,
        text_disabled_light=text_disabled_light,
        border_light=border_light,
        border_subtle_light=border_subtle_light,
        info=info_color,
        warning=warning_color,
        start=start_color,
        end=end_color,
        alert=alert_color,
        error_text_dark=error_text_dark,
        info_text_light=info_text_light,
        warning_text_light=warning_text_light,
        start_text_light=start_text_light,
        end_text_light=end_text_light,
        error_text_light=error_text_light,
        textures=textures,
    )
    beamer_demo = create_beamer_demo()
    beamer_readme = create_beamer_readme()

    # --- Build: Sublime Text color schemes + UI theme + textures ────────────
    sublime_dark_pal = build_sublime_palette(
        bg=background_color,
        layer01=layer01_dark,
        layer02=layer02_dark,
        layer03=layer03_dark,
        text_primary=primary_text_color,
        text_secondary=secondary_text_color,
        text_disabled=text_disabled_dark,
        border=border_dark,
        border_subtle=border_subtle_dark,
        interactive=info_color,
        interactive_hover=ia_hover,
        interactive_active=ia_active,
        info=info_color,
        success=start_color,
        warning=warning_color,
        error=alert_color,
        highlight=highlight_color,
        start=start_color,
        end=end_color,
    )
    sublime_light_pal = build_sublime_palette(
        bg=bg_light,
        layer01=layer01_light,
        layer02=layer02_light,
        layer03=layer03_light,
        text_primary=text_primary_light,
        text_secondary=text_secondary_light,
        text_disabled=text_disabled_light,
        border=border_light,
        border_subtle=border_subtle_light,
        interactive=interactive_text_light,
        interactive_hover=ia_light_hover,
        interactive_active=ia_light_active,
        info=info_text_light,
        success=success_text_light,
        warning=warning_text_light,
        error=error_text_light,
        highlight=warning_text_light,
        start=start_text_light,
        end=end_text_light,
    )
    sublime_dark_scheme = create_sublime_color_scheme(
        "Monad Dark",
        "dark",
        sublime_dark_pal,
    )
    sublime_light_scheme = create_sublime_color_scheme(
        "Monad Light",
        "light",
        sublime_light_pal,
    )
    sublime_dark_theme = create_sublime_ui_theme(
        "Monad",
        sublime_dark_pal,
        variant="dark",
        texture_id="dot",
    )
    sublime_light_theme = create_sublime_ui_theme(
        "Monad Light",
        sublime_light_pal,
        variant="light",
        texture_id="dot",
    )
    sublime_readme = create_sublime_readme()

    # Render one PNG per texture defined in colors.json
    sublime_texture_pngs = {}
    for tdef in (textures or {}).values():
        tid = tdef["id"]
        try:
            sublime_texture_pngs[tid] = create_sublime_texture_png(tdef)
        except Exception as exc:
            print(f"Warning: Sublime texture '{tid}' skipped — {exc}")

    return {
        "css_tokens": css_tokens,
        "css_library": css_library,
        "c_sharp_dark": csharp_dark,
        "c_sharp_light": csharp_light,
        "python": python_code,
        "js": js_code,
        "vscode_dark": vscode_dark,
        "vscode_light": vscode_light,
        "vscode_pkg": vscode_pkg,
        "vscode_readme": vscode_readme,
        "vscode_license": vscode_license,
        "ghostty_dark": ghostty_dark,
        "ghostty_light": ghostty_light,
        "xcode_dark": xcode_dark,
        "xcode_light": xcode_light,
        "swiftui_strata": swiftui_strata,
        "texture_python": texture_python,
        "texture_csharp": texture_csharp,
        "texture_swiftui": texture_swiftui,
        "motion_python": motion_python,
        "motion_csharp": motion_csharp,
        "motion_swiftui": motion_swiftui,
        "cpp_palette": cpp_palette,
        "cpp_motion": cpp_motion,
        "cpp_umbrella": cpp_umbrella,
        "cpp_library_properties": cpp_library_properties,
        "cpp_keywords": cpp_keywords,
        "streamlit_config": streamlit_config,
        "streamlit_config_light": streamlit_config_light,
        "streamlit_helper": streamlit_helper,
        "streamlit_readme": streamlit_readme,
        "drawio_styles_json": drawio_styles_json,
        "drawio_stylesheet": drawio_stylesheet,
        "drawio_example": drawio_example,
        "drawio_readme": drawio_readme,
        "beamer_theme": beamer_theme,
        "beamer_demo": beamer_demo,
        "beamer_readme": beamer_readme,
        "sublime_dark_scheme": sublime_dark_scheme,
        "sublime_light_scheme": sublime_light_scheme,
        "sublime_dark_theme": sublime_dark_theme,
        "sublime_light_theme": sublime_light_theme,
        "sublime_readme": sublime_readme,
        "sublime_texture_pngs": sublime_texture_pngs,  # dict[id -> bytes]
        "version_manifest": version_manifest,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compile design system artifacts from colors.json")
    parser.add_argument("--json_path", type=str, required=True, help="Path to the JSON file")
    parser.add_argument(
        "--visualize", dest="visualize", action="store_true", default=True, help="Render color palette preview image"
    )
    parser.add_argument(
        "--no-visualize", dest="visualize", action="store_false", help="Skip rendering color palette preview image"
    )
    parser.add_argument("--output_path", type=str, default="build/", help="Path to output directory")

    args = parser.parse_args(argv)

    os.makedirs(args.output_path, exist_ok=True)

    try:
        json_data = load_json(args.json_path)
        print("Loaded JSON data")

        if args.visualize:
            try:
                from preview_render import render_palette

                render_palette(json_data, args.output_path)
                print("Rendered color palette image → build/rendered_palette.png")
            except Exception as e:
                print(f"Warning: could not render palette image: {e}")

        code = prepare_templates(json_data)
        print("Generated all templates")

        outputs = {
            # ── Existing artifacts ────────────────────────────────────────────
            "version.json": code["version_manifest"],
            "ColorPalette.css": code["css_tokens"],
            "monad.css": code["css_library"],
            "monad.js": code["js"],
            "ColorPalette.cs": code["c_sharp_dark"],
            "ColorPaletteLight.cs": code["c_sharp_light"],
            "TexturePatterns.cs": code["texture_csharp"],
            "MotionTokens.cs": code["motion_csharp"],
            "seaborn_palette.py": code["python"] + code["texture_python"] + code["motion_python"],
            # ── VS Code theme extension ───────────────────────────────────────
            "themes/vscode/package.json": code["vscode_pkg"],
            "themes/vscode/monad-dark-color-theme.json": code["vscode_dark"],
            "themes/vscode/monad-light-color-theme.json": code["vscode_light"],
            "themes/vscode/README.md": code["vscode_readme"],
            "themes/vscode/LICENSE": code["vscode_license"],
            # ── Ghostty themes ────────────────────────────────────────────────
            "themes/ghostty/Monad Dark": code["ghostty_dark"],
            "themes/ghostty/Monad Light": code["ghostty_light"],
            "themes/xcode/Monad Dark.xccolortheme": code["xcode_dark"],
            "themes/xcode/Monad Light.xccolortheme": code["xcode_light"],
            "themes/swiftui/MonadStrata.swift": code["swiftui_strata"],
            "themes/swiftui/MonadTextures.swift": code["texture_swiftui"],
            "themes/swiftui/MonadMotion.swift": code["motion_swiftui"],
            # ── C++ / Arduino header-only library ─────────────────────────────
            "cpp/Monad/src/Monad.h": code["cpp_umbrella"],
            "cpp/Monad/src/MonadPalette.h": code["cpp_palette"],
            "cpp/Monad/src/MonadMotion.h": code["cpp_motion"],
            "cpp/Monad/library.properties": code["cpp_library_properties"],
            "cpp/Monad/keywords.txt": code["cpp_keywords"],
            # ── Streamlit theme ───────────────────────────────────────────────
            "themes/streamlit/config.toml": code["streamlit_config"],
            "themes/streamlit/config-light.toml": code["streamlit_config_light"],
            "themes/streamlit/monad_streamlit.py": code["streamlit_helper"],
            "themes/streamlit/README.md": code["streamlit_readme"],
            # ── draw.io exporter ──────────────────────────────────────────────
            "themes/drawio/monad-drawio-styles.json": code["drawio_styles_json"],
            "themes/drawio/monad-drawio-stylesheet.xml": code["drawio_stylesheet"],
            "themes/drawio/monad-drawio-example.drawio": code["drawio_example"],
            "themes/drawio/README.md": code["drawio_readme"],
            # ── LaTeX Beamer theme ────────────────────────────────────────────
            "themes/beamer/beamerthememonad.sty": code["beamer_theme"],
            "themes/beamer/monad-demo.tex": code["beamer_demo"],
            "themes/beamer/README.md": code["beamer_readme"],
            # ── Sublime Text package ──────────────────────────────────────────
            "themes/sublime/Monad Dark.sublime-color-scheme": code["sublime_dark_scheme"],
            "themes/sublime/Monad Light.sublime-color-scheme": code["sublime_light_scheme"],
            "themes/sublime/Monad.sublime-theme": code["sublime_dark_theme"],
            "themes/sublime/Monad Light.sublime-theme": code["sublime_light_theme"],
            "themes/sublime/README.md": code["sublime_readme"],
        }

        # Sublime texture PNGs (binary) — generated only when Pillow renders them
        for tex_id, png_bytes in code["sublime_texture_pngs"].items():
            outputs[f"themes/sublime/textures/{tex_id}.png"] = png_bytes

        for filename, content in outputs.items():
            path = os.path.join(args.output_path, filename)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if isinstance(content, (bytes, bytearray)):
                with open(path, "wb") as bf:
                    bf.write(content)
            else:
                with open(path, "w", encoding="utf-8", newline="\n") as tf:
                    tf.write(content)
            print(f"Saved → {os.path.join(args.output_path, filename)}")

        print("\nDone. Artifacts in build/:")
        groups = [
            ("Core", ["version.json", "ColorPalette.css", "monad.css", "monad.js"]),
            ("C#", ["ColorPalette.cs", "ColorPaletteLight.cs", "TexturePatterns.cs", "MotionTokens.cs"]),
            ("Python", ["seaborn_palette.py"]),
            (
                "VS Code",
                [
                    "themes/vscode/package.json",
                    "themes/vscode/monad-dark-color-theme.json",
                    "themes/vscode/monad-light-color-theme.json",
                    "themes/vscode/README.md",
                    "themes/vscode/LICENSE",
                ],
            ),
            ("Ghostty", ["themes/ghostty/Monad Dark", "themes/ghostty/Monad Light"]),
            ("Xcode", ["themes/xcode/Monad Dark.xccolortheme", "themes/xcode/Monad Light.xccolortheme"]),
            (
                "SwiftUI",
                [
                    "themes/swiftui/MonadStrata.swift",
                    "themes/swiftui/MonadTextures.swift",
                    "themes/swiftui/MonadMotion.swift",
                ],
            ),
            (
                "C++ / Arduino",
                [
                    "cpp/Monad/src/Monad.h",
                    "cpp/Monad/src/MonadPalette.h",
                    "cpp/Monad/src/MonadMotion.h",
                    "cpp/Monad/library.properties",
                    "cpp/Monad/keywords.txt",
                ],
            ),
            (
                "Streamlit",
                [
                    "themes/streamlit/config.toml",
                    "themes/streamlit/config-light.toml",
                    "themes/streamlit/monad_streamlit.py",
                    "themes/streamlit/README.md",
                ],
            ),
            (
                "draw.io",
                [
                    "themes/drawio/monad-drawio-styles.json",
                    "themes/drawio/monad-drawio-stylesheet.xml",
                    "themes/drawio/monad-drawio-example.drawio",
                    "themes/drawio/README.md",
                ],
            ),
            (
                "LaTeX Beamer",
                [
                    "themes/beamer/beamerthememonad.sty",
                    "themes/beamer/monad-demo.tex",
                    "themes/beamer/README.md",
                ],
            ),
            (
                "Sublime Text",
                [
                    "themes/sublime/Monad Dark.sublime-color-scheme",
                    "themes/sublime/Monad Light.sublime-color-scheme",
                    "themes/sublime/Monad.sublime-theme",
                    "themes/sublime/Monad Light.sublime-theme",
                    "themes/sublime/textures/<dot|hatch-*>.png",
                    "themes/sublime/README.md",
                ],
            ),
        ]
        for group_name, files in groups:
            print(f"\n  [{group_name}]")
            for rel_file in files:
                print(f"    {rel_file}")
        return 0

    except Exception as e:
        print(f"Error: {e}")
        raise


if __name__ == "__main__":  # pragma: no cover — CLI entrypoint; behavior tested via main()
    raise SystemExit(main())
