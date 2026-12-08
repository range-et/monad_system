"""
monad_streamlit.py
==================

Apply the Monad System design language to a Streamlit app.

Generated from colors.json — do not edit directly.

Usage
-----
    import streamlit as st
    from monad_streamlit import apply_monad_theme

    st.set_page_config(page_title="My App", layout="wide")
    apply_monad_theme("dark")   # or "light", or "auto" to follow Streamlit
                                # base when set in .streamlit/config.toml
"""

from typing import Literal

import streamlit as st


# ── Token tables ─────────────────────────────────────────────────────────────

DARK_TOKENS = {
    "background":       "#0D0D0C",
    "layer-01":         "#151514",
    "layer-02":         "#1E1E1C",
    "layer-03":         "#282825",
    "text-primary":     "#F2F0E8",
    "text-secondary":   "#A6A49D",
    "text-disabled":    "#817F78",
    "border":           "#383734",
    "border-subtle":    "#242421",
}

LIGHT_TOKENS = {
    "background":       "#F4F2EC",
    "layer-01":         "#FAF9F5",
    "layer-02":         "#EAE7DF",
    "layer-03":         "#DDD9CE",
    "text-primary":     "#121210",
    "text-secondary":   "#5A5A56",
    "text-disabled":    "#706E68",
    "border":           "#B8B4A8",
    "border-subtle":    "#D8D4C9",
}

SIGNAL_TOKENS = {
    "interactive":         "#3586E8",
    "interactive-hover":   "#2D71C5",
    "interactive-active":  "#2764AE",
    "support-info":        "#3586E8",
    "support-success":     "#2FA35E",
    "support-warning":     "#E0A419",
    "support-error":       "#E4002B",
    "start":               "#2FA35E",
    "end":                 "#9B6BE0",
    "highlight":           "#E0A419",
    "disabled":            "#817F78",
}

LIGHT_SIGNAL_OVERRIDES = {
    "interactive":         "#0047AB",
}

MOTION_TOKENS = {
    "threshold-fast": "80ms linear",
    "threshold-base": "160ms linear",
    "threshold-slow": "280ms linear",
}


# ── CSS builder ──────────────────────────────────────────────────────────────

def _root_block(surface: dict, signals: dict) -> str:
    lines = []
    for k, v in surface.items():
        lines.append(f"  --strata-{k}: {v};")
    for k, v in signals.items():
        lines.append(f"  --strata-{k}: {v};")
    for k, v in MOTION_TOKENS.items():
        lines.append(f"  --{k}: {v};")
    return "\n".join(lines)


