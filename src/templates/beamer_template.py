"""
LaTeX Beamer theme generator for the Monad System.

Emits three artifacts into ``build/themes/beamer/``:

  1. ``beamerthememonad.sty`` — the theme. Every colour comes from
                               colors.json. Options and ``\\monadset`` keys
                               select the strata (dark or light), the accent
                               signal or any xcolor mix,
                               and the frame numbering.
  2. ``monad-demo.tex``      — a demo deck that shows every theme feature.
  3. ``README.md``           — install and usage notes.

Use:
    \\documentclass[aspectratio=169]{beamer}
    \\usetheme[strata=dark, accent=info]{monad}
"""

import re

# CSS px are 0.75 pt. Texture sizes in colors.json are CSS px.
_PX_TO_PT = 0.75

# Texture IDs that the theme knows how to draw. colors.json entries with
# other IDs are skipped, the same as in the CSS target.
_BEAMER_TEXTURES = ("dot", "hatch-v", "hatch-h", "hatch-x", "hatch-fwd", "hatch-bwd")

_PLACEHOLDER_RE = re.compile(r"<<([a-z0-9_]+)>>")


def _html(hex_color: str) -> str:
    """Return the xcolor HTML model value for ``#RRGGBB``: ``RRGGBB``."""
    return hex_color.lstrip("#").upper()


def _pt(px: float) -> str:
    """Convert CSS px to a TeX pt dimension string, such as ``9pt``."""
    return f"{round(px * _PX_TO_PT, 4):g}pt"


def _fill(template: str, values: dict[str, str]) -> str:
    """Replace every ``<<name>>`` in ``template``. Fail on a missing name."""

    def _sub(match: re.Match[str]) -> str:
        return values[match.group(1)]

    return _PLACEHOLDER_RE.sub(_sub, template)


def _texture_definitions(textures: dict) -> str:
    """Return one ``\\monad@deftexture`` line per drawable texture."""
    lines = []
    for tdef in textures.values():
        tid = tdef.get("id")
        if tid not in _BEAMER_TEXTURES:
            continue
        size_px = tdef.get("radius", 1.5) if tid == "dot" else tdef.get("stroke_width", 1)
        lines.append(f"\\monad@deftexture{{{tid}}}{{{_pt(tdef['spacing'])}}}{{{_pt(size_px)}}}{{{tdef['opacity']}}}")
    return "\n".join(lines)


