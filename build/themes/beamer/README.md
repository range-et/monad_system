# Monad System for LaTeX Beamer

`beamerthememonad.sty` is a Beamer theme. The compiler writes it from `colors.json`.
Do not edit the theme file. Edit `colors.json` and run `make build`.

## Install

Put `beamerthememonad.sty` in the same folder as your `.tex` file.
To use the theme in all decks, copy the file into your local TeX tree:

```bash
mkdir -p "$(kpsewhich -var-value TEXMFHOME)/tex/latex/monad"
cp beamerthememonad.sty "$(kpsewhich -var-value TEXMFHOME)/tex/latex/monad/"
```

## Use

```latex
\documentclass[aspectratio=169]{beamer}
\usetheme[strata=dark, accent=info]{monad}
```

XeLaTeX and LuaLaTeX use Helvetica Neue when the system has it. Other systems get TeX Gyre Heros.
pdfLaTeX uses the `helvet` package. Data text uses Inconsolata.

## Options

Each option is also a key of `\monadset{...}`. Use `\monadset` between frames to change the deck part way through.

| Key | Values | Default |
|---|---|---|
| `strata` | `dark`, `light` | `dark` |
| `accent` | `info`, `warning`, `start`, `end`, `error` | `info` |
| `accent color` | any xcolor expression | none |
| `numbering` | `fraction`, `counter`, `none` | `fraction` |
| `sectionpages` | `true`, `false` | `true` |
| `fonts` | `true`, `false` | `true` |

`\monadaccentcolor{strata-info!50!strata-end}` sets the accent to a mix. The mix follows the active strata.
You can also use your own colour, for example `\monadaccentcolor{estigred}`.

## Colours

The theme defines these xcolor names. They follow the active strata.

- Surfaces: `strata-bg`, `strata-layer-01`, `strata-layer-02`, `strata-layer-03`
- Text: `strata-text-primary`, `strata-text-secondary`, `strata-text-disabled`
- Rules: `strata-border`, `strata-border-subtle`
- Signals: `strata-info`, `strata-warning`, `strata-start`, `strata-end`, `strata-error`
- Fields: `strata-error-field`, `strata-on-error`, `strata-on-signal`
- Theme: `strata-accent`, `strata-highlight`, `strata-texture`

## Commands

- `\monadtag{signal}{text}` sets a small signal field.
- `\monadsignal{signal}{text}` sets text in a signal colour.
- `\monadalert{text}` sets a full-width NASA Red field. Use it for stop-now text only.
- `\monaddata{text}` sets values, IDs and code in the data face.
- `\monadtexture{id}{width}{height}` draws a texture swatch.
- TikZ styles: `monad node`, `monad signal=<signal>`, `monad edge`, `monad accent`.
- pgfplots gets the `monad` cycle list with the five signals.

## Port an existing deck

Remove the old `\usetheme`, `\useoutertheme`, `\usecolortheme` and footline lines.
Add `\usetheme{monad}`. Keep the rest of the preamble.

## Demo

`monad-demo.tex` shows every feature. Its last section has usage notes.
The notes show how each command maps to a role and when to use the error role.
They also give the accent and strata rules, the fonts for each engine, and the steps to port a deck.
Run `make beamer` from the repository root to build `monad-demo.pdf`.
