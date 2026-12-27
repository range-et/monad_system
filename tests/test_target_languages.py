"""Syntax, schema, and compiler verification tests for all target languages."""

import ast
import io
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import types
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import compile_color as cc

HEX6_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
HEX6_OR_8_RE = re.compile(r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")


def _load_colors():
    with open(REPO_ROOT / "colors.json", encoding="utf-8") as fh:
        return json.load(fh)


def _strict_json_loads(raw_text):
    """Parse JSON and fail if any object contains duplicate keys."""

    def _no_dupes(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"Duplicate JSON key: {key!r}")
            out[key] = value
        return out

    return json.loads(raw_text, object_pairs_hook=_no_dupes)


class PythonGeneratedArtifactsTests(unittest.TestCase):
    """Verify generated Python modules parse, import, and run."""

    colors: dict[str, Any]
    outputs: dict[str, Any]

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)

    def _exec_seaborn_module(self):
        code = self.outputs["python"] + self.outputs["texture_python"] + self.outputs["motion_python"]
        tree = ast.parse(code, filename="seaborn_palette.py")
        compiled = compile(tree, filename="seaborn_palette.py", mode="exec")

        saved_modules = {}
        injected = []
        try:
            import matplotlib.colors
            import matplotlib.pyplot  # noqa: F401
        except ImportError:
            mpl_mod: Any = types.ModuleType("matplotlib")
            colors_mod: Any = types.ModuleType("matplotlib.colors")
            pyplot_mod: Any = types.ModuleType("matplotlib.pyplot")

            class _FakeCmap:
                def __init__(self, colors, name="cmap"):
                    self.colors = list(colors)
                    self.name = name

                @classmethod
                def from_list(cls, name, colors):
                    return cls(colors, name=name)

            colors_mod.LinearSegmentedColormap = _FakeCmap
            colors_mod.ListedColormap = _FakeCmap
            pyplot_mod.rcParams = {}
            mpl_mod.colors = colors_mod
            mpl_mod.pyplot = pyplot_mod

            for name, mod in (
                ("matplotlib", mpl_mod),
                ("matplotlib.colors", colors_mod),
                ("matplotlib.pyplot", pyplot_mod),
            ):
                saved_modules[name] = sys.modules.get(name)
                sys.modules[name] = mod
                injected.append(name)

        try:
            ns: dict[str, Any] = {"__name__": "seaborn_palette"}
            exec(compiled, ns)
            return ns
        finally:
            for name in injected:
                prev = saved_modules[name]
                if prev is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = prev

    def test_seaborn_palette_executes_all_helpers_and_validates_hex_tokens(self):
        ns = self._exec_seaborn_module()

        for table_name in ("PALETTE_DARK", "PALETTE_LIGHT", "SIGNAL_COLORS", "STATUS_COLORS"):
            table = ns[table_name]
            self.assertIsInstance(table, dict)
            self.assertGreater(len(table), 0)
            for key, val in table.items():
                self.assertRegex(val, HEX6_RE, f"{table_name}[{key!r}] invalid hex: {val!r}")

        self.assertEqual(len(ns["CATEGORICAL"]), 5)
        for item in ns["CATEGORICAL"]:
            self.assertRegex(item, HEX6_RE)

        seq_dark = ns["make_sequential_cmap"](dark=True)
        seq_light = ns["make_sequential_cmap"](dark=False)
        div_cmap = ns["make_diverging_cmap"]()
        status_cmap = ns["make_status_cmap"]()
        self.assertNotEqual(seq_dark.name, "")
        self.assertNotEqual(seq_light.name, "")
        self.assertIsNotNone(div_cmap)
        self.assertIsNotNone(status_cmap)

        class _FakePatch:
            def __init__(self):
                self.facecolor = None
                self.hatch = None
                self.edgecolor = None

            def set_facecolor(self, c):
                self.facecolor = c

            def set_hatch(self, h):
                self.hatch = h

            def set_edgecolor(self, c):
                self.edgecolor = c

        class _FakeFig:
            def __init__(self):
                self.patch = _FakePatch()

        class _FakeAx:
            def __init__(self):
                self.facecolor = None

            def set_facecolor(self, c):
                self.facecolor = c

        fig, ax = _FakeFig(), _FakeAx()
        ns["apply_dark_theme"](fig, ax)
        self.assertEqual(fig.patch.facecolor, ns["PALETTE_DARK"]["bg"])
        self.assertEqual(ax.facecolor, ns["PALETTE_DARK"]["layer_01"])

        ns["apply_light_theme"](fig, ax)
        self.assertEqual(fig.patch.facecolor, ns["PALETTE_LIGHT"]["bg"])
        self.assertEqual(ax.facecolor, ns["PALETTE_LIGHT"]["layer_01"])

        for tid, hatch_ch in ns["TEXTURE_HATCHES"].items():
            patch = _FakePatch()
            ns["apply_texture"]([patch], tid, color="#123456")
            expected_density = ns["TEXTURE_PARAMS"][tid]["density"]
            self.assertEqual(patch.hatch, hatch_ch * expected_density)
            self.assertEqual(patch.edgecolor, "#123456")

        self.assertEqual(
            set(ns["MOTION_DURATIONS"].keys()),
            {"fast", "base", "slow", "slower"},
        )
        self.assertAlmostEqual(ns["MOTION_DURATIONS"]["fast"], 0.080)
        self.assertIsNone(ns["MOTION_EASINGS"]["linear"])
        self.assertEqual(ns["MOTION_EASINGS"]["ease_out"], (0.16, 1.0, 0.3, 1.0))

    def test_streamlit_helper_executes_and_emits_balanced_css(self):
        code = self.outputs["streamlit_helper"]
        tree = ast.parse(code, filename="monad_streamlit.py")
        compiled = compile(tree, filename="monad_streamlit.py", mode="exec")

        calls = []
        st_stub: Any = types.ModuleType("streamlit")

        def _fake_markdown(body, unsafe_allow_html=False):
            calls.append((body, unsafe_allow_html))

        st_stub.markdown = _fake_markdown
        prev = sys.modules.get("streamlit")
        sys.modules["streamlit"] = st_stub
        try:
            ns: dict[str, Any] = {"__name__": "monad_streamlit"}
            exec(compiled, ns)

            ns["apply_monad_theme"]("dark")
            ns["apply_monad_theme"]("light")
            self.assertEqual(len(calls), 2)

            dark_css, dark_allow = calls[0]
            light_css, light_allow = calls[1]
            self.assertTrue(dark_allow)
            self.assertTrue(light_allow)
            self.assertIn("<style>", dark_css)
            self.assertIn("</style>", dark_css)
            self.assertNotIn("{{", dark_css)
            self.assertNotIn("}}", dark_css)
            self.assertEqual(dark_css.count("{"), dark_css.count("}"))
            self.assertEqual(light_css.count("{"), light_css.count("}"))

            bg_dark = self.colors["Default_Colors"]["General_UI_Colors"]["Background"]["hex"]
            bg_light = self.colors["Light_Mode"]["General_UI_Colors"]["Background"]["hex"]
            self.assertIn(f"--strata-background: {bg_dark};", dark_css)
            self.assertIn(f"--strata-background: {bg_light};", light_css)

            with self.assertRaises(ValueError):
                ns["apply_monad_theme"]("invalid")

            dark_tokens = ns["get_tokens"]("dark")
            light_tokens = ns["get_tokens"]("light")
            self.assertEqual(dark_tokens["background"], bg_dark)
            self.assertEqual(light_tokens["background"], bg_light)
            self.assertEqual(
                light_tokens["interactive"],
                self.colors["Light_Mode"]["Signal_Text_Colors"]["Information_Text"]["hex"],
            )
        finally:
            if prev is None:
                sys.modules.pop("streamlit", None)
            else:
                sys.modules["streamlit"] = prev