_THEME_TEMPLATE = r"""% beamerthememonad.sty — Monad System theme for LaTeX Beamer
% Generated from colors.json by src/compile_color.py. Do not edit directly.
%
%   \usetheme[strata=dark, accent=info]{monad}
%
% Options (also keys of \monadset{...}):
%   strata      = dark | light
%   accent      = info | warning | start | end | error
%   accent color= <any xcolor expression>, e.g. strata-info!50!strata-end
%   numbering   = fraction | counter | none
%   sectionpages= true | false
%   fonts       = true | false
\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{beamerthememonad}[2026/12/10 Monad System Beamer theme]

\RequirePackage{iftex}
\RequirePackage{tikz}
\usetikzlibrary{arrows.meta,positioning}

% ── Theme options ────────────────────────────────────────────────────────────
\def\monad@opt@strata{dark}
\def\monad@opt@accent{info}
\def\monad@opt@numbering{fraction}
\def\monad@opt@sectionpages{true}
\def\monad@opt@fonts{true}
\DeclareOptionBeamer{strata}{\def\monad@opt@strata{#1}}
\DeclareOptionBeamer{accent}{\def\monad@opt@accent{#1}}
\DeclareOptionBeamer{numbering}{\def\monad@opt@numbering{#1}}
\DeclareOptionBeamer{sectionpages}{\def\monad@opt@sectionpages{#1}}
\DeclareOptionBeamer{fonts}{\def\monad@opt@fonts{#1}}
\ProcessOptionsBeamer

% ── Palettes (from colors.json) ──────────────────────────────────────────────
% Dark strata: Default_Colors. Signals are the base signal colours.
\definecolor{monad@dark@bg}{HTML}{<<bg_dark>>}
\definecolor{monad@dark@layer-01}{HTML}{<<layer01_dark>>}
\definecolor{monad@dark@layer-02}{HTML}{<<layer02_dark>>}
\definecolor{monad@dark@layer-03}{HTML}{<<layer03_dark>>}
\definecolor{monad@dark@text-primary}{HTML}{<<text_primary_dark>>}
\definecolor{monad@dark@text-secondary}{HTML}{<<text_secondary_dark>>}
\definecolor{monad@dark@text-disabled}{HTML}{<<text_disabled_dark>>}
\definecolor{monad@dark@border}{HTML}{<<border_dark>>}
\definecolor{monad@dark@border-subtle}{HTML}{<<border_subtle_dark>>}
\definecolor{monad@dark@info}{HTML}{<<info>>}
\definecolor{monad@dark@warning}{HTML}{<<warning>>}
\definecolor{monad@dark@start}{HTML}{<<start>>}
\definecolor{monad@dark@end}{HTML}{<<end>>}
\definecolor{monad@dark@error}{HTML}{<<error_text_dark>>}
\definecolor{monad@dark@error-field}{HTML}{<<alert>>}
\definecolor{monad@dark@on-error}{HTML}{<<on_error>>}
\definecolor{monad@dark@on-signal}{HTML}{<<bg_dark>>}
% Light strata: Light_Mode. Signals are the contrast-checked text inks.
\definecolor{monad@light@bg}{HTML}{<<bg_light>>}
\definecolor{monad@light@layer-01}{HTML}{<<layer01_light>>}
\definecolor{monad@light@layer-02}{HTML}{<<layer02_light>>}
\definecolor{monad@light@layer-03}{HTML}{<<layer03_light>>}
\definecolor{monad@light@text-primary}{HTML}{<<text_primary_light>>}
\definecolor{monad@light@text-secondary}{HTML}{<<text_secondary_light>>}
\definecolor{monad@light@text-disabled}{HTML}{<<text_disabled_light>>}
\definecolor{monad@light@border}{HTML}{<<border_light>>}
\definecolor{monad@light@border-subtle}{HTML}{<<border_subtle_light>>}
\definecolor{monad@light@info}{HTML}{<<info_text_light>>}
\definecolor{monad@light@warning}{HTML}{<<warning_text_light>>}
\definecolor{monad@light@start}{HTML}{<<start_text_light>>}
\definecolor{monad@light@end}{HTML}{<<end_text_light>>}
\definecolor{monad@light@error}{HTML}{<<error_text_light>>}
\definecolor{monad@light@error-field}{HTML}{<<alert>>}
\definecolor{monad@light@on-error}{HTML}{<<on_error>>}
\definecolor{monad@light@on-signal}{HTML}{<<layer01_light>>}

\def\monad@palette@dark{}
\def\monad@palette@light{}
\def\monad@tokens{bg,layer-01,layer-02,layer-03,text-primary,text-secondary,text-disabled,border,border-subtle,info,warning,start,end,error,error-field,on-error,on-signal}
\def\monad@signals{info,warning,start,end,error}

% ── Textures (from colors.json, sizes in pt) ─────────────────────────────────
\def\monad@texturelist{}
\newcommand\monad@deftexture[4]{% id, spacing, dot radius or stroke width, opacity
  \@namedef{monad@tex@#1@spacing}{#2}%
  \@namedef{monad@tex@#1@size}{#3}%
  \@namedef{monad@tex@#1@opacity}{#4}%
  \g@addto@macro\monad@texturelist{ #1}}
<<texture_definitions>>

% ── Colour control ───────────────────────────────────────────────────────────
% Public colour names: strata-<token>, strata-highlight, strata-texture,
% strata-accent. They follow the active strata.
\def\monad@strata{dark}
\def\monad@accentexpr{strata-info}

\newcommand\monadstrata[1]{%
  \ifcsname monad@palette@#1\endcsname\else
    \PackageError{beamerthememonad}{Unknown strata `#1'}{Use dark or light.}%
  \fi
  \edef\monad@strata{#1}%
  \@for\monad@tok:=\monad@tokens\do{\colorlet{strata-\monad@tok}{monad@\monad@strata @\monad@tok}}%
  \colorlet{strata-highlight}{strata-warning}%
  \colorlet{strata-texture}{strata-border}%
  \monad@applyaccent}

\newcommand\monadaccent[1]{%
  \monad@ifsignal{#1}{}{%
    \PackageError{beamerthememonad}{Unknown accent `#1'}%
      {Use info, warning, start, end or error. Use \string\monadaccentcolor\space for a mix.}}%
  \def\monad@accentexpr{strata-#1}%
  \monad@applyaccent}

\newcommand\monadaccentcolor[1]{\def\monad@accentexpr{#1}\monad@applyaccent}

\newcommand\monad@ifsignal[1]{%
  \def\monad@found{0}%
  \@for\monad@sig:=\monad@signals\do{\def\monad@arg{#1}\ifx\monad@sig\monad@arg\def\monad@found{1}\fi}%
  \ifnum\monad@found=1 \expandafter\@firstoftwo\else\expandafter\@secondoftwo\fi}

\def\monad@applyaccent{\colorlet{strata-accent}{\monad@accentexpr}\monad@applycolors}

\def\monad@applycolors{%
  \setbeamercolor{normal text}{fg=strata-text-primary,bg=strata-bg}%
  \setbeamercolor{background canvas}{bg=strata-bg}%
  \setbeamercolor{structure}{fg=strata-accent}%
  \setbeamercolor{alerted text}{fg=strata-error}%
  \setbeamercolor{example text}{fg=strata-start}%
  \setbeamercolor{title}{fg=strata-text-primary}%
  \setbeamercolor{subtitle}{fg=strata-text-secondary}%
  \setbeamercolor{author}{fg=strata-text-primary}%
  \setbeamercolor{institute}{fg=strata-text-secondary}%
  \setbeamercolor{date}{fg=strata-text-secondary}%
  \setbeamercolor{titlegraphic}{fg=strata-text-primary}%
  \setbeamercolor{frametitle}{fg=strata-text-primary,bg=}%
  \setbeamercolor{framesubtitle}{fg=strata-text-secondary}%
  \setbeamercolor{section title}{fg=strata-text-primary}%
  \setbeamercolor{section number}{fg=strata-accent}%
  \setbeamercolor{item}{fg=strata-accent}%
  \setbeamercolor{subitem}{fg=strata-text-secondary}%
  \setbeamercolor{block title}{fg=strata-text-primary,bg=strata-layer-02}%
  \setbeamercolor{block body}{fg=strata-text-primary,bg=strata-layer-01}%
  \setbeamercolor{block title example}{fg=strata-start,bg=strata-layer-02}%
  \setbeamercolor{block body example}{fg=strata-text-primary,bg=strata-layer-01}%
  \setbeamercolor{block title alerted}{fg=strata-on-error,bg=strata-error-field}%
  \setbeamercolor{block body alerted}{fg=strata-text-primary,bg=strata-layer-01}%
  \setbeamercolor{footline}{fg=strata-text-secondary}%
  \setbeamercolor{page number in head/foot}{fg=strata-text-secondary}%
  \setbeamercolor{section in toc}{fg=strata-text-primary}%
  \setbeamercolor{subsection in toc}{fg=strata-text-secondary}%
  \setbeamercolor{caption name}{fg=strata-text-secondary}%
  \setbeamercolor{footnote}{fg=strata-text-secondary}%
  \setbeamercolor{footnote mark}{fg=strata-accent}%
  \setbeamercolor{bibliography item}{fg=strata-accent}%
  \setbeamercolor{bibliography entry author}{fg=strata-text-primary}%
  \setbeamercolor{bibliography entry title}{fg=strata-text-primary}%
  \setbeamercolor{bibliography entry location}{fg=strata-text-secondary}%
  \setbeamercolor{bibliography entry note}{fg=strata-text-secondary}%
  % Beamer sets the normal text colour once at \begin{document}. Set it again
  % when the palette changes inside the document.
  \ifx\@onlypreamble\@notprerr\usebeamercolor[fg]{normal text}\fi}

% ── \monadset key interface ──────────────────────────────────────────────────
\newif\ifmonad@sectionpages
\newif\ifmonad@fonts
\def\monad@numbering{fraction}
\pgfkeys{/monad/.cd,
  strata/.code={\monadstrata{#1}},
  accent/.code={\monadaccent{#1}},
  accent color/.code={\monadaccentcolor{#1}},
  numbering/.is choice,
  numbering/fraction/.code={\def\monad@numbering{fraction}},
  numbering/counter/.code={\def\monad@numbering{counter}},
  numbering/none/.code={\def\monad@numbering{none}},
  sectionpages/.is choice,
  sectionpages/true/.code={\monad@sectionpagestrue},
  sectionpages/false/.code={\monad@sectionpagesfalse},
  fonts/.is choice,
  fonts/true/.code={\monad@fontstrue},
  fonts/false/.code={\monad@fontsfalse},
}
\newcommand\monadset[1]{\pgfkeys{/monad/.cd,#1}}

\edef\monad@tmp{\noexpand\monadset{%
  strata=\monad@opt@strata, accent=\monad@opt@accent,
  numbering=\monad@opt@numbering,
  sectionpages=\monad@opt@sectionpages, fonts=\monad@opt@fonts}}
\monad@tmp

% ── Type: Helvetica for text, a monospace face for data ──────────────────────
\ifmonad@fonts
  \ifPDFTeX
    \RequirePackage[T1]{fontenc}
    \RequirePackage[scaled=0.92]{helvet}
    \RequirePackage[varqu,scaled=0.95]{inconsolata}
  \else
    \RequirePackage{fontspec}
    \IfFontExistsTF{Helvetica Neue}{%
      \setsansfont{Helvetica Neue}[BoldFont={Helvetica Neue Medium},
        ItalicFont={Helvetica Neue Italic}, BoldItalicFont={Helvetica Neue Medium Italic}]%
    }{\setsansfont{TeX Gyre Heros}}%
    \setmonofont{Inconsolatazi4}[Extension=.otf, UprightFont=*-Regular, BoldFont=*-Bold, Scale=MatchLowercase]%
  \fi
\fi

\setbeamerfont{title}{size=\huge,series=\bfseries}
\setbeamerfont{subtitle}{size=\large,series=\mdseries}
\setbeamerfont{author}{size=\normalsize}
\setbeamerfont{institute}{size=\small}
\setbeamerfont{date}{size=\footnotesize,family=\ttfamily}
\setbeamerfont{frametitle}{size=\Large,series=\bfseries}
\setbeamerfont{framesubtitle}{size=\small,series=\mdseries}
\setbeamerfont{section title}{size=\huge,series=\bfseries}
\setbeamerfont{section number}{size=\large,family=\ttfamily}
\setbeamerfont{block title}{size=\normalsize,series=\bfseries}
\setbeamerfont{footline}{size=\scriptsize}
\setbeamerfont{page number in head/foot}{size=\scriptsize,family=\ttfamily}
\setbeamerfont{caption}{size=\footnotesize}
\setbeamerfont{footnote}{size=\scriptsize}

% ── Layout ───────────────────────────────────────────────────────────────────
\newlength\monad@margin
\setlength\monad@margin{1.1cm}
\setbeamersize{text margin left=\monad@margin, text margin right=\monad@margin}
\setbeamertemplate{navigation symbols}{}
\setbeamertemplate{blocks}[default]
\setbeamertemplate{caption}[default]
\setbeamertemplate{caption label separator}{\quad}

% Two-digit section numbers, set in the data face.
\def\monad@twodigit#1{\ifnum#1<10 0\fi#1}

% No headline.
\setbeamertemplate{headline}{}

% Frame title: flush left, sentence case, a hairline rule under it.
\setbeamertemplate{frametitle}{%
  \nointerlineskip
  \vskip1.1em
  \vbox{\hsize=\textwidth\raggedright
    {\usebeamercolor[fg]{frametitle}\usebeamerfont{frametitle}\strut\insertframetitle\par}%
    \ifx\insertframesubtitle\@empty\else
      {\usebeamercolor[fg]{framesubtitle}\usebeamerfont{framesubtitle}\insertframesubtitle\par}%
    \fi
    \vskip0.45em
    {\color{strata-border-subtle}\hrule height 0.4pt}}%
  \vskip0.4em}

% Footline: short title left, frame number right in the data face.
\setbeamertemplate{footline}{%
  \hbox to \paperwidth{\hskip\monad@margin
    {\usebeamercolor[fg]{footline}\usebeamerfont{footline}\insertshorttitle}\hfill
    {\usebeamercolor[fg]{page number in head/foot}\usebeamerfont{page number in head/foot}%
      \def\monad@arg{fraction}\ifx\monad@numbering\monad@arg
        \insertframenumber\,/\,\inserttotalframenumber
      \else\def\monad@arg{counter}\ifx\monad@numbering\monad@arg
        \insertframenumber
      \fi\fi}%
    \hskip\monad@margin}%
  \vskip0.75em}

\setbeamertemplate{title page}{%
  \vbox to 0.86\textheight{%
    \vfill
    \begin{minipage}{0.6\textwidth}\raggedright
      {\usebeamercolor[fg]{title}\usebeamerfont{title}\inserttitle\par}%
      \ifx\insertsubtitle\@empty\else
        \vskip0.6em{\usebeamercolor[fg]{subtitle}\usebeamerfont{subtitle}\insertsubtitle\par}%
      \fi
      \vskip2.2em
      {\usebeamercolor[fg]{author}\usebeamerfont{author}\insertauthor\par}%
      \vskip0.2em
      {\usebeamercolor[fg]{institute}\usebeamerfont{institute}\insertinstitute\par}%
      \vskip0.8em
      {\usebeamercolor[fg]{date}\usebeamerfont{date}\insertdate\par}%
    \end{minipage}
    \vfill
    \ifx\inserttitlegraphic\@empty\else
      {\usebeamercolor[fg]{titlegraphic}\inserttitlegraphic\par}%
    \fi}}

\setbeamertemplate{section page}{%
  \vbox to 0.86\textheight{%
    \vfill
    \begin{minipage}{0.6\textwidth}\raggedright
      {\usebeamercolor[fg]{section number}\usebeamerfont{section number}\monad@twodigit{\insertsectionnumber}\par}%
      \vskip0.6em
      {\usebeamercolor[fg]{section title}\usebeamerfont{section title}\insertsectionhead\par}%
    \end{minipage}
    \vfill}}

\AtBeginSection{%
  \ifmonad@sectionpages
    \begin{frame}[plain,noframenumbering]\sectionpage\end{frame}%
  \fi}

% Lists: square accent markers, numbers in the data face.
\setbeamertemplate{itemize item}{\raisebox{0.2em}{\usebeamercolor[fg]{item}\rule{0.38em}{0.38em}}}
\setbeamertemplate{itemize subitem}{\usebeamercolor[fg]{subitem}\textendash}
\setbeamertemplate{itemize subsubitem}{\usebeamercolor[fg]{subitem}\textendash}
\setbeamertemplate{enumerate item}{\usebeamercolor[fg]{item}\ttfamily\insertenumlabel.}
\setbeamertemplate{enumerate subitem}{\usebeamercolor[fg]{subitem}\ttfamily\insertsubenumlabel.}
\setbeamertemplate{description item}{\usebeamercolor[fg]{item}\insertdescriptionitem}

% Table of contents: two-digit numbers, flush left.
\setbeamertemplate{section in toc}{%
  {\usebeamercolor[fg]{item}\ttfamily\monad@twodigit{\inserttocsectionnumber}}\hskip1em\inserttocsection\par}
\setbeamertemplate{subsection in toc}{%
  \hskip2.6em{\usebeamercolor[fg]{subsection in toc}\small\inserttocsubsection\par}}

% ── Drawing helpers ──────────────────────────────────────────────────────────
% \monad@drawtexture{id}{width}{height} draws inside a tikzpicture from (0,0).
\newcommand\monad@drawtexture[3]{%
  \edef\monad@sp{\csname monad@tex@#1@spacing\endcsname}%
  \edef\monad@sz{\csname monad@tex@#1@size\endcsname}%
  \edef\monad@op{\csname monad@tex@#1@opacity\endcsname}%
  \pgfmathsetlengthmacro\monad@w{#2}%
  \pgfmathsetlengthmacro\monad@h{#3}%
  \pgfmathtruncatemacro\monad@nx{ceil(\monad@w/\monad@sp)}%
  \pgfmathtruncatemacro\monad@ny{ceil(\monad@h/\monad@sp)}%
  \begin{scope}
    \clip (0,0) rectangle (\monad@w,\monad@h);
    \csname monad@draw@#1\endcsname
  \end{scope}}
\@namedef{monad@draw@dot}{%
  \foreach \i in {0,...,\monad@nx}{\foreach \j in {0,...,\monad@ny}{%
    \fill[strata-texture,opacity=\monad@op] ({(\i+0.5)*\monad@sp},{(\j+0.5)*\monad@sp}) circle[radius=\monad@sz];}}}
\@namedef{monad@draw@hatch-v}{%
  \foreach \i in {0,...,\monad@nx}{%
    \draw[strata-texture,opacity=\monad@op,line width=\monad@sz] ({(\i+0.5)*\monad@sp},0) -- ++(0,\monad@h);}}
\@namedef{monad@draw@hatch-h}{%
  \foreach \j in {0,...,\monad@ny}{%
    \draw[strata-texture,opacity=\monad@op,line width=\monad@sz] (0,{(\j+0.5)*\monad@sp}) -- ++(\monad@w,0);}}
\@namedef{monad@draw@hatch-x}{\@nameuse{monad@draw@hatch-v}\@nameuse{monad@draw@hatch-h}}
\@namedef{monad@draw@hatch-fwd}{%
  \foreach \i in {-\monad@ny,...,\monad@nx}{%
    \draw[strata-texture,opacity=\monad@op,line width=\monad@sz] ({\i*\monad@sp},0) -- ++(\monad@h,\monad@h);}}
\@namedef{monad@draw@hatch-bwd}{%
  \pgfmathtruncatemacro\monad@nxy{\monad@nx+\monad@ny}%
  \foreach \i in {0,...,\monad@nxy}{%
    \draw[strata-texture,opacity=\monad@op,line width=\monad@sz] ({\i*\monad@sp},0) -- ++(-\monad@h,\monad@h);}}

% \monadtexture{id}{width}{height}: a texture swatch inside the text.
\newcommand\monadtexture[3]{%
  \ifcsname monad@tex@#1@spacing\endcsname\else
    \PackageError{beamerthememonad}{Unknown texture `#1'}{Use one of:\monad@texturelist.}%
  \fi
  \begin{tikzpicture}[baseline=0pt]
    \useasboundingbox (0,0) rectangle (#2,#3);
    \monad@drawtexture{#1}{#2}{#3}
    \draw[strata-border,line width=0.4pt] (0,0) rectangle (#2,#3);
  \end{tikzpicture}}

% \monadtag{signal}{text}: a small signal field with mono text.
\newcommand\monadtag[2]{%
  \monad@ifsignal{#1}{}{\PackageError{beamerthememonad}{Unknown signal `#1'}{Use info, warning, start, end or error.}}%
  \def\monad@arg{#1}\def\monad@err{error}%
  \ifx\monad@arg\monad@err
    \def\monad@tagfill{strata-error-field}\def\monad@tagink{strata-on-error}%
  \else
    \def\monad@tagfill{strata-#1}\def\monad@tagink{strata-on-signal}%
  \fi
  {\setlength\fboxsep{2pt}\colorbox{\monad@tagfill}{\color{\monad@tagink}\ttfamily\scriptsize\strut#2}}}

% \monadsignal{signal}{text}: text in a signal colour.
\newcommand\monadsignal[2]{{\color{strata-#1}#2}}

% \monadalert{text}: a full-width stop-now field. The red field is the warning.
\newcommand\monadalert[1]{%
  \par\noindent{\setlength\fboxsep{0.8em}%
  \colorbox{strata-error-field}{\parbox{\dimexpr\linewidth-2\fboxsep\relax}{\raggedright
    \color{strata-on-error}\bfseries#1}}}\par}

% \monaddata{text}: numeric values, IDs, tokens and code in the data face.
\newcommand\monaddata[1]{{\ttfamily#1}}

% TikZ styles.
\tikzset{
  monad node/.style={draw=strata-border,fill=strata-layer-01,text=strata-text-primary,
    line width=0.4pt,inner sep=6pt,font=\small},
  monad signal/.style={draw=strata-#1,fill=strata-layer-01,text=strata-text-primary,
    line width=0.8pt,inner sep=6pt,font=\small},
  monad edge/.style={draw=strata-text-secondary,line width=0.6pt,-{Stealth[length=5pt]}},
  monad accent/.style={draw=strata-accent,line width=0.8pt},
}

% pgfplots: five signal series and quiet axes, when the deck loads pgfplots.
\AtBeginDocument{%
  \@ifpackageloaded{pgfplots}{%
    \pgfplotscreateplotcyclelist{monad}{%
      {strata-info,line width=1.2pt,mark=none},{strata-warning,line width=1.2pt,mark=none},
      {strata-start,line width=1.2pt,mark=none},{strata-end,line width=1.2pt,mark=none},
      {strata-error,line width=1.2pt,mark=none}}%
    \pgfplotsset{every axis/.append style={
      cycle list name=monad,
      axis line style={strata-border},
      tick style={strata-border},
      major grid style={strata-border-subtle,line width=0.3pt},
      tick label style={font=\scriptsize\ttfamily,text=strata-text-secondary},
      label style={font=\footnotesize,text=strata-text-secondary},
      title style={font=\small\bfseries,text=strata-text-primary},
      legend style={draw=none,fill=none,font=\scriptsize,text=strata-text-primary},
      legend cell align=left}}%
  }{}}

\mode<all>
"""


