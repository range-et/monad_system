# Monad System

**Site:** [range-et.github.io/monad_system](https://range-et.github.io/monad_system/)

Source: `colors.json`. Build outputs go to `build/`.

## Sync Contract

`colors.json` is the single source of truth for all generated targets.

- Change tokens only in `colors.json`.
- Rebuild once.
- All artifacts regenerate from the same palette input.

Pipeline tests check this contract:

```bash
python -m unittest discover -s tests -p 'test_*.py' -q
```

The tests check token propagation across CSS, C#, Python, SwiftUI, VS Code, Ghostty, Xcode, C++/Arduino, Streamlit, and Beamer outputs.

## Tiers

| Tier | Scope |
|---|---|
| Strata | `--strata-*` tokens |
| Monad | `.monad-*` layout |
| Atomos | `.atomos-*` components |
| Threshold | `.threshold-*` nav / motion |

## Build

```bash
make venv   # creates .venv on uv-managed Python 3.15
make
```

```bash
python src/compile_color.py --json_path colors.json --output_path build/
```

| Output | Target |
|---|---|
| `build/version.json` | Master version manifest copy |
| `build/monad.css` | HTML/CSS — full system |
| `build/monad.js` | HTML/JS — theme + nav |
| `build/ColorPalette.css` | HTML/CSS — tokens only |
| `build/ColorPalette.cs` | Unity — dark |
| `build/ColorPaletteLight.cs` | Unity — light |
| `build/seaborn_palette.py` | Python / matplotlib |
| `build/themes/swiftui/MonadStrata.swift` | SwiftUI — Strata `Color` |
| `build/themes/vscode/` | VS Code / Cursor |
| `build/themes/ghostty/` | Ghostty |
| `build/themes/xcode/` | Xcode editor themes |
| `build/cpp/Monad/` | C++ / Arduino — header-only library (TFT, OLED, e-ink) |
| `build/themes/streamlit/` | Streamlit — `config.toml` + `monad_streamlit.py` helper |
| `build/themes/beamer/` | LaTeX Beamer — `beamerthememonad.sty` + demo deck |
| `terminal/zsh/` | Zsh / Oh My Zsh + Powerlevel10k profile (tracked dotfiles, not compiled) |

```bash
make test           # unit, property, target-language, and browser UI tests
make mutate         # AST mutation testing across changed compiler modules
make check          # format, lint, types, 100% branch coverage, mutate, audit, gitleaks, prose lint
make serve          # localhost:8000
make dev            # build + serve + open
make beamer         # build + compile the Beamer demo deck to monad-demo.pdf
make check-updates  # compare local version.json against GitHub Pages version.json
make clean
make install        # VS Code + Ghostty + Xcode themes
make install-vscode
make install-ghostty
make install-xcode
make install-zsh    # shared Zsh / Powerlevel10k profile → $HOME (backs up existing)
make package-vscode
```

## SwiftUI

Add `build/themes/swiftui/MonadStrata.swift` to the Xcode target.

```swift
Text("Title").foregroundStyle(MonadStrata.textPrimary)
Rectangle().fill(MonadStrata.layer01)
```

Adaptive colors follow system light and dark mode. Shared signal tokens (`info`, `warning`, `start`, `end`, `error`) use fixed hex values. `MonadMotion.durationFast` is `0.080`.

## HTML

```html
<link rel="stylesheet" href="build/monad.css">
<script src="build/monad.js"></script>
```

Dark mode is the default. Set `data-strata="light"` for light mode. Use `data-mn-theme-toggle` on a button to switch modes.

## Unity

```csharp
ColorPalette.Background
ColorPaletteLight.Background
```

## C++ / Arduino

Drop `build/cpp/Monad/` into `~/Documents/Arduino/libraries/` (or a PlatformIO `lib/` directory). Header-only, no STL, `constexpr` throughout — source is 24-bit RGB888 and the helpers fold to literals at compile time.

```cpp
#include <Monad.h>
using namespace monad;

// TFT — Adafruit GFX / TFT_eSPI / LVGL
tft.fillScreen(rgb565(theme::BACKGROUND));
tft.setTextColor(rgb565(theme::TEXT_PRIMARY));
tft.drawRect(0, 0, 100, 20, rgb565(theme::INTERACTIVE));

// SSD1306 OLED — mono() returns true when the colour is closer to white
if (mono(theme::INTERACTIVE)) display.drawPixel(x, y, SSD1306_WHITE);

// Waveshare / GxEPD2 e-ink — invert to get ink-on-paper semantics
uint16_t fg = !mono(theme::TEXT_PRIMARY) ? GxEPD_BLACK : GxEPD_WHITE;
```

Switch theme at compile time: `#define MONAD_LIGHT_THEME` before including `Monad.h`. Motion tokens live in `monad::motion::` (e.g. `DURATION_FAST_MS`, `EASE_OUT`).

## Python

```python
from build.seaborn_palette import apply_dark_theme, CATEGORICAL
apply_dark_theme()
```

## Streamlit

```bash
mkdir -p your_app/.streamlit
cp build/themes/streamlit/config.toml         your_app/.streamlit/config.toml
cp build/themes/streamlit/monad_streamlit.py  your_app/
```

```python
import streamlit as st
from monad_streamlit import apply_monad_theme

st.set_page_config(layout="wide")
apply_monad_theme("dark")        # or "light"
```

`config.toml` sets the native Streamlit `[theme]` block. `apply_monad_theme()` then injects the `--strata-*` variables and Atomos component styles (square corners, mono labels, focus bars, and reduced-motion rules). `get_tokens(mode)` returns the same colors as a dict for Plotly, Altair, or Matplotlib.

## LaTeX Beamer

Copy `build/themes/beamer/beamerthememonad.sty` next to your `.tex` file. Then load the theme:

```latex
\documentclass[aspectratio=169]{beamer}
\usetheme[strata=dark, accent=info]{monad}
```

`strata` selects the dark or light palette. `accent` selects one of the five signals. `\monadaccentcolor{strata-info!50!strata-end}` sets the accent to any xcolor mix. `\monadset{...}` changes these keys between frames. The theme works with pdfLaTeX, XeLaTeX, and LuaLaTeX. `build/themes/beamer/README.md` lists every key and command.

## Samples

| Path |
|---|
| `samples/components.html` |
| `samples/dashboard.html` |
| `samples/motion.html` |

## `colors.json`

- `Default_Colors.General_UI_Colors` — dark carbon ground, ink, and rules
- `Default_Colors.Signal_Colors` — five canonical agnostic signals (`Information`, `Warning`, `Start`, `End`, `Alert`)
- `Light_Mode.General_UI_Colors` — warm paper light ground, ink, and rules
- `Light_Mode.Signal_Text_Colors` — contrast-verified light-mode signal inks

## Typography (CSS)

| Token | Stack |
|---|---|
| `--font-sans` | Helvetica Neue, Helvetica, Arial |
| `--font-mono` | JetBrains Mono, SF Mono, Cascadia Mono, Menlo, Consolas |
| `--font-serif` | Times New Roman, Times, Georgia |

## Submodule / copy

```bash
git submodule add https://github.com/range-et/monad_system.git design-tokens
```

## Versioning and update checks

`version.json` at the repository root defines the release version (`monadVersion`). GitHub Pages publishes this file at `https://range-et.github.io/monad_system/version.json`.

Every consuming repository can check if its local Monad copy is current:

```bash
python3 design-tokens/src/version_check.py --project-dir . --json
```

The script uses only the Python standard library. It compares the local submodule `version.json`, an optional `monad.json` pin in the consuming repository, and the remote GitHub Pages manifest.

```json
{
  "monadVersion": "1.1.0"
}
```

Pass `--strict` in CI to fail the job when an update is available, a `monad.json` pin differs, or the remote check fails. Repositories that copy `build/` files without a submodule can pass `--local-manifest path/to/version.json` or fetch `https://range-et.github.io/monad_system/version.json` directly.

## References

- [SCENESCAPES (uispace.org)](https://uispace.org/) — interface gallery for HUD, terminal, and dashboard layouts.

## Used by

- icarus vendors this repository as `vendor/monad_system`. It compiles the Monad palette into TX16S radio themes. This is the first hardware target.