class JavaScriptRuntimeTests(unittest.TestCase):
    """Verify generated monad.js syntax and DOM behavior in Node.js."""

    colors: dict[str, Any]
    outputs: dict[str, Any]
    node_bin: str | None

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)
        cls.node_bin = shutil.which("node")

    def test_monad_js_passes_node_syntax_check_and_dom_behavioral_harness(self):
        js_code = self.outputs["js"]
        self.assertIn("'use strict';", js_code)
        self.assertEqual(js_code.count("{"), js_code.count("}"))
        self.assertEqual(js_code.count("("), js_code.count(")"))

        if not self.node_bin:
            if os.environ.get("MONAD_REQUIRE_TOOLCHAINS") in {"linux", "all"}:
                self.fail("node runtime is required in CI but not found on PATH")
            self.skipTest("node runtime is not installed")

        harness = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const jsSource = fs.readFileSync(process.argv[2], 'utf8');

function makeElement(tag, id = '') {
  const attrs = new Map();
  const classes = new Set();
  const listeners = new Map();
  return {
    tagName: tag.toUpperCase(),
    id,
    dataset: {},
    style: {},
    className: '',
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      contains(c) { return classes.has(c); },
      toggle(c) {
        if (classes.has(c)) { classes.delete(c); return false; }
        classes.add(c); return true;
      }
    },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.has(k) ? attrs.get(k) : null; },
    removeAttribute(k) { attrs.delete(k); },
    addEventListener(ev, fn) {
      if (!listeners.has(ev)) listeners.set(ev, []);
      listeners.get(ev).push(fn);
    },
    dispatch(ev, payload = {}) {
      (listeners.get(ev) || []).forEach(fn => fn(payload));
    },
    contains(target) { return target === this; },
    appendChild(child) { this._appended = child; }
  };
}

const root = makeElement('html');
const body = makeElement('body');
const themeBtn = makeElement('button');
const navBtn = makeElement('button');
const navEl = makeElement('nav');
const railBtn = makeElement('button');
const railEl = makeElement('aside');
const overlayEl = makeElement('div');

const storage = new Map();
const docListeners = new Map();
const winListeners = new Map();

const selectorMap = {
  '[data-mn-theme-toggle]': [themeBtn],
  '[data-mn-threshold-toggle]': [navBtn],
  '[data-mn-threshold-nav]': [navEl],
  '[data-mn-rail-toggle]': [railBtn],
  '[data-mn-rail]': [railEl],
  '[data-mn-rail-overlay]': [overlayEl],
};

const document = {
  readyState: 'complete',
  documentElement: root,
  body,
  createElement: makeElement,
  querySelectorAll(sel) { return selectorMap[sel] || []; },
  querySelector(sel) { return (selectorMap[sel] || [])[0] || null; },
  addEventListener(ev, fn) {
    if (!docListeners.has(ev)) docListeners.set(ev, []);
    docListeners.get(ev).push(fn);
  }
};

const window = {
  innerWidth: 800,
  matchMedia() { return { matches: false }; },
  addEventListener(ev, fn) {
    if (!winListeners.has(ev)) winListeners.set(ev, []);
    winListeners.get(ev).push(fn);
  }
};

const localStorage = {
  getItem(k) { return storage.has(k) ? storage.get(k) : null; },
  setItem(k, v) { storage.set(k, String(v)); }
};

vm.runInNewContext(jsSource, { window, document, localStorage });

assert.strictEqual(window.MN.motion.duration.fast, 80);
assert.strictEqual(window.MN.motion.duration.base, 160);
assert.strictEqual(window.MN.motion.duration.slow, 280);
assert.strictEqual(window.MN.motion.duration.slower, 440);
assert.strictEqual(window.MN.motion.easing.linear, 'linear');
assert.strictEqual(window.MN.motion.easing.easeOut, 'cubic-bezier(0.16, 1, 0.3, 1)');

assert.strictEqual(themeBtn.getAttribute('aria-pressed'), 'false');
themeBtn.dispatch('click');
assert.strictEqual(root.dataset.strata, 'light');
assert.strictEqual(storage.get('mn-strata'), 'light');
assert.strictEqual(themeBtn.getAttribute('aria-pressed'), 'true');
themeBtn.dispatch('click');
assert.strictEqual(root.dataset.strata, 'dark');
assert.strictEqual(themeBtn.getAttribute('aria-pressed'), 'false');

assert.strictEqual(navBtn.getAttribute('aria-expanded'), 'false');
navBtn.dispatch('click');
assert.strictEqual(navEl.classList.contains('is-open'), true);
assert.strictEqual(navBtn.getAttribute('aria-expanded'), 'true');
assert.strictEqual(navEl.getAttribute('aria-hidden'), 'false');
(docListeners.get('keydown') || []).forEach(fn => fn({ key: 'Escape' }));
assert.strictEqual(navEl.classList.contains('is-open'), false);
assert.strictEqual(navBtn.getAttribute('aria-expanded'), 'false');