def create_beamer_theme(
    *,
    bg_dark: str,
    layer01_dark: str,
    layer02_dark: str,
    layer03_dark: str,
    text_primary_dark: str,
    text_secondary_dark: str,
    text_disabled_dark: str,
    border_dark: str,
    border_subtle_dark: str,
    bg_light: str,
    layer01_light: str,
    layer02_light: str,
    layer03_light: str,
    text_primary_light: str,
    text_secondary_light: str,
    text_disabled_light: str,
    border_light: str,
    border_subtle_light: str,
    info: str,
    warning: str,
    start: str,
    end: str,
    alert: str,
    error_text_dark: str,
    info_text_light: str,
    warning_text_light: str,
    start_text_light: str,
    end_text_light: str,
    error_text_light: str,
    textures: dict,
) -> str:
    """Return ``beamerthememonad.sty`` with every colour from colors.json."""
    colors = {
        "bg_dark": bg_dark,
        "layer01_dark": layer01_dark,
        "layer02_dark": layer02_dark,
        "layer03_dark": layer03_dark,
        "text_primary_dark": text_primary_dark,
        "text_secondary_dark": text_secondary_dark,
        "text_disabled_dark": text_disabled_dark,
        "border_dark": border_dark,
        "border_subtle_dark": border_subtle_dark,
        "bg_light": bg_light,
        "layer01_light": layer01_light,
        "layer02_light": layer02_light,
        "layer03_light": layer03_light,
        "text_primary_light": text_primary_light,
        "text_secondary_light": text_secondary_light,
        "text_disabled_light": text_disabled_light,
        "border_light": border_light,
        "border_subtle_light": border_subtle_light,
        "info": info,
        "warning": warning,
        "start": start,
        "end": end,
        "alert": alert,
        "error_text_dark": error_text_dark,
        "info_text_light": info_text_light,
        "warning_text_light": warning_text_light,
        "start_text_light": start_text_light,
        "end_text_light": end_text_light,
        "error_text_light": error_text_light,
        # Warm white on NASA Red, the same pair as --strata-on-error.
        "on_error": layer01_light,
    }
    values = {key: _html(val) for key, val in colors.items()}
    values["texture_definitions"] = _texture_definitions(textures)
    return _fill(_THEME_TEMPLATE, values)


