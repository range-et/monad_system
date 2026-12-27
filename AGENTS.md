# AGENTS.md

This file provides guidance to coding agents (Claude Code, Amp, Cursor, etc.) when working with code in this repository.

## Project Overview

Monad System is a multi-platform design system built from a single source of truth (`colors.json`). A Python compiler transforms color definitions into artifacts for 8+ platforms: CSS/JS (web), Unity C#, Python/Seaborn, VS Code themes, Ghostty terminal themes, Xcode themes, SwiftUI, LaTeX Beamer, and header-only C++/Arduino (TFT, OLED, e-ink).

Core philosophy: "Form follows Function. If it doesn't facilitate a function, delete it."

## Build & Development Commands

```bash
# Create .venv on uv-managed Python 3.15 and install requirements.txt
# (make uses .venv/bin/python when it exists)
make venv

# Build all artifacts (colors.json → build/)
make                    # or: make build

# Build + serve + open browser
make dev

# Run unit, property, and target-language compiler tests
make test               # or: .venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v

# Run AST mutation testing across all 15 compiler modules (>= 90% kill gate)
make mutate             # or: .venv/bin/python -m tests.mutation_runner --min-score 90

# Full verification gate (build + test + mutate + ASD-STE100 prose lint)
make check

# Check local version.json against the published GitHub Pages manifest
make check-updates

# Run a single test
.venv/bin/python -m unittest tests.test_compile_color_pipeline.CompileColorPipelineTests.test_name

# Perception benchmark (needs Python 3.13: TensorFlow has no 3.15 wheels)
make bench-venv         # one time: creates .venv-benchmark
make bench              # build, render, score, aggregate

# Install themes locally (VS Code, Ghostty, Xcode)
make install

# Clean build artifacts
make clean
```

## Architecture

### Compilation Pipeline

```
colors.json → src/compile_color.py → src/templates/*_template.py → build/
```

- `colors.json` — All color definitions (dark default + light overrides)
- `version.json` — Master SemVer manifest published at `https://range-et.github.io/monad_system/version.json`
- `src/compile_color.py` — Main compiler, color math utilities (`_darken`, `_blend`, `_shift_bg`, `_rgba_alpha`), and `prepare_templates()` orchestrator
- `src/version_check.py` — Stdlib-only version checker for consuming repositories and CI
- `src/templates/` — Per-platform generators (css, js, c_sharp, python, vscode, ghostty, xcode, swiftui, cpp, beamer, motion, texture)
- `src/gen_icon.py` — PNG icon generator
- `src/preview_render.py` — Palette visualization renderer
- `build/` — All generated output (17 artifacts across platform subdirectories)

### Four-Tier Design System

| Tier | Role | CSS Scope |
|---|---|---|
| **Strata** | Tokens, theme, context | `--strata-*` custom properties |
| **Monad** | Structural layout, shell | `.monad-*` classes |
| **Atomos** | Primitive components | `.atomos-*` classes |
| **Threshold** | Navigation, transitions | `.threshold-*` classes |

### Key Conventions

- **Check versions first in consuming repos.** Before editing UI code in any repository that depends on Monad, run `python3 <monad-path>/src/version_check.py --project-dir . --json` (or fetch `https://range-et.github.io/monad_system/version.json`). If `status` is `update_available` or `project_mismatch` (`askUserToUpdate: true`), stop and ask the user whether to update Monad or `monad.json` before continuing.
- Components NEVER hardcode hex colors — always use `--strata-*` tokens
- Dark theme is `:root` default; light theme uses `[data-strata="light"]`
- No border-radius, no decorative shadows, no gradients
- No decorative side accent borders (`border-left` or `inset 2px 0 0` box-shadows) on code blocks, notices, cards, tiles, inputs, or navigation items
- No cards inside cards. Keep containment to at most one surface level and separate nested sections with horizontal rules and whitespace.
- Tags pair a 6px status square with plain text (solid red only on errors). Ambient notices use horizontal rules without tinted boxes.
- All transitions use `var(--threshold-fast)` (80ms linear)
- Type follows the NASA Graphics Standards Manual: Helvetica (`--font-sans`), flush left, sentence case. Headings and labels use Helvetica Medium (500). Do not use uppercase letter-spaced labels or overlines.
- Mono font (`--font-mono`) only for data: numeric values, IDs, tokens, code, timestamps
- Chromatic signals stay domain-agnostic (`--strata-info`, `--strata-warning`/`--strata-highlight`, `--strata-start`, `--strata-end`, `--strata-error`). Domain applications (such as climbing waypoints) borrow these canonical signals directly instead of adding domain-specific color categories.
- `ds-*` classes are retired — do not use
- **Status colors follow NASA-discipline restraint.** `--strata-error` is **NASA Red (`#E4002B`, PMS 179)** — saturated and uncompromising, reserved for stop-now signaling. It pairs with `--strata-on-error` (near-white) for high-impact white-on-red warning chrome. Other on-* tokens (on-info, on-success, on-warning) stay near-black because their bases pair better with dark foregrounds. The warning IS the red field — don't dress it up with trims or icons; let the colour and the type do the work.

### Writing voice

All copy follows ASD-STE100 Simplified Technical English. This covers UI text, sample pages, READMEs, code comments, commit messages and agent replies. Load the `asd-ste100` skill (`.agents/skills/asd-ste100/`) before you write or edit copy. Use Strict mode for error messages, procedures and tool descriptions. Use STE-flavored mode for prose. Run `python .agents/skills/asd-ste100/scripts/ste-lint.py <file>` on prose files to catch structural errors.

Do not write in the generic AI voice:

- No "It's not X, it's Y" or "not just X, but also Y" contrast framing. State what the thing is.
- No paired negations ("Never X, never Y.") or slogan fragments ("Nothing moves for its own sake.").
- No marketing adjectives (seamless, robust, powerful, effortless).
- No semicolons. One idea per sentence.

### Testing

Tests (`tests/test_compile_color_pipeline.py`) verify cross-platform color propagation: that tokens from `colors.json` appear correctly in CSS, C#, Python, SwiftUI, VS Code, Ghostty, Xcode, and C++/Arduino output. Tests call `prepare_templates()` and inspect the returned artifact dictionary.