def _build_css(mode: str) -> str:
    if mode == "light":
        surface = LIGHT_TOKENS
        signals = {**SIGNAL_TOKENS, **LIGHT_SIGNAL_OVERRIDES}
    else:
        surface = DARK_TOKENS
        signals = SIGNAL_TOKENS

    root = _root_block(surface, signals)

    return f"""
<style>
:root {{
{root}
}}

/* ── App canvas ────────────────────────────────────────────────────────── */
html, body, [data-testid="stApp"], .stApp,
[data-testid="stAppViewContainer"] > .main {{
  background-color: var(--strata-background) !important;
  color: var(--strata-text-primary) !important;
  font-family: "Helvetica Neue", Helvetica, Arial, -apple-system, BlinkMacSystemFont, sans-serif;
}}

/* ── Sidebar ────────────────────────────────────────────────────────────── */
section[data-testid="stSidebar"] {{
  background-color: var(--strata-layer-01) !important;
  border-right: 1px solid var(--strata-border-subtle);
}}
section[data-testid="stSidebar"] * {{
  color: var(--strata-text-primary);
}}

/* ── Headings (NASA / Swiss sentence case, Medium weight) ──────────────── */
h1, h2, h3, h4, h5, h6 {{
  color: var(--strata-text-primary);
  font-family: "Helvetica Neue", Helvetica, Arial, -apple-system, sans-serif;
  font-weight: 500;
  letter-spacing: normal;
}}

/* ── Body text ─────────────────────────────────────────────────────────── */
p, span, label, li, .stMarkdown {{
  color: var(--strata-text-primary);
}}
small, .caption, [data-testid="stCaptionContainer"] {{
  color: var(--strata-text-secondary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}}

/* ── Inputs (Atomos surface tier) ──────────────────────────────────────── */
.stTextInput input,
.stTextArea textarea,
.stNumberInput input,
.stDateInput input,
.stTimeInput input,
.stSelectbox div[data-baseweb="select"] > div,
.stMultiSelect div[data-baseweb="select"] > div {{
  background-color: var(--strata-layer-01) !important;
  color: var(--strata-text-primary) !important;
  border: 1px solid var(--strata-border) !important;
  border-radius: 0 !important;
  transition: border-color var(--threshold-fast),
              box-shadow var(--threshold-fast);
}}
.stTextInput input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus {{
  outline: none !important;
  border-color: var(--strata-text-primary) !important;
  box-shadow: inset 2px 0 0 var(--strata-text-primary) !important;
}}

/* ── Buttons (monochrome ink inversion) ────────────────────────────────── */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {{
  background-color: transparent;
  color: var(--strata-text-primary);
  border: 1px solid var(--strata-text-primary);
  border-radius: 0;
  font-weight: 500;
  transition: background-color var(--threshold-fast),
              border-color    var(--threshold-fast),
              color           var(--threshold-fast);
}}
.stButton > button:hover,
.stDownloadButton > button:hover,
.stFormSubmitButton > button:hover {{
  background-color: var(--strata-text-primary);
  border-color:     var(--strata-text-primary);
  color: var(--strata-background);
}}
.stButton > button:active,
.stDownloadButton > button:active,
.stFormSubmitButton > button:active {{
  background-color: var(--strata-text-secondary);
  border-color:     var(--strata-text-secondary);
  color: var(--strata-background);
}}
.stButton > button:focus-visible {{
  outline: 2px solid var(--strata-text-primary);
  outline-offset: 2px;
}}

/* Primary button (kind="primary") — solid ink fill */
.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {{
  background-color: var(--strata-text-primary);
  border-color:     var(--strata-text-primary);
  color: var(--strata-background);
}}
.stButton > button[kind="primary"]:hover {{
  background-color: var(--strata-text-secondary);
  border-color:     var(--strata-text-secondary);
  color: var(--strata-background);
}}

/* ── Sliders, checkboxes, radios — monochrome ink accent ───────────────── */
input[type="range"],
input[type="checkbox"],
input[type="radio"] {{
  accent-color: var(--strata-text-primary);
}}

/* ── Tabs (Helvetica Medium, sentence case, ink active rule) ───────────── */
.stTabs [data-baseweb="tab-list"] {{
  border-bottom: 1px solid var(--strata-border);
  gap: 0;
}}
.stTabs [data-baseweb="tab"] {{
  background: transparent;
  border: none;
  color: var(--strata-text-secondary);
  font-family: "Helvetica Neue", Helvetica, Arial, -apple-system, sans-serif;
  font-weight: 400;
  font-size: 0.875rem;
}}
.stTabs [aria-selected="true"] {{
  color: var(--strata-text-primary) !important;
  font-weight: 500 !important;
  border-bottom: 2px solid var(--strata-text-primary) !important;
}}

/* ── Code, pre, kbd ────────────────────────────────────────────────────── */
code, pre, kbd, samp, .stCode {{
  background-color: var(--strata-layer-01) !important;
  color: var(--strata-text-primary) !important;
  border: 1px solid var(--strata-border-subtle);
  border-radius: 0;
  font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}}

/* ── Tables / dataframes (Swiss schedule rules) ────────────────────────── */
[data-testid="stDataFrame"], [data-testid="stTable"] {{
  border-top: 2px solid var(--strata-text-primary);
  border-bottom: 1px solid var(--strata-border);
  font-variant-numeric: tabular-nums;
}}
[data-testid="stDataFrame"] th {{
  background-color: transparent !important;
  color: var(--strata-text-secondary) !important;
  font-family: "Helvetica Neue", Helvetica, Arial, -apple-system, sans-serif;
  font-weight: 500;
  font-size: 0.75rem;
  border-bottom: 1px solid var(--strata-text-primary) !important;
}}

/* ── Metrics (sentence-case label, tabular mono value) ─────────────────── */
[data-testid="stMetric"] {{
  background-color: var(--strata-background);
  border: 1px solid var(--strata-border);
  padding: 0.75rem 1rem;
}}
[data-testid="stMetricLabel"] {{
  color: var(--strata-text-secondary) !important;
  font-family: "Helvetica Neue", Helvetica, Arial, -apple-system, sans-serif;
  font-weight: 500;
  font-size: 0.75rem;
}}
[data-testid="stMetricValue"] {{
  color: var(--strata-text-primary) !important;
  font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-variant-numeric: tabular-nums;
  font-weight: 500;
}}

/* ── Status surfaces (alerts) ──────────────────────────────────────────── */
[data-testid="stAlert"] {{
  border-radius: 0 !important;
  border-left-width: 3px !important;
}}
[data-baseweb="notification"][kind="info"]    {{ border-color: var(--strata-support-info)    !important; }}
[data-baseweb="notification"][kind="positive"]{{ border-color: var(--strata-support-success) !important; }}
[data-baseweb="notification"][kind="warning"] {{ border-color: var(--strata-support-warning) !important; }}
[data-baseweb="notification"][kind="negative"]{{ border-color: var(--strata-support-error)   !important; }}

/* ── Dividers & expanders ──────────────────────────────────────────────── */
hr, [data-testid="stDivider"] {{
  border-color: var(--strata-border-subtle);
}}
[data-testid="stExpander"] {{
  border: 1px solid var(--strata-border-subtle) !important;
  border-radius: 0 !important;
  background-color: var(--strata-layer-01);
}}

/* ── Reduced motion ────────────────────────────────────────────────────── */
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{
    transition-duration: 0ms !important;
    animation-duration: 0ms !important;
  }}
}}
</style>
"""


