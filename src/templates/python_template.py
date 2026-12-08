def create_python_template(
    # Dark theme
    bg_dark="#0D0D0C",
    layer01_dark="#151514",
    layer02_dark="#1E1E1C",
    layer03_dark="#282825",
    text_primary_dark="#F2F0E8",
    text_secondary_dark="#A6A49D",
    text_disabled_dark="#817F78",
    border_dark="#383734",
    border_subtle_dark="#242421",
    # Light theme
    bg_light="#F4F2EC",
    layer01_light="#FAF9F5",
    layer02_light="#EAE7DF",
    layer03_light="#DDD9CE",
    text_primary_light="#121210",
    text_secondary_light="#5A5A56",
    text_disabled_light="#706E68",
    border_light="#B8B4A8",
    border_subtle_light="#D8D4C9",
    # Canonical agnostic signal colors
    interactive="#3586E8",
    support_info="#3586E8",
    support_success="#2FA35E",
    support_warning="#E0A419",
    support_error="#E4002B",
    start="#2FA35E",
    end="#9B6BE0",
    highlight="#E0A419",
    disabled="#817F78",
    # Light-mode contrast-verified inks
    interactive_text_light="#0047AB",
    info_text_light="#0047AB",
    success_text_light="#1A6B37",
    warning_text_light="#855600",
    start_text_light="#1A6B37",
    end_text_light="#5E2D9C",
    error_text_light="#C40024",
):
    return f'''"""
Monad System Color Palette
Generated from colors.json — do not edit directly.

Usage:
    from seaborn_palette import (
        PALETTE_DARK, PALETTE_LIGHT,
        CATEGORICAL, SIGNAL_COLORS, STATUS_COLORS,
        make_sequential_cmap,
    )
    import seaborn as sns
    sns.set_palette(CATEGORICAL)
"""

from matplotlib.colors import LinearSegmentedColormap, ListedColormap
import matplotlib.pyplot as plt


# ---------------------------------------------------------------------------
# Token dictionaries
# ---------------------------------------------------------------------------

PALETTE_DARK = {{
    "bg":             "{bg_dark}",
    "layer_01":       "{layer01_dark}",
    "layer_02":       "{layer02_dark}",
    "layer_03":       "{layer03_dark}",
    "text_primary":   "{text_primary_dark}",
    "text_secondary": "{text_secondary_dark}",
    "text_disabled":  "{text_disabled_dark}",
    "border":         "{border_dark}",
    "border_subtle":  "{border_subtle_dark}",
    "interactive":    "{interactive}",
    "info":           "{support_info}",
    "warning":        "{support_warning}",
    "highlight":      "{highlight}",
    "start":          "{start}",
    "success":        "{support_success}",
    "end":            "{end}",
    "error":          "{support_error}",
    "disabled":       "{disabled}",
}}

PALETTE_LIGHT = {{
    "bg":               "{bg_light}",
    "layer_01":         "{layer01_light}",
    "layer_02":         "{layer02_light}",
    "layer_03":         "{layer03_light}",
    "text_primary":     "{text_primary_light}",
    "text_secondary":   "{text_secondary_light}",
    "text_disabled":    "{text_disabled_light}",
    "border":           "{border_light}",
    "border_subtle":    "{border_subtle_light}",
    "interactive":      "{interactive}",
    "interactive_text": "{interactive_text_light}",
    "info":             "{support_info}",
    "info_text":        "{info_text_light}",
    "warning":          "{support_warning}",
    "warning_text":     "{warning_text_light}",
    "highlight":        "{highlight}",
    "start":            "{start}",
    "start_text":       "{start_text_light}",
    "success":          "{support_success}",
    "success_text":     "{success_text_light}",
    "end":              "{end}",
    "end_text":         "{end_text_light}",
    "error":            "{support_error}",
    "error_text":       "{error_text_light}",
    "disabled":         "{disabled}",
}}

SIGNAL_COLORS = {{
    "info":    "{support_info}",
    "warning": "{support_warning}",
    "start":   "{start}",
    "end":     "{end}",
    "error":   "{support_error}",
}}

STATUS_COLORS = {{
    "info":    "{support_info}",
    "success": "{support_success}",
    "warning": "{support_warning}",
    "error":   "{support_error}",
}}

# Ordered five-hue canonical palette for bar and line series.
CATEGORICAL = [
    "{support_info}",
    "{start}",
    "{support_warning}",
    "{end}",
    "{support_error}",
]


# ---------------------------------------------------------------------------
# Colormaps
# ---------------------------------------------------------------------------

def make_sequential_cmap(dark: bool = True, name: str = "ds_sequential") -> LinearSegmentedColormap:
    """
    Create a sequential colormap from the design system palette.
    """
    if dark:
        colors = ["{bg_dark}", "{layer02_dark}", "{support_info}"]
    else:
        colors = ["{bg_light}", "{layer03_light}", "{interactive_text_light}"]
    return LinearSegmentedColormap.from_list(name, colors)


def make_diverging_cmap(name: str = "ds_diverging") -> LinearSegmentedColormap:
    """
    Create a diverging colormap: error (NASA Red) -> neutral -> start (green).
    """
    colors = ["{support_error}", "{disabled}", "{start}"]
    return LinearSegmentedColormap.from_list(name, colors)


def make_status_cmap(name: str = "ds_status") -> ListedColormap:
    """
    Discrete 4-step colormap: info -> success -> warning -> error.
    """
    colors = [
        STATUS_COLORS["info"],
        STATUS_COLORS["success"],
        STATUS_COLORS["warning"],
        STATUS_COLORS["error"],
    ]
    return ListedColormap(colors, name=name)


# ---------------------------------------------------------------------------
# Figure helpers
# ---------------------------------------------------------------------------

def apply_dark_theme(fig=None, ax=None):
    """
    Apply dark-theme styling to a matplotlib figure and axes pair.
    """
    bg = PALETTE_DARK["bg"]
    layer = PALETTE_DARK["layer_01"]
    text = PALETTE_DARK["text_primary"]
    subtext = PALETTE_DARK["text_secondary"]

    plt.rcParams.update({{
        "figure.facecolor": bg,
        "axes.facecolor":   layer,
        "axes.edgecolor":   PALETTE_DARK["border"],
        "axes.labelcolor":  text,
        "xtick.color":      subtext,
        "ytick.color":      subtext,
        "text.color":       text,
        "grid.color":       PALETTE_DARK["border_subtle"],
        "grid.linestyle":   "-",
        "grid.linewidth":   0.5,
        "font.family":      "sans-serif",
        "font.sans-serif":  ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    }})

    if fig is not None:
        fig.patch.set_facecolor(bg)
    if ax is not None:
        ax.set_facecolor(layer)


def apply_light_theme(fig=None, ax=None):
    """
    Apply warm-paper light-theme styling to a matplotlib figure and axes pair.
    """
    bg = PALETTE_LIGHT["bg"]
    layer = PALETTE_LIGHT["layer_01"]
    text = PALETTE_LIGHT["text_primary"]
    subtext = PALETTE_LIGHT["text_secondary"]

    plt.rcParams.update({{
        "figure.facecolor": bg,
        "axes.facecolor":   layer,
        "axes.edgecolor":   PALETTE_LIGHT["border"],
        "axes.labelcolor":  text,
        "xtick.color":      subtext,
        "ytick.color":      subtext,
        "text.color":       text,
        "grid.color":       PALETTE_LIGHT["border_subtle"],
        "grid.linestyle":   "-",
        "grid.linewidth":   0.5,
        "font.family":      "sans-serif",
        "font.sans-serif":  ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    }})

    if fig is not None:
        fig.patch.set_facecolor(bg)
    if ax is not None:
        ax.set_facecolor(layer)
'''
