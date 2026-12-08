"""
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

PALETTE_DARK = {
    "bg":             "#0D0D0C",
    "layer_01":       "#151514",
    "layer_02":       "#1E1E1C",
    "layer_03":       "#282825",
    "text_primary":   "#F2F0E8",
    "text_secondary": "#A6A49D",
    "text_disabled":  "#817F78",
    "border":         "#383734",
    "border_subtle":  "#242421",
    "interactive":    "#3586E8",
    "info":           "#3586E8",
    "warning":        "#E0A419",
    "highlight":      "#E0A419",
    "start":          "#2FA35E",
    "success":        "#2FA35E",
    "end":            "#9B6BE0",
    "error":          "#E4002B",
    "disabled":       "#817F78",
}

PALETTE_LIGHT = {
    "bg":               "#F4F2EC",
    "layer_01":         "#FAF9F5",
    "layer_02":         "#EAE7DF",
    "layer_03":         "#DDD9CE",
    "text_primary":     "#121210",
    "text_secondary":   "#5A5A56",
    "text_disabled":    "#706E68",
    "border":           "#B8B4A8",
    "border_subtle":    "#D8D4C9",
    "interactive":      "#3586E8",
    "interactive_text": "#0047AB",
    "info":             "#3586E8",
    "info_text":        "#0047AB",
    "warning":          "#E0A419",
    "warning_text":     "#855600",
    "highlight":        "#E0A419",
    "start":            "#2FA35E",
    "start_text":       "#1A6B37",
    "success":          "#2FA35E",
    "success_text":     "#1A6B37",
    "end":              "#9B6BE0",
    "end_text":         "#5E2D9C",
    "error":            "#E4002B",
    "error_text":       "#C40024",
    "disabled":         "#817F78",
}

SIGNAL_COLORS = {
    "info":    "#3586E8",
    "warning": "#E0A419",
    "start":   "#2FA35E",
    "end":     "#9B6BE0",
    "error":   "#E4002B",
}

STATUS_COLORS = {
    "info":    "#3586E8",
    "success": "#2FA35E",
    "warning": "#E0A419",
    "error":   "#E4002B",
}

# Ordered five-hue canonical palette for bar and line series.
CATEGORICAL = [
    "#3586E8",
    "#2FA35E",
    "#E0A419",
    "#9B6BE0",
    "#E4002B",
]


# ---------------------------------------------------------------------------
# Colormaps
# ---------------------------------------------------------------------------

def make_sequential_cmap(dark: bool = True, name: str = "ds_sequential") -> LinearSegmentedColormap:
    """
    Create a sequential colormap from the design system palette.
    """
    if dark:
        colors = ["#0D0D0C", "#1E1E1C", "#3586E8"]
    else:
        colors = ["#F4F2EC", "#DDD9CE", "#0047AB"]
    return LinearSegmentedColormap.from_list(name, colors)


def make_diverging_cmap(name: str = "ds_diverging") -> LinearSegmentedColormap:
    """
    Create a diverging colormap: error (NASA Red) -> neutral -> start (green).
    """
    colors = ["#E4002B", "#817F78", "#2FA35E"]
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

    plt.rcParams.update({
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
    })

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

    plt.rcParams.update({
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
    })

    if fig is not None:
        fig.patch.set_facecolor(bg)
    if ax is not None:
        ax.set_facecolor(layer)


# ── Texture / Pattern Support ────────────────────────────────────────────────

TEXTURE_HATCHES = {
    "dot": ".",
    "hatch-v": "|",
    "hatch-h": "-",
    "hatch-x": "+",
    "hatch-fwd": "/",
    "hatch-bwd": "\\",
}

TEXTURE_PARAMS = {
    "dot": {"density": 1, "opacity": 0.6},
    "hatch-v": {"density": 2, "opacity": 0.6},
    "hatch-h": {"density": 2, "opacity": 0.6},
    "hatch-x": {"density": 2, "opacity": 0.6},
    "hatch-fwd": {"density": 1, "opacity": 0.6},
    "hatch-bwd": {"density": 1, "opacity": 0.6},
}


def apply_texture(patches, texture_id, color=None):
    """Apply a Monad texture hatch to matplotlib bar patches.

    Parameters
    ----------
    patches : list[matplotlib.patches.Patch]
        The ``.patches`` attribute of a bar container, or any iterable of Patch objects.
    texture_id : str
        One of the TEXTURE_HATCHES keys (e.g. ``"dot"``, ``"hatch-v"``).
    color : str or None
        Optional edge color for the hatch lines.  Falls back to patch edge color.
    """
    hatch_char = TEXTURE_HATCHES.get(texture_id, "")
    params = TEXTURE_PARAMS.get(texture_id, {})
    density = params.get("density", 1)
    pattern = hatch_char * density
    for patch in patches:
        patch.set_hatch(pattern)
        if color is not None:
            patch.set_edgecolor(color)


# ── Motion tokens ────────────────────────────────────────────────────

MOTION_DURATIONS = {
    "fast":      0.080,
    "base":      0.160,
    "slow":      0.280,
    "slower":    0.440,
}

MOTION_EASINGS = {
    "linear":      None,  # linear
    "ease_out": (0.16, 1.0, 0.3, 1.0),
    "ease_in": (0.7, 0.0, 0.84, 0.0),
    "ease_in_out": (0.65, 0.0, 0.35, 1.0),
}