# ── Public API ───────────────────────────────────────────────────────────────

Mode = Literal["dark", "light"]


def apply_monad_theme(mode: Mode = "dark") -> None:
    """
    Inject the Monad Strata token set + Atomos surface styles into the
    current Streamlit page.

    Call once per page, immediately after ``st.set_page_config``.

    Parameters
    ----------
    mode : "dark" | "light"
        Which surface palette to apply. Signals (interactive / support /
        highlight) come from ``Default_Colors`` in colors.json regardless of
        mode, with the interactive accent darkened on light surfaces for
        contrast.
    """
    if mode not in ("dark", "light"):
        raise ValueError(f'mode must be "dark" or "light", got {mode!r}')
    st.markdown(_build_css(mode), unsafe_allow_html=True)


def get_tokens(mode: Mode = "dark") -> dict:
    """
    Return the resolved token dictionary for the requested mode. Useful when
    you need to pass colors to Plotly / Altair / Matplotlib charts inside a
    Streamlit app so they match the surrounding shell.
    """
    if mode == "light":
        return {**LIGHT_TOKENS, **SIGNAL_TOKENS, **LIGHT_SIGNAL_OVERRIDES, **MOTION_TOKENS}
    return {**DARK_TOKENS, **SIGNAL_TOKENS, **MOTION_TOKENS}


__all__ = ["apply_monad_theme", "get_tokens",
           "DARK_TOKENS", "LIGHT_TOKENS", "SIGNAL_TOKENS", "MOTION_TOKENS"]