railBtn.dispatch('click');
assert.strictEqual(railEl.classList.contains('is-open'), true);
assert.strictEqual(overlayEl.classList.contains('is-visible'), true);
assert.strictEqual(body.style.overflow, 'hidden');
window.innerWidth = 1280;
(winListeners.get('resize') || []).forEach(fn => fn());
assert.strictEqual(railEl.classList.contains('is-open'), false);
assert.strictEqual(railEl.getAttribute('aria-hidden'), null);
assert.strictEqual(navEl.getAttribute('aria-hidden'), null);
assert.strictEqual(body.style.overflow, '');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js_path = os.path.join(tmp, "monad.js")
            harness_path = os.path.join(tmp, "harness.js")
            with open(js_path, "w", encoding="utf-8") as fh:
                fh.write(js_code)
            with open(harness_path, "w", encoding="utf-8") as fh:
                fh.write(harness)

            syntax_proc = subprocess.run(
                [self.node_bin, "--check", js_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(syntax_proc.returncode, 0, syntax_proc.stderr)

            run_proc = subprocess.run(
                [self.node_bin, harness_path, js_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(run_proc.returncode, 0, run_proc.stderr)


class CssAndSvgGrammarTests(unittest.TestCase):
    """Verify CSS syntax, token isolation, design rules, and inline SVG masks."""

    colors: dict[str, Any]
    outputs: dict[str, Any]

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)

    @staticmethod
    def _strip_css_comments(css_text):
        return re.sub(r"/\*.*?\*/", "", css_text, flags=re.DOTALL)

    def test_css_files_have_balanced_delimiters_and_no_interpolation_leaks(self):
        for key in ("css_tokens", "css_library"):
            css = self.outputs[key]
            clean = self._strip_css_comments(css)
            self.assertEqual(clean.count("{"), clean.count("}"), f"Unbalanced braces in {key}")
            self.assertEqual(clean.count("("), clean.count(")"), f"Unbalanced parens in {key}")
            for leak in ("None", "NaN", "undefined", "{{", "}}"):
                self.assertNotIn(leak, clean, f"Interpolation leak {leak!r} in {key}")

    def test_monad_css_resolves_all_required_var_references(self):
        clean = self._strip_css_comments(self.outputs["css_library"])
        declared = set(re.findall(r"(--[a-zA-Z0-9_-]+)\s*:", clean))
        bare_refs = set(re.findall(r"var\(\s*(--[a-zA-Z0-9_-]+)\s*\)", clean))
        unresolved = bare_refs - declared
        self.assertEqual(
            unresolved,
            set(),
            f"monad.css references undeclared CSS custom properties: {sorted(unresolved)}",
        )

    def test_monad_css_enforces_zero_hardcoded_component_hexes_and_square_geometry(self):
        clean = self._strip_css_comments(self.outputs["css_library"])

        # Strip inline data:image/svg+xml strings first so %23 or XML attributes do not interfere.
        no_svg = re.sub(r'url\("data:image/svg\+xml,[^"]+"\)', "url(svg)", clean)
        stray_declarations = []
        for prop, val in re.findall(r"([a-zA-Z_-][a-zA-Z0-9_-]*)\s*:\s*([^;{}]+);", no_svg):
            if prop.startswith("--"):
                continue
            if re.search(r"#[0-9A-Fa-f]{3,8}\b", val):
                stray_declarations.append(f"{prop}: {val.strip()}")

        self.assertEqual(
            stray_declarations,
            [],
            f"Standard CSS properties contain hardcoded hex literals: {stray_declarations}",
        )

        self.assertEqual(re.findall(r"\.ds-[a-zA-Z0-9_-]+", clean), [])

        radii = [m.strip() for m in re.findall(r"border-radius\s*:\s*([^;]+);", clean)]
        for r_val in radii:
            self.assertIn(
                r_val,
                {"0", "0 !important", "0px"},
                f"Non-zero border-radius breaks Monad geometry rule: {r_val!r}",
            )

    def test_embedded_svg_texture_data_uris_parse_as_valid_xml(self):
        css = self.outputs["css_library"]
        uris = re.findall(r'url\("data:image/svg\+xml,([^"]+)"\)', css)
        self.assertEqual(len(uris), 12)
        for encoded_svg in uris:
            raw_svg = urllib.parse.unquote(encoded_svg)
            root = ET.fromstring(raw_svg)
            self.assertTrue(root.tag.endswith("svg"), f"Unexpected SVG root tag: {root.tag}")
            width = float(root.attrib["width"])
            height = float(root.attrib["height"])
            self.assertGreater(width, 0)
            self.assertEqual(width, height)
            self.assertEqual(root.attrib["viewBox"], f"0 0 {root.attrib['width']} {root.attrib['height']}")
            self.assertGreater(len(list(root)), 0)


class JsonTomlXmlPlistGhosttyTests(unittest.TestCase):
    """Verify strict parsing and internal references across theme data formats."""

    colors: dict[str, Any]
    outputs: dict[str, Any]

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)

    def test_all_json_artifacts_parse_without_duplicate_keys(self):
        json_keys = (
            "vscode_pkg",
            "vscode_dark",
            "vscode_light",
            "drawio_styles_json",
            "sublime_dark_scheme",
            "sublime_light_scheme",
            "sublime_dark_theme",
            "sublime_light_theme",
        )
        for key in json_keys:
            parsed = _strict_json_loads(self.outputs[key])
            self.assertIsInstance(parsed, dict, f"{key} must parse to a JSON object")

    def test_vscode_themes_contain_only_valid_hex_colors(self):
        for key in ("vscode_dark", "vscode_light"):
            theme = _strict_json_loads(self.outputs[key])
            self.assertIn("colors", theme)
            self.assertIn("tokenColors", theme)
            for ui_key, color_val in theme["colors"].items():
                self.assertRegex(
                    color_val,
                    HEX6_OR_8_RE,
                    f"{key} colors[{ui_key!r}] invalid hex: {color_val!r}",
                )
            for rule in theme["tokenColors"]:
                settings = rule.get("settings", {})
                for field in ("foreground", "background"):
                    if field in settings:
                        self.assertRegex(
                            settings[field],
                            HEX6_OR_8_RE,
                            f"{key} token rule {rule.get('name')!r} {field} invalid hex",
                        )

    def test_sublime_schemes_and_themes_resolve_all_var_references(self):
        var_ref_re = re.compile(r"var\(([a-zA-Z0-9_]+)\)")
        for key in (
            "sublime_dark_scheme",
            "sublime_light_scheme",
            "sublime_dark_theme",
            "sublime_light_theme",
        ):
            raw = self.outputs[key]
            doc = _strict_json_loads(raw)
            variables = doc.get("variables", {})
            self.assertGreater(len(variables), 0)
            for var_name, hex_val in variables.items():
                self.assertRegex(hex_val, HEX6_RE, f"{key} variable {var_name!r} invalid hex")

            referenced = set(var_ref_re.findall(raw))
            missing = referenced - set(variables.keys())
            self.assertEqual(
                missing,
                set(),
                f"{key} references undefined Sublime variables: {sorted(missing)}",
            )

    def test_sublime_texture_pngs_match_spacing_and_contain_alpha_strokes(self):
        pngs = self.outputs["sublime_texture_pngs"]
        textures = self.colors["Textures"]
        self.assertEqual(len(pngs), len(textures))
        for tdef in textures.values():
            tid = tdef["id"]
            spacing = round(tdef["spacing"])
            self.assertIn(tid, pngs)
            raw_bytes = pngs[tid]
            self.assertTrue(raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
            img = Image.open(io.BytesIO(raw_bytes))
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, (spacing, spacing))
            alphas = img.tobytes()[3::4]
            self.assertTrue(any(a > 0 for a in alphas), f"{tid}.png has no inked pixels")
            self.assertTrue(any(a == 0 for a in alphas), f"{tid}.png has no transparent pixels")

    def test_streamlit_toml_configs_parse_and_follow_streamlit_schema(self):
        expected_cases = (
            ("streamlit_config", "dark"),
            ("streamlit_config_light", "light"),
        )
        color_fields = (
            "primaryColor",
            "backgroundColor",
            "secondaryBackgroundColor",
            "textColor",
            "linkColor",
            "borderColor",
            "codeBackgroundColor",
        )
        for key, expected_base in expected_cases:
            doc = tomllib.loads(self.outputs[key])
            self.assertIn("theme", doc)
            theme = doc["theme"]
            self.assertEqual(theme["base"], expected_base)
            self.assertEqual(theme["baseRadius"], "none")
            self.assertIs(theme["showWidgetBorder"], True)
            for field in color_fields:
                self.assertRegex(theme[field], HEX6_RE, f"{key} theme.{field} invalid hex")

            sidebar = theme["sidebar"]
            for field in ("backgroundColor", "secondaryBackgroundColor", "textColor", "borderColor"):
                self.assertRegex(sidebar[field], HEX6_RE, f"{key} sidebar.{field} invalid hex")

    def test_xcode_plists_parse_and_normalize_rgba_floats(self):
        plutil_bin = shutil.which("plutil")
        for key, mode_key in (("xcode_dark", "Default_Colors"), ("xcode_light", "Light_Mode")):
            raw_bytes = self.outputs[key].encode("utf-8")
            doc = plistlib.loads(raw_bytes)
            self.assertIn("DVTSourceTextSyntaxColors", doc)
            self.assertIn("DVTSourceTextSyntaxFonts", doc)

            color_strings = [val for k, val in doc.items() if isinstance(val, str)] + list(
                doc["DVTSourceTextSyntaxColors"].values()
            )
            self.assertGreater(len(color_strings), 30)

            for c_str in color_strings:
                parts = c_str.split()
                self.assertEqual(len(parts), 4, f"Invalid Xcode color tuple in {key}: {c_str!r}")
                floats = [float(p) for p in parts]
                for comp in floats[:3]:
                    self.assertGreaterEqual(comp, 0.0)
                    self.assertLessEqual(comp, 1.0)
                self.assertEqual(floats[3], 1.0)

            expected_bg = self.colors[mode_key]["General_UI_Colors"]["Background"]["hex"].lstrip("#")
            exp_rgb = [int(expected_bg[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
            got_rgb = [float(p) for p in doc["DVTSourceTextBackground"].split()[:3]]
            for exp_c, got_c in zip(exp_rgb, got_rgb, strict=False):
                self.assertAlmostEqual(exp_c, got_c, places=3)

            if plutil_bin:
                with tempfile.NamedTemporaryFile(suffix=".xccolortheme", delete=False) as tf:
                    tf.write(raw_bytes)
                    tmp_path = tf.name
                try:
                    proc = subprocess.run(
                        [plutil_bin, "-lint", tmp_path],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                finally:
                    os.unlink(tmp_path)

    def test_drawio_xml_and_json_contain_valid_hex_colors(self):
        color_attr_re = re.compile(r"(?:fillColor|strokeColor|fontColor)=([#a-zA-Z0-9]+)")
        styles_doc = _strict_json_loads(self.outputs["drawio_styles_json"])
        for mode in ("dark", "light"):
            for token, style_str in styles_doc[mode].items():
                for val in color_attr_re.findall(style_str):
                    if val != "none":
                        self.assertRegex(val, HEX6_RE, f"drawio {mode} {token}: invalid {val!r}")

        sheet_root = ET.fromstring(self.outputs["drawio_stylesheet"])
        for add_el in sheet_root.findall(".//add[@value]"):
            if add_el.get("as") in {"fillColor", "strokeColor", "fontColor"}:
                val = add_el.get("value", "")
                if val != "none":
                    self.assertRegex(val, HEX6_RE)

        diagram_root = ET.fromstring(self.outputs["drawio_example"])
        for cell in diagram_root.iter("mxCell"):
            style_str = cell.get("style", "")
            for val in color_attr_re.findall(style_str):
                if val != "none":
                    self.assertRegex(val, HEX6_RE)

    def test_ghostty_configs_define_required_keys_and_16_solid_ansi_slots(self):
        required_keys = {
            "background",
            "foreground",
            "cursor-color",
            "cursor-text",
            "cursor-style",
            "cursor-style-blink",
            "selection-background",
            "selection-foreground",
        }
        color_keys = {
            "background",
            "foreground",
            "cursor-color",
            "cursor-text",
            "selection-background",
            "selection-foreground",
        }
        for key in ("ghostty_dark", "ghostty_light"):
            raw = self.outputs[key]
            seen_keys: dict[str, str] = {}
            palette_slots: dict[int, str] = {}
            for line_no, raw_line in enumerate(raw.splitlines(), start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                self.assertIn("=", line, f"{key}:{line_no} malformed line {raw_line!r}")
                k, v = [part.strip() for part in line.split("=", 1)]
                if k == "palette":
                    idx_str, hex_val = v.split("=", 1)
                    idx = int(idx_str)
                    self.assertNotIn(idx, palette_slots, f"Duplicate palette index {idx} in {key}")
                    self.assertRegex(hex_val, HEX6_RE, f"{key} palette {idx} must be 6-digit hex")
                    palette_slots[idx] = hex_val
                else:
                    seen_keys[k] = v
                    if k in color_keys:
                        self.assertRegex(v, HEX6_RE, f"{key} {k} must be 6-digit hex")

            self.assertTrue(required_keys.issubset(seen_keys.keys()))
            self.assertEqual(set(palette_slots.keys()), set(range(16)))


class CSharpCompilerTests(unittest.TestCase):
    """Compile and execute generated Unity C# files with Roslyn when available."""

    colors: dict[str, Any]
    outputs: dict[str, Any]
    dotnet_info: dict[str, Any] | None

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)
        cls.dotnet_info = cls._discover_roslyn()

    @staticmethod
    def _discover_roslyn():
        dotnet = shutil.which("dotnet")
        if not dotnet:
            return None
        try:
            sdk_proc = subprocess.run(
                [dotnet, "--list-sdks"],
                capture_output=True,
                text=True,
                check=False,
            )
            rt_proc = subprocess.run(
                [dotnet, "--list-runtimes"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None

        if sdk_proc.returncode != 0 or rt_proc.returncode != 0:
            return None

        sdks = []
        for line in sdk_proc.stdout.splitlines():
            m = re.match(r"^(\S+)\s+\[(.+)\]$", line.strip())
            if m:
                ver, base = m.groups()
                csc_path = Path(base) / ver / "Roslyn" / "bincore" / "csc.dll"
                if csc_path.is_file():
                    sdks.append((ver, csc_path))
        if not sdks:
            return None

        sdk_ver, csc_dll = sdks[-1]
        sdk_major = sdk_ver.split(".")[0]

        runtimes = []
        for line in rt_proc.stdout.splitlines():
            m = re.match(r"^Microsoft\.NETCore\.App\s+(\S+)\s+\[(.+)\]$", line.strip())
            if m:
                ver, base = m.groups()
                rt_dir = Path(base) / ver
                if rt_dir.is_dir():
                    runtimes.append((ver, rt_dir))
        if not runtimes:
            return None

        chosen_rt = next(
            ((ver, d) for ver, d in reversed(runtimes) if ver.split(".")[0] == sdk_major),
            runtimes[-1],
        )
        rt_ver, rt_dir = chosen_rt
        rt_major = rt_ver.split(".")[0]
        return {
            "dotnet": dotnet,
            "csc_dll": csc_dll,
            "rt_ver": rt_ver,
            "rt_dir": rt_dir,
            "tfm": f"net{rt_major}.0",
        }

    def test_csharp_structural_braces_and_hex_literals(self):
        for key in ("c_sharp_dark", "c_sharp_light", "texture_csharp", "motion_csharp"):
            cs = self.outputs[key]
            self.assertEqual(cs.count("{"), cs.count("}"), f"Unbalanced braces in {key}")
            self.assertEqual(cs.count("("), cs.count(")"), f"Unbalanced parens in {key}")
            for hex_arg in re.findall(r'ColorFromHex\("([^"]+)"\)', cs):
                self.assertRegex(hex_arg, HEX6_RE, f"Invalid hex literal in {key}: {hex_arg!r}")

    def test_csharp_artifacts_compile_and_execute_with_roslyn(self):
        if not self.dotnet_info:
            if os.environ.get("MONAD_REQUIRE_TOOLCHAINS") in {"linux", "all"}:
                self.fail("dotnet SDK with Roslyn csc.dll is required in CI")
            self.skipTest("dotnet SDK with Roslyn csc.dll is not installed")

        unity_stub = """
namespace UnityEngine
{
    public struct Color
    {
        public float r, g, b, a;
        public Color(float r, float g, float b) { this.r = r; this.g = g; this.b = b; this.a = 1f; }
        public Color(float r, float g, float b, float a) { this.r = r; this.g = g; this.b = b; this.a = a; }
    }

    public static class Mathf
    {
        public static int Clamp(int v, int min, int max) => v < min ? min : (v > max ? max : v);
        public static int Abs(int v) => v < 0 ? -v : v;
        public static float Abs(float v) => v < 0f ? -v : v;
    }

    public enum TextureFormat { RGBA32 }
    public enum FilterMode { Point }
    public enum TextureWrapMode { Repeat }

    public class Texture2D
    {
        public int width, height;
        public FilterMode filterMode;
        public TextureWrapMode wrapMode;
        private Color[] _pixels;
        public bool applied;

        public Texture2D(int width, int height, TextureFormat format, bool mipChain)
        {
            this.width = width;
            this.height = height;
            this._pixels = new Color[width * height];
        }

        public void SetPixels(Color[] pixels) { _pixels = pixels; }
        public Color[] GetPixels() => _pixels;
        public void Apply() { applied = true; }
    }

    public class AnimationCurve
    {
        public float t0, v0, t1, v1;
        public static AnimationCurve EaseInOut(float t0, float v0, float t1, float v1)
            => new AnimationCurve { t0 = t0, v0 = v0, t1 = t1, v1 = v1 };
    }
}
"""
        dark_bg = self.colors["Default_Colors"]["General_UI_Colors"]["Background"]["rgb"]
        light_bg = self.colors["Light_Mode"]["General_UI_Colors"]["Background"]["rgb"]
        alert_rgb = self.colors["Default_Colors"]["Signal_Colors"]["Alert"]["rgb"]
        fast_sec = self.colors["Motion"]["durations"]["fast"]["ms"] / 1000.0

        verifier_cs = f"""
using System;
using Monad;
using UnityEngine;

public static class Program
{{
    private static void Near(float actual, float expected, string label)
    {{
        if (Math.Abs(actual - expected) > 0.002f)
            throw new Exception(label + ": expected " + expected + ", got " + actual);
    }}

    private static void CheckTexture(Texture2D tex, string name)
    {{
        if (!tex.applied) throw new Exception(name + " was not Applied");
        var px = tex.GetPixels();
        bool hasInk = false, hasClear = false;
        for (int i = 0; i < px.Length; i++)
        {{
            if (px[i].a > 0.5f) hasInk = true;
            if (px[i].a == 0f) hasClear = true;
        }}
        if (!hasInk || !hasClear)
            throw new Exception(name + " failed pixel pattern check");
    }}

    public static int Main()
    {{
        Near(ColorPalette.Background.r, {dark_bg[0]}f / 255f, "Dark.Background.r");
        Near(ColorPalette.Background.g, {dark_bg[1]}f / 255f, "Dark.Background.g");
        Near(ColorPalette.Background.b, {dark_bg[2]}f / 255f, "Dark.Background.b");
        Near(ColorPalette.Alert.r, {alert_rgb[0]}f / 255f, "Dark.Alert.r");
        Near(ColorPalette.Alert.g, {alert_rgb[1]}f / 255f, "Dark.Alert.g");
        Near(ColorPalette.Alert.b, {alert_rgb[2]}f / 255f, "Dark.Alert.b");

        Near(ColorPaletteLight.Background.r, {light_bg[0]}f / 255f, "Light.Background.r");
        Near(ColorPaletteLight.Background.g, {light_bg[1]}f / 255f, "Light.Background.g");
        Near(ColorPaletteLight.Background.b, {light_bg[2]}f / 255f, "Light.Background.b");

        var noHash = ColorPalette.ColorFromHex("E4002B");
        Near(noHash.r, ColorPalette.Alert.r, "ColorFromHex without #");

        bool threw = false;
        try {{ ColorPalette.ColorFromHex("#12345"); }}
        catch (ArgumentException) {{ threw = true; }}
        if (!threw) throw new Exception("ColorFromHex did not reject 5-char hex");

        CheckTexture(TexturePatterns.CreateDot(ColorPalette.PrimaryText, size: 32), "CreateDot");
        CheckTexture(TexturePatterns.CreateHatchVertical(ColorPalette.PrimaryText, size: 32), "CreateHatchVertical");
        CheckTexture(TexturePatterns.CreateHatchHorizontal(ColorPalette.PrimaryText, size: 32), "CreateHatchHorizontal");
        CheckTexture(TexturePatterns.CreateCrossHatch(ColorPalette.PrimaryText, size: 32), "CreateCrossHatch");
        CheckTexture(TexturePatterns.CreateHatchForward(ColorPalette.PrimaryText, size: 32), "CreateHatchForward");
        CheckTexture(TexturePatterns.CreateHatchBackward(ColorPalette.PrimaryText, size: 32), "CreateHatchBackward");

        Near(MotionTokens.DurationFast, {fast_sec:.3f}f, "MotionTokens.DurationFast");
        if (MotionTokens.EaseOut == null) throw new Exception("EaseOut is null");
        return 0;
    }}
}}
"""
        rt_dir = self.dotnet_info["rt_dir"]
        ref_names = (
            "System.Private.CoreLib.dll",
            "System.Runtime.dll",
            "System.Console.dll",
            "System.Collections.dll",
            "netstandard.dll",
        )
        refs = [f"-r:{rt_dir / name}" for name in ref_names if (rt_dir / name).is_file()]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sources = {
                "ColorPalette.cs": self.outputs["c_sharp_dark"],
                "ColorPaletteLight.cs": self.outputs["c_sharp_light"],
                "TexturePatterns.cs": self.outputs["texture_csharp"],
                "MotionTokens.cs": self.outputs["motion_csharp"],
                "UnityEngineStub.cs": unity_stub,
                "Program.cs": verifier_cs,
            }
            src_paths = []
            for fname, text in sources.items():
                fpath = tmp_dir / fname
                fpath.write_text(text, encoding="utf-8")
                src_paths.append(str(fpath))

            out_dll = tmp_dir / "MonadCSharpVerify.dll"
            runtime_cfg = tmp_dir / "MonadCSharpVerify.runtimeconfig.json"
            runtime_cfg.write_text(
                json.dumps(
                    {
                        "runtimeOptions": {
                            "tfm": self.dotnet_info["tfm"],
                            "framework": {
                                "name": "Microsoft.NETCore.App",
                                "version": self.dotnet_info["rt_ver"],
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )

            compile_cmd = [
                self.dotnet_info["dotnet"],
                str(self.dotnet_info["csc_dll"]),
                "-nologo",
                "-target:exe",
                "-langversion:latest",
                f"-out:{out_dll}",
                *refs,
                *src_paths,
            ]
            c_proc = subprocess.run(compile_cmd, capture_output=True, text=True, check=False)
            self.assertEqual(
                c_proc.returncode,
                0,
                f"Roslyn C# compile failed:\nSTDOUT:\n{c_proc.stdout}\nSTDERR:\n{c_proc.stderr}",
            )

            r_proc = subprocess.run(
                [self.dotnet_info["dotnet"], str(out_dll)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                r_proc.returncode,
                0,
                f"Compiled C# verification binary failed:\n{r_proc.stdout}\n{r_proc.stderr}",
            )


class CppCompilerAndHeaderTests(unittest.TestCase):
    """Verify C++/Arduino header values, keywords grammar, and g++/clang++ builds."""

    colors: dict[str, Any]
    outputs: dict[str, Any]
    cxx_bins: list[str]

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)
        cls.cxx_bins = [b for b in (shutil.which("g++"), shutil.which("clang++")) if b]

    def test_cpp_constants_and_keywords_table_match_generated_headers(self):
        palette_h = self.outputs["cpp_palette"]
        motion_h = self.outputs["cpp_motion"]
        kw_txt = self.outputs["cpp_keywords"]

        dark_section = palette_h.split("namespace dark {")[1].split("}  // namespace dark")[0]
        light_section = palette_h.split("namespace light {")[1].split("}  // namespace light")[0]

        const_re = re.compile(r"constexpr\s+uint32_t\s+([A-Z0-9_]+)\s*=\s*0x([0-9A-F]{6});")
        dark_consts = dict(const_re.findall(dark_section))
        light_consts = dict(const_re.findall(light_section))

        self.assertEqual(len(dark_consts), 21)
        self.assertEqual(len(light_consts), 21)
        self.assertEqual(
            dark_consts["BACKGROUND"],
            self.colors["Default_Colors"]["General_UI_Colors"]["Background"]["hex"].lstrip("#").upper(),
        )
        self.assertEqual(
            light_consts["BACKGROUND"],
            self.colors["Light_Mode"]["General_UI_Colors"]["Background"]["hex"].lstrip("#").upper(),
        )
        self.assertEqual(
            dark_consts["ALERT"],
            self.colors["Default_Colors"]["Signal_Colors"]["Alert"]["hex"].lstrip("#").upper(),
        )

        # Every non-blank line in keywords.txt must use strict IDENT<TAB>CLASS format.
        valid_classes = {"KEYWORD1", "KEYWORD2", "LITERAL1"}
        kw_map = {}
        for line_no, line in enumerate(kw_txt.splitlines(), start=1):
            if not line.strip():
                continue
            parts = line.split("\t")
            self.assertEqual(len(parts), 2, f"keywords.txt:{line_no} must be tab-separated: {line!r}")
            ident, kclass = parts
            self.assertIn(kclass, valid_classes)
            kw_map[ident] = kclass

        # Every palette constant and motion constant must appear in keywords.txt as LITERAL1.
        for ident in dark_consts:
            self.assertEqual(kw_map.get(ident), "LITERAL1", f"{ident} missing from keywords.txt")
        for dur_ident in re.findall(r"constexpr\s+uint16_t\s+(DURATION_[A-Z_]+)\s*=", motion_h):
            self.assertEqual(kw_map.get(dur_ident), "LITERAL1", f"{dur_ident} missing from keywords.txt")

    def test_cpp_headers_compile_and_pass_constexpr_static_asserts(self):
        if not self.cxx_bins:
            if os.environ.get("MONAD_REQUIRE_TOOLCHAINS") in {"linux", "macos", "all"}:
                self.fail("C++ compiler (g++ or clang++) is required in CI")
            self.skipTest("No C++ compiler (g++ or clang++) found on PATH")

        dark_bg_hex = self.colors["Default_Colors"]["General_UI_Colors"]["Background"]["hex"].lstrip("#")
        light_bg_hex = self.colors["Light_Mode"]["General_UI_Colors"]["Background"]["hex"].lstrip("#")
        alert_hex = self.colors["Default_Colors"]["Signal_Colors"]["Alert"]["hex"].lstrip("#")

        main_cpp = f"""
#include "Monad.h"
#include "Monad.h"  // Verify #pragma once idempotency

extern uint32_t get_light_theme_bg();

static_assert(monad::theme::BACKGROUND == 0x{dark_bg_hex}, "Default theme must be dark");
static_assert(monad::dark::ALERT == 0x{alert_hex}, "NASA Red alert constant mismatch");
static_assert(monad::r8(0xE4002B) == 0xE4, "r8 extraction mismatch");
static_assert(monad::g8(0xE4002B) == 0x00, "g8 extraction mismatch");
static_assert(monad::b8(0xE4002B) == 0x2B, "b8 extraction mismatch");
static_assert(monad::rgb565(0xFFFFFF) == 0xFFFF, "rgb565 white mismatch");
static_assert(monad::rgb565(0x000000) == 0x0000, "rgb565 black mismatch");
static_assert(monad::mono(monad::dark::TEXT_PRIMARY) == true, "Warm white ink must be mono true");
static_assert(monad::mono(monad::dark::BACKGROUND) == false, "Carbon ground must be mono false");
static_assert(monad::motion::DURATION_FAST_MS == 80, "Fast duration mismatch");
static_assert(monad::motion::lerp_u8(0, 200, 0.5f) == 100, "lerp_u8 midpoint mismatch");
static_assert(monad::motion::lerp_rgb(0x000000, 0xFEFEFE, 0.5f) == 0x7F7F7F, "lerp_rgb midpoint mismatch");

int main() {{
    if (get_light_theme_bg() != 0x{light_bg_hex}) return 1;
    if (monad::motion::EASE_OUT.x1 < 0.15f || monad::motion::EASE_OUT.x1 > 0.17f) return 2;
    return 0;
}}
"""
        light_tu_cpp = """
#define MONAD_LIGHT_THEME
#include "Monad.h"

uint32_t get_light_theme_bg() {
    return monad::theme::BACKGROUND;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            (tmp_dir / "Monad.h").write_text(self.outputs["cpp_umbrella"], encoding="utf-8")
            (tmp_dir / "MonadPalette.h").write_text(self.outputs["cpp_palette"], encoding="utf-8")
            (tmp_dir / "MonadMotion.h").write_text(self.outputs["cpp_motion"], encoding="utf-8")
            (tmp_dir / "main.cpp").write_text(main_cpp, encoding="utf-8")
            (tmp_dir / "light_tu.cpp").write_text(light_tu_cpp, encoding="utf-8")

            exe_name = "monad_cpp_verify.exe" if os.name == "nt" else "monad_cpp_verify"
            out_exe = tmp_dir / exe_name

            for cxx_bin in self.cxx_bins:
                for std_flag in ("-std=c++11", "-std=c++17"):
                    c_proc = subprocess.run(
                        [
                            cxx_bin,
                            std_flag,
                            "-Wall",
                            "-Wextra",
                            "-Werror",
                            "-pedantic",
                            f"-I{tmp_dir}",
                            str(tmp_dir / "main.cpp"),
                            str(tmp_dir / "light_tu.cpp"),
                            "-o",
                            str(out_exe),
                        ],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        c_proc.returncode,
                        0,
                        f"C++ compile ({cxx_bin} {std_flag}) failed:\n{c_proc.stderr}",
                    )
                    r_proc = subprocess.run([str(out_exe)], capture_output=True, text=True, check=False)
                    self.assertEqual(r_proc.returncode, 0)


class SwiftUiSyntaxAndTypecheckTests(unittest.TestCase):
    """Verify SwiftUI generated syntax, token tables, and swiftc builds on macOS."""

    colors: dict[str, Any]
    outputs: dict[str, Any]
    swiftc_bin: str | None

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)
        cls.swiftc_bin = shutil.which("swiftc")

    def test_swift_files_have_balanced_delimiters_and_valid_hex_literals(self):
        for key in ("swiftui_strata", "texture_swiftui", "motion_swiftui"):
            swift = self.outputs[key]
            self.assertEqual(swift.count("{"), swift.count("}"), f"Unbalanced braces in {key}")
            self.assertEqual(swift.count("("), swift.count(")"), f"Unbalanced parens in {key}")
            self.assertEqual(
                len(re.findall(r"^\s*#if\b", swift, flags=re.MULTILINE)),
                len(re.findall(r"^\s*#endif\b", swift, flags=re.MULTILINE)),
                f"Unbalanced #if/#endif blocks in {key}",
            )

        strata = self.outputs["swiftui_strata"]
        direct_hexes = re.findall(r'Color\(hex:\s*"([^"]+)"\)', strata)
        adaptive_pairs = re.findall(r'_adaptive\(\s*light:\s*"([^"]+)",\s*dark:\s*"([^"]+)"\s*\)', strata)
        self.assertGreaterEqual(len(direct_hexes), 10)
        self.assertGreaterEqual(len(adaptive_pairs), 15)
        for h in direct_hexes:
            self.assertRegex(h, HEX6_RE)
        for light_h, dark_h in adaptive_pairs:
            self.assertRegex(light_h, HEX6_RE)
            self.assertRegex(dark_h, HEX6_RE)

        tex_swift = self.outputs["texture_swiftui"]
        cases = re.findall(r'case\s+(\w+)\s*=\s*"([^"]+)"', tex_swift)
        expected_ids = {t["id"] for t in self.colors["Textures"].values()}
        self.assertEqual({cid for _, cid in cases}, expected_ids)

    def test_swift_files_typecheck_and_run_with_swiftc_when_available(self):
        if not self.swiftc_bin or platform.system() != "Darwin":
            if os.environ.get("MONAD_REQUIRE_TOOLCHAINS") in {"macos", "all"}:
                self.fail("swiftc with Apple SwiftUI SDK is required on macOS CI")
            self.skipTest("swiftc with Apple SwiftUI SDK requires macOS")

        driver_swift = """
import SwiftUI

@main
struct MonadSwiftVerify {
    static func main() {
        let _ = MonadStrata.bg
        let _ = MonadStrata.textPrimary
        let _ = MonadStrata.info
        let _ = MonadStrata.error
        let _ = MonadStrata.errorText
        assert(MonadTexture.allCases.count == 6)
        for tex in MonadTexture.allCases {
            assert(tex.spacing > 0)
            assert(tex.strokeSize > 0)
            let _ = TexturePatternView(texture: tex, color: MonadStrata.textSecondary)
        }
        assert(abs(MonadMotion.durationFast - 0.080) < 0.0001)
        let _ = MonadMotion.easeOut
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            strata_p = tmp_dir / "MonadStrata.swift"
            tex_p = tmp_dir / "MonadTextures.swift"
            mot_p = tmp_dir / "MonadMotion.swift"
            drv_p = tmp_dir / "Main.swift"
            exe_p = tmp_dir / "monad_swift_verify"

            strata_p.write_text(self.outputs["swiftui_strata"], encoding="utf-8")
            tex_p.write_text(self.outputs["texture_swiftui"], encoding="utf-8")
            mot_p.write_text(self.outputs["motion_swiftui"], encoding="utf-8")
            drv_p.write_text(driver_swift, encoding="utf-8")

            c_proc = subprocess.run(
                [
                    self.swiftc_bin,
                    "-warnings-as-errors",
                    str(strata_p),
                    str(tex_p),
                    str(mot_p),
                    str(drv_p),
                    "-o",
                    str(exe_p),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(c_proc.returncode, 0, c_proc.stderr)

            r_proc = subprocess.run([str(exe_p)], capture_output=True, text=True, check=False)
            self.assertEqual(r_proc.returncode, 0, r_proc.stderr)


if __name__ == "__main__":
    unittest.main()


class BeamerTexCompileTests(unittest.TestCase):
    """Compile the generated Beamer theme with pdfLaTeX when TeX is installed."""

    outputs: dict[str, Any]
    pdflatex: str

    @classmethod
    def setUpClass(cls):
        pdflatex = shutil.which("pdflatex")
        if not pdflatex:
            raise unittest.SkipTest("pdflatex is not installed")
        cls.pdflatex = pdflatex
        cls.outputs = cc.prepare_templates(_load_colors())

    def _compile(self, tmp: str, tex: str) -> subprocess.CompletedProcess[str]:
        Path(tmp, "beamerthememonad.sty").write_text(self.outputs["beamer_theme"], encoding="utf-8")
        Path(tmp, "deck.tex").write_text(tex, encoding="utf-8")
        return subprocess.run(
            [self.pdflatex, "-interaction=nonstopmode", "-halt-on-error", "deck.tex"],
            cwd=tmp,
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )

    def test_demo_deck_compiles_to_twenty_three_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._compile(tmp, self.outputs["beamer_demo"])
            self.assertEqual(proc.returncode, 0, proc.stdout[-3000:])
            self.assertIn("Output written on deck.pdf (23 pages", proc.stdout)

    def test_invalid_option_values_stop_with_named_errors(self):
        cases = {
            ("strata=blue", "x"): "Unknown strata `blue'",
            ("accent=pink", "x"): "Unknown accent `pink'",
            ("", "\\monadtexture{zigzag}{1cm}{1cm}"): "Unknown texture `zigzag'",
        }
        for (option, body), message in cases.items():
            with self.subTest(option=option, body=body), tempfile.TemporaryDirectory() as tmp:
                tex = f"\\documentclass{{beamer}}\\usetheme[{option}]{{monad}}\\begin{{document}}\\begin{{frame}}{body}\\end{{frame}}\\end{{document}}\n"
                proc = self._compile(tmp, tex)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(message, proc.stdout)

    def test_strata_switch_inside_document_recolors_body_text(self):
        pdftoppm = shutil.which("pdftoppm")
        if not pdftoppm:
            self.skipTest("pdftoppm is not installed")
        # A rule takes the current text colour. After \\monadset{strata=light}
        # it must be the light primary ink (#121210), not the dark ink (#F2F0E8).
        tex = (
            "\\documentclass{beamer}\\usetheme[sectionpages=false]{monad}\\begin{document}"
            "\\begin{frame}\\centering\\rule{6cm}{3cm}\\end{frame}"
            "\\monadset{strata=light}"
            "\\begin{frame}\\centering\\rule{6cm}{3cm}\\end{frame}"
            "\\end{document}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._compile(tmp, tex)
            self.assertEqual(proc.returncode, 0, proc.stdout[-3000:])
            subprocess.run([pdftoppm, "-r", "30", "-png", "deck.pdf", "page"], cwd=tmp, check=True)
            pixels = []
            for page in sorted(Path(tmp).glob("page-*.png")):
                img = Image.open(page).convert("RGB")
                pixels.append(img.getpixel((img.width // 2, img.height // 2)))
        self.assertEqual(pixels, [(242, 240, 232), (18, 18, 16)])