_DEMO_DECK = r"""% monad-demo.tex — demo deck for the Monad System Beamer theme
% Generated by src/compile_color.py. Build: latexmk -xelatex monad-demo.tex
% pdfLaTeX and LuaLaTeX also work.
\documentclass[aspectratio=169]{beamer}
\usetheme[strata=dark, accent=info]{monad}
\usepackage{booktabs}
\usepackage{pgfplots}
\pgfplotsset{compat=1.18}
% \cmd{name} sets a command name in the data face for the usage notes.
\newcommand\cmd[1]{\monaddata{\textbackslash #1}}

\title[Monad System for Beamer]{Monad System for Beamer}
\subtitle{One colour source for slides, code and screens}
\author{Monad System}
\institute{Generated from colors.json}
\date{2026-12-10}

\begin{document}

\begin{frame}[plain,noframenumbering]
  \titlepage
\end{frame}

\begin{frame}{Contents}
  \tableofcontents
\end{frame}

\section{Parametric colour}

\begin{frame}{One source drives every colour}
  \begin{columns}[T]
    \begin{column}{0.46\textwidth}
      \begin{itemize}
        \item You edit \monaddata{colors.json} only.
        \item The compiler writes the theme file.
        \item The deck reads named colours, such as \monaddata{strata-accent}.
        \item A palette change updates every slide on the next build.
      \end{itemize}
    \end{column}
    \begin{column}{0.5\textwidth}
      \centering
      \begin{tikzpicture}[node distance=7mm]
        \node[monad node] (json) {\monaddata{colors.json}};
        \node[monad node, below=of json] (cc) {\monaddata{compile\_color.py}};
        \node[monad signal=info, below=of cc] (sty) {\monaddata{beamerthememonad.sty}};
        \node[monad node, right=8mm of sty] (pdf) {Slides};
        \draw[monad edge] (json) -- (cc);
        \draw[monad edge] (cc) -- (sty);
        \draw[monad edge] (sty) -- (pdf);
      \end{tikzpicture}
    \end{column}
  \end{columns}
\end{frame}

\begin{frame}{Five signals, one accent key}
  \centering
  \begin{tabular}{@{}lll@{}}
    \toprule
    Signal & Key & Use \\
    \midrule
    \monadtag{info}{info}       & \monaddata{accent=info}    & Default structure, links, data \\
    \monadtag{warning}{warning} & \monaddata{accent=warning} & Caution and highlight \\
    \monadtag{start}{start}     & \monaddata{accent=start}   & Origin, go, positive result \\
    \monadtag{end}{end}         & \monaddata{accent=end}     & Completion, terminal state \\
    \monadtag{error}{error}     & \monaddata{accent=error}   & Stop-now only \\
    \bottomrule
  \end{tabular}

  \vskip1.2em
  \raggedright
  Set the accent once in \monaddata{\string\usetheme}, or change it between frames
  with \monaddata{\string\monadset\{accent=end\}}.
\end{frame}

\begin{frame}{Mix your own accent}
  \monaddata{\string\monadaccentcolor} takes any xcolor expression.
  This strip mixes the info and end signals in steps of 10\,\%.

  \vskip1em
  \noindent\foreach \p in {100,90,...,0}{%
    \begin{tikzpicture}
      \fill[strata-info!\p!strata-end] (0,0) rectangle (0.95cm,1.4cm);
      \node[anchor=north west, font=\tiny\ttfamily, text=strata-text-secondary] at (0,-0.05) {\p};
    \end{tikzpicture}\hskip1pt}

  \vskip1em
  The next section uses \monaddata{\string\monadaccentcolor\{strata-info!50!strata-end\}}.
  Watch the bullets and the section number.
\end{frame}

\monadaccentcolor{strata-info!50!strata-end}
\section{Signals}

\begin{frame}{Blocks}
  \begin{columns}[T]
    \begin{column}{0.31\textwidth}
      \begin{block}{Block}
        Layer 02 title on a layer 01 body.
      \end{block}
    \end{column}
    \begin{column}{0.31\textwidth}
      \begin{exampleblock}{Example}
        The start signal marks the title.
      \end{exampleblock}
    \end{column}
    \begin{column}{0.31\textwidth}
      \begin{alertblock}{Alert}
        The title becomes the NASA Red field.
      \end{alertblock}
    \end{column}
  \end{columns}
  \vskip1em
  \begin{enumerate}
    \item Use \alert{alert} for words that need action now.
    \item Use \monadsignal{warning}{the warning signal} for caution.
    \item Use \monadsignal{start}{the start signal} for a good result.
  \end{enumerate}
\end{frame}

\begin{frame}{Stop-now warning}
  \monadalert{Disconnect the supply before you open the panel.}
  \vskip1.2em
  The red field is the warning. Do not add trims or icons to it.
  Use \monaddata{\string\monadalert} once per deck, or less.
\end{frame}

\begin{frame}{Charts take the signal cycle}
  \centering
  \begin{tikzpicture}
    \begin{axis}[width=0.82\textwidth, height=0.56\textheight, grid=major,
        xlabel={Time (s)}, ylabel={Value}, legend pos=outer north east,
        xmin=0, xmax=10, domain=0:10, samples=60]
      \addplot {2+sin(deg(x))};
      \addlegendentry{info}
      \addplot {1+0.3*x};
      \addlegendentry{warning}
      \addplot {3-0.2*x+0.4*cos(deg(2*x))};
      \addlegendentry{start}
      \addplot {0.5+0.05*x^2};
      \addlegendentry{end}
      \addplot {4*exp(-0.4*x)};
      \addlegendentry{error}
    \end{axis}
  \end{tikzpicture}
\end{frame}

\monadset{strata=light, accent=end}
\section{Light strata}

\begin{frame}{The same deck on warm paper}
  \monaddata{\string\monadset\{strata=light\}} changes the palette between two frames.
  The signals change to the light inks. Each ink has a contrast check against the paper.
  \begin{itemize}
    \item Ground: \monaddata{strata-bg}
    \begin{itemize}
      \item Sub-items use the secondary text colour.
    \end{itemize}
    \item Accent here: \monaddata{accent=end}
  \end{itemize}
  \[
    L_{\mathrm{rel}} = 0.2126\,R + 0.7152\,G + 0.0722\,B
  \]
\end{frame}

\begin{frame}{Textures from colors.json}
  \centering
  \begin{tabular}{@{}cccccc@{}}
    \monadtexture{dot}{1.6cm}{1.6cm} &
    \monadtexture{hatch-v}{1.6cm}{1.6cm} &
    \monadtexture{hatch-h}{1.6cm}{1.6cm} &
    \monadtexture{hatch-x}{1.6cm}{1.6cm} &
    \monadtexture{hatch-fwd}{1.6cm}{1.6cm} &
    \monadtexture{hatch-bwd}{1.6cm}{1.6cm} \\[2pt]
    \monaddata{\scriptsize dot} & \monaddata{\scriptsize hatch-v} & \monaddata{\scriptsize hatch-h} &
    \monaddata{\scriptsize hatch-x} & \monaddata{\scriptsize hatch-fwd} & \monaddata{\scriptsize hatch-bwd} \\
  \end{tabular}

  \vskip1.2em
  \raggedright
  Use \monaddata{\string\monadtexture\{hatch-x\}\{3cm\}\{2cm\}} for a hatched area in a figure.
\end{frame}

\monadset{strata=dark, accent=start}
\section{Use the theme}

\begin{frame}[fragile]{Preamble}
\begin{verbatim}
\documentclass[aspectratio=169]{beamer}
\usetheme[strata=dark, accent=info]{monad}

% Between frames:
\monadset{strata=light, accent=end}
\monadaccentcolor{strata-info!50!strata-end}
\end{verbatim}
  \vskip0.6em
  Other keys: \monaddata{numbering=fraction|counter|none},
  \monaddata{sectionpages=true|false} and \monaddata{fonts=true|false}.
\end{frame}

\begin{frame}{Write roles, not colours}
  \small
  \begin{tabular}{@{}lll@{}}
    \toprule
    You write & Role & Result \\
    \midrule
    Body text & \monaddata{text-primary} & Main ink of the strata \\
    \cmd{alert\{...\}} & \monaddata{error} & Stop-now ink \\
    \monaddata{alertblock} & \monaddata{error-field} & Title on the stop-now field \\
    \monaddata{exampleblock} & \monaddata{start} & Title in the start ink \\
    \monaddata{block} & \monaddata{layer-02}, \monaddata{layer-01} & Quiet surfaces \\
    Bullets, numbers, contents & \monaddata{accent} & Follows the \monaddata{accent} key \\
    \cmd{monadsignal\{role\}\{...\}} & the role you name & Text in that role \\
    \cmd{monadtag\{role\}\{...\}} & the role you name & Small field with data text \\
    pgfplots series & five roles in order & info, warning, start, end, error \\
    \bottomrule
  \end{tabular}

  \vskip0.8em
  Name a role, such as \monaddata{strata-warning}. Do not write hex values or names such as \monaddata{red}.
  The theme sets the ink for each strata.
\end{frame}

\begin{frame}{Emphasis is not an alarm}
  \begin{itemize}
    \item \cmd{alert} uses the error role. On these slides, error means \alert{stop now}.
    \item For emphasis, use \textbf{bold} or \cmd{monadsignal\{warning\}\{...\}}.
    \item Use \cmd{alert}, \monaddata{alertblock} and \cmd{monadalert} only for an action that the audience must do now.
    \item Use one alarm on a slide, or none.
    \item Use \monaddata{start} for a good result and \monaddata{end} for a completed state.
    \item Colour is never the only signal. Write the word too, for example \monadtag{warning}{warning} caution.
  \end{itemize}
\end{frame}

\begin{frame}{Accent rules}
  \begin{itemize}
    \item \monaddata{accent=<role>} colours the bullets, list numbers, contents numbers and section numbers.
    \item Use one accent for each section. Change it with \cmd{monadset\{accent=end\}} before \cmd{section}.
    \item \cmd{monadaccentcolor\{...\}} takes any xcolor expression. It is an escape hatch outside the roles.
    \begin{itemize}
      \item A mix of roles, such as \monaddata{strata-info!50!strata-end}, follows the strata.
      \item A fixed colour, such as \monaddata{estigred}, does not follow the strata. Check its contrast on dark and on light.
    \end{itemize}
    \item \monaddata{accent=error} makes all structure red. Use it only for a deck about a failure.
  \end{itemize}
\end{frame}

\begin{frame}{Strata changes}
  \begin{itemize}
    \item Put \cmd{monadset\{strata=light\}} between two frames. Do not put it inside a frame.
    \item Put it before \cmd{section} if the section page must use the new strata.
    \item The roles change to the light inks. Each light ink has a contrast check against the paper.
    \item Images and screenshots do not change. Use a version of each image for each strata, or use a neutral image.
    \item TikZ and pgfplots use the \monaddata{strata-*} names, so figures change with the strata.
  \end{itemize}
\end{frame}

\begin{frame}{Engines and fonts}
  \small
  \begin{tabular}{@{}lll@{}}
    \toprule
    Engine & Text face & Data face \\
    \midrule
    XeLaTeX, LuaLaTeX & Helvetica Neue, or TeX Gyre Heros if not installed & Inconsolata \\
    pdfLaTeX & Nimbus Sans (\monaddata{helvet}) & Inconsolata \\
    \bottomrule
  \end{tabular}

  \vskip0.8em
  \begin{itemize}
    \item Headings use Helvetica Neue Medium. pdfLaTeX has no medium weight, so headings use bold.
    \item \monaddata{fonts=false} keeps your own fonts. Set them after \cmd{usetheme}.
    \item Maths uses the Beamer default faces. Digits in formulas use Computer Modern.
    \item Use \cmd{monaddata} for numbers, IDs, units, tokens and code.
  \end{itemize}
\end{frame}

\begin{frame}{Frames and text}
  \begin{itemize}
    \item Run LaTeX two times, or use \monaddata{latexmk}. The total in \monaddata{4\,/\,10} comes from the first run.
    \item \monaddata{[plain]} removes the footline. Use it for the title frame and for full-page figures.
    \item \monaddata{[noframenumbering]} keeps a frame out of the count. Section pages use it.
    \item \monaddata{sectionpages=false} removes the automatic section pages.
    \item A frame with \monaddata{verbatim} needs \monaddata{[fragile]}.
    \item Write titles in sentence case. Keep text flush left. Do not use capitals for labels.
  \end{itemize}
\end{frame}

\begin{frame}[fragile]{Port an existing deck}
  Remove these lines from the old preamble:
\begin{verbatim}
\usetheme{Rochester}
\useoutertheme{infolines}
\usecolortheme[named=estigred]{structure}
\setbeamertemplate{footline}[frame number]
\end{verbatim}
  Add the theme. Keep \monaddata{babel}, \monaddata{fontspec}, \monaddata{biblatex} and your own commands:
\begin{verbatim}
\usetheme[strata=light]{monad}
\monadaccentcolor{estigred}   % optional: institution colour
\end{verbatim}
\end{frame}

\begin{frame}[plain,noframenumbering]
  \vfill
  {\usebeamerfont{section title}End of deck\par}
  \vskip0.8em
  {\color{strata-text-secondary}Edit colors.json, then run make build.\par}
  \vfill
\end{frame}

\end{document}
"""


def create_beamer_demo() -> str:
    """Return ``monad-demo.tex``, a deck that shows every theme feature."""
    return _DEMO_DECK


def create_beamer_readme() -> str:
    """Return the README for the Beamer theme folder."""
    return r"""# Monad System for LaTeX Beamer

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
"""
