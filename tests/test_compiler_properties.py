"""Property, boundary, fallback, determinism, and input-mutation tests."""

import ast
import copy
import io
import json
import plistlib
import random
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from unittest import mock

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import compile_color as cc
import gen_icon
import gen_motion_gifs
from templates import (
    cpp_template,
    motion_template,
    sublime_template,
    texture_template,
    vscode_template,
    xcode_template,
)

HEX6_RE = re.compile(r"^#[0-9A-F]{6}$")


def _load_colors():
    with open(REPO_ROOT / "colors.json", encoding="utf-8") as fh:
        return json.load(fh)


def _rgb_tuple(hex_color):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class ColorsJsonSchemaAndSelfConsistencyTests(unittest.TestCase):
    """Verify colors.json internal hex/rgb consistency and monotonic tokens."""

    def test_every_color_entry_has_matching_hex_and_rgb_components(self):
        data = _load_colors()
        sections = [
            ("Default_Colors.General_UI_Colors", data["Default_Colors"]["General_UI_Colors"]),
            ("Default_Colors.Signal_Colors", data["Default_Colors"]["Signal_Colors"]),
            ("Light_Mode.General_UI_Colors", data["Light_Mode"]["General_UI_Colors"]),
            ("Light_Mode.Signal_Text_Colors", data["Light_Mode"]["Signal_Text_Colors"]),
        ]
        for section_name, entries in sections:
            for token_name, spec in entries.items():
                self.assertIn("name", spec, f"{section_name}.{token_name} missing 'name'")
                self.assertIn("hex", spec, f"{section_name}.{token_name} missing 'hex'")
                self.assertIn("rgb", spec, f"{section_name}.{token_name} missing 'rgb'")
                rgb = spec["rgb"]
                self.assertEqual(len(rgb), 3)
                for c in rgb:
                    self.assertIsInstance(c, int)
                    self.assertGreaterEqual(c, 0)
                    self.assertLessEqual(c, 255)

                hex_val = spec["hex"]
                if hex_val.startswith("rgba("):
                    m = re.match(
                        r"^rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*\)$",
                        hex_val,
                    )
                    self.assertIsNotNone(m, f"Malformed rgba in {section_name}.{token_name}: {hex_val!r}")
                    assert m is not None
                    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
                    alpha = float(m.group(4))
                    self.assertEqual([r, g, b], rgb, f"RGB mismatch on {section_name}.{token_name}")
                    self.assertGreater(alpha, 0.0)
                    self.assertLess(alpha, 1.0)
                else:
                    self.assertRegex(hex_val.upper(), HEX6_RE)
                    self.assertEqual(
                        list(_rgb_tuple(hex_val)),
                        rgb,
                        f"Hex {hex_val} does not match rgb {rgb} on {section_name}.{token_name}",
                    )

    def test_motion_durations_are_positive_and_strictly_increasing(self):
        data = _load_colors()
        durs = data["Motion"]["durations"]
        ordered = [durs[k]["ms"] for k in ("fast", "base", "slow", "slower")]
        for ms in ordered:
            self.assertIsInstance(ms, int)
            self.assertGreater(ms, 0)
        self.assertEqual(ordered, sorted(ordered))
        self.assertEqual(len(set(ordered)), 4)


class ColorMathPropertyAndBoundaryTests(unittest.TestCase):
    """Verify algebraic properties and boundary clamping of compiler helpers."""

    def test_darken_identity_zero_clamping_and_monotonicity(self):
        self.assertEqual(cc._darken("#123456", 1.0), "#123456")
        self.assertEqual(cc._darken("#FFFFFF", 0.0), "#000000")
        self.assertEqual(cc._darken("#64C832", 0.5), "#326419")
        self.assertEqual(cc._darken("#C0E0FF", 2.5), "#FFFFFF")
        self.assertEqual(cc._darken("#804020", -0.5), "#000000")
        self.assertEqual(cc._darken("3586e8", 0.85), cc._darken("#3586E8", 0.85))

        rng = random.Random(1976)
        for _ in range(40):
            color = f"#{rng.randint(0, 255):02X}{rng.randint(0, 255):02X}{rng.randint(0, 255):02X}"
            f1 = rng.uniform(0.0, 1.4)
            f2 = rng.uniform(f1, 1.8)
            c1 = cc._darken(color, f1)
            c2 = cc._darken(color, f2)
            self.assertRegex(c1, HEX6_RE)
            self.assertRegex(c2, HEX6_RE)
            for ch1, ch2 in zip(_rgb_tuple(c1), _rgb_tuple(c2), strict=False):
                self.assertLessEqual(ch1, ch2)

    def test_blend_endpoints_idempotence_and_convex_bounds(self):
        self.assertEqual(cc._blend("#3586E8", "#0D0D0C", 0.0), "#0D0D0C")
        self.assertEqual(cc._blend("#3586E8", "#0D0D0C", 1.0), "#3586E8")
        self.assertEqual(cc._blend("#FF0080", "#00FF00", 0.5), "#808040")

        for alpha in (0.0, 0.15, 0.30, 0.50, 0.85, 1.0):
            self.assertEqual(cc._blend("#2FA35E", "#2FA35E", alpha), "#2FA35E")

        rng = random.Random(2026)
        for _ in range(40):
            fg = f"#{rng.randint(0, 255):02X}{rng.randint(0, 255):02X}{rng.randint(0, 255):02X}"
            bg = f"#{rng.randint(0, 255):02X}{rng.randint(0, 255):02X}{rng.randint(0, 255):02X}"
            alpha = rng.uniform(0.0, 1.0)
            out = cc._blend(fg, bg, alpha)
            self.assertRegex(out, HEX6_RE)
            for out_c, fg_c, bg_c in zip(_rgb_tuple(out), _rgb_tuple(fg), _rgb_tuple(bg), strict=False):
                self.assertGreaterEqual(out_c, min(fg_c, bg_c))
                self.assertLessEqual(out_c, max(fg_c, bg_c))

    def test_shift_bg_positive_negative_and_saturation_clamping(self):
        self.assertEqual(cc._shift_bg("#102030", 0), "#102030")
        self.assertEqual(cc._shift_bg("#102030", 16), "#203040")
        self.assertEqual(cc._shift_bg("#102030", -16), "#001020")
        self.assertEqual(cc._shift_bg("#000000", -5), "#000000")
        self.assertEqual(cc._shift_bg("#020103", -10), "#000000")
        self.assertEqual(cc._shift_bg("#F0F8FF", 32), "#FFFFFF")

    def test_rgba_alpha_parsing_clamping_and_malformed_fallbacks(self):
        self.assertAlmostEqual(cc._rgba_alpha("rgba(0,0,0,0.72)", default=0.5), 0.72)
        self.assertAlmostEqual(cc._rgba_alpha("  RGBA( 18, 18, 16, 0.32 ) ", default=0.5), 0.32)
        self.assertEqual(cc._rgba_alpha("rgba(0,0,0,-0.25)", default=0.5), 0.0)
        self.assertEqual(cc._rgba_alpha("rgba(0,0,0,1.75)", default=0.5), 1.0)

        for malformed in (
            None,
            42,
            ["rgba(0,0,0,0.5)"],
            "",
            "#0D0D0C",
            "rgb(0,0,0)",
            "rgba(0,0,0)",
            "rgba(0,0,0,0.5,1)",
            "rgba(0,0,0,notanumber)",
            "rgba(0,0,0,0.5",
        ):
            self.assertEqual(cc._rgba_alpha(malformed, default=0.61), 0.61)

    def test_template_unit_helpers_handle_alpha_hex_and_beziers(self):
        self.assertEqual(cpp_template._hex_to_uint32("#0D0D0C"), 0x0D0D0C)
        self.assertEqual(cpp_template._hex_to_uint32("#E4002BFF"), 0xE4002B)
        self.assertIsNone(cpp_template._parse_bezier("linear"))
        self.assertIsNone(motion_template._parse_bezier("ease-in"))
        self.assertEqual(
            cpp_template._parse_bezier("cubic-bezier(0.16, 1, 0.3, 1)"),
            (0.16, 1.0, 0.3, 1.0),
        )
        self.assertEqual(motion_template._dur_key_to_camel("ease_in_out"), "easeInOut")
        self.assertEqual(motion_template._dur_key_to_pascal("ease_in_out"), "EaseInOut")
        self.assertEqual(xcode_template._c("#000000"), "0.0000 0.0000 0.0000 1")
        self.assertEqual(xcode_template._c("#FFFFFF"), "1.0000 1.0000 1.0000 1")
        self.assertEqual(texture_template._svg_encode("<svg fill='#fff'/>"), "<svg fill='%23fff'/>")

        # Unknown Sublime texture ID falls back to a valid centered-dot PNG.
        fallback_png = sublime_template.create_sublime_texture_png(
            {"id": "custom-unknown", "spacing": 10, "opacity": 0.5}
        )
        self.assertTrue(fallback_png.startswith(b"\x89PNG\r\n\x1a\n"))

        def _px_alpha(img: Image.Image, xy: tuple[int, int]) -> int:
            px: Any = img.getpixel(xy)
            return int(px[3])

        fb_img = Image.open(io.BytesIO(fallback_png))
        self.assertGreater(_px_alpha(fb_img, (5, 5)), 0)
        self.assertEqual(_px_alpha(fb_img, (0, 0)), 0)


class InputMutationTokenSensitivityTests(unittest.TestCase):
    """Mutate every input token in colors.json to prove zero tokens are ignored."""

    base_colors: dict[str, Any]
    base_outputs: dict[str, Any]

    @classmethod
    def setUpClass(cls):
        cls.base_colors = _load_colors()
        cls.base_outputs = cc.prepare_templates(cls.base_colors)

    def _changed_keys(self, mutated_outputs):
        changed = set()
        for key, base_val in self.base_outputs.items():
            if mutated_outputs[key] != base_val:
                changed.add(key)
        return changed

    def test_every_dark_and_light_color_token_changes_downstream_artifacts(self):
        sentinel_hex = "#A1B2C3"
        sentinel_rgba = "rgba(11,22,33,0.47)"

        token_expectations = [
            (
                ("Default_Colors", "General_UI_Colors", "Background"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Layer_01"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Layer_02"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Layer_03"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Primary_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Secondary_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Disabled_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Border"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "General_UI_Colors", "Border_Subtle"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (("Default_Colors", "General_UI_Colors", "Overlay"), {"css_library", "swiftui_strata"}),
            (
                ("Default_Colors", "Signal_Colors", "Information"),
                {
                    "css_tokens",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "Signal_Colors", "Warning"),
                {
                    "css_tokens",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "Signal_Colors", "Start"),
                {
                    "css_tokens",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "Signal_Colors", "End"),
                {
                    "css_tokens",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "xcode_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (
                ("Default_Colors", "Signal_Colors", "Alert"),
                {
                    "css_tokens",
                    "css_library",
                    "c_sharp_dark",
                    "python",
                    "vscode_dark",
                    "ghostty_dark",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_dark_scheme",
                },
            ),
            (("Default_Colors", "Signal_Colors", "Alert_Text_Dark"), {"css_library", "swiftui_strata"}),
            (
                ("Light_Mode", "General_UI_Colors", "Background"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config_light",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Layer_01"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config_light",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Layer_02"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config_light",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Layer_03"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Primary_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config_light",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Secondary_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Disabled_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Border"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "xcode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "streamlit_config_light",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "General_UI_Colors", "Border_Subtle"),
                {
                    "beamer_theme",
                    "css_library",
                    "c_sharp_light",
                    "python",
                    "vscode_light",
                    "swiftui_strata",
                    "cpp_palette",
                    "drawio_styles_json",
                    "sublime_light_scheme",
                },
            ),
            (("Light_Mode", "General_UI_Colors", "Overlay"), {"css_library", "swiftui_strata"}),
            (
                ("Light_Mode", "Signal_Text_Colors", "Information_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "streamlit_config_light",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "Signal_Text_Colors", "Warning_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "Signal_Text_Colors", "Start_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "Signal_Text_Colors", "End_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "xcode_light",
                    "swiftui_strata",
                    "sublime_light_scheme",
                },
            ),
            (
                ("Light_Mode", "Signal_Text_Colors", "Alert_Text"),
                {
                    "beamer_theme",
                    "css_library",
                    "python",
                    "vscode_light",
                    "ghostty_light",
                    "swiftui_strata",
                    "sublime_light_scheme",
                },
            ),
        ]

        # Ensure our expectation list covers 100% of color tokens in colors.json.
        all_paths = set()
        for root_key in ("Default_Colors", "Light_Mode"):
            for group_key, group in self.base_colors[root_key].items():
                for tok_key in group:
                    all_paths.add((root_key, group_key, tok_key))
        self.assertEqual({p for p, _ in token_expectations}, all_paths)

        for path, expected_targets in token_expectations:
            mutated = copy.deepcopy(self.base_colors)
            leaf = mutated[path[0]][path[1]][path[2]]
            new_val = sentinel_rgba if path[2] == "Overlay" else sentinel_hex
            leaf["hex"] = new_val
            changed = self._changed_keys(cc.prepare_templates(mutated))
            missing = expected_targets - changed
            self.assertEqual(
                missing,
                set(),
                f"Mutating {'.'.join(path)} failed to update targets: {sorted(missing)}",
            )

    def test_every_texture_and_motion_parameter_changes_downstream_artifacts(self):
        for tex_key in self.base_colors["Textures"]:
            mutated = copy.deepcopy(self.base_colors)
            mutated["Textures"][tex_key]["spacing"] = 4
            changed = self._changed_keys(cc.prepare_templates(mutated))
            for target in (
                "css_library",
                "texture_python",
                "texture_csharp",
                "texture_swiftui",
                "sublime_texture_pngs",
            ):
                self.assertIn(target, changed, f"Textures.{tex_key}.spacing did not update {target}")

        for dur_key in self.base_colors["Motion"]["durations"]:
            mutated = copy.deepcopy(self.base_colors)
            mutated["Motion"]["durations"][dur_key]["ms"] = 999
            changed = self._changed_keys(cc.prepare_templates(mutated))
            for target in ("css_library", "js", "motion_python", "motion_csharp", "motion_swiftui", "cpp_motion"):
                self.assertIn(target, changed, f"Motion.durations.{dur_key} did not update {target}")

        for ease_key in ("ease_out", "ease_in", "ease_in_out"):
            mutated = copy.deepcopy(self.base_colors)
            mutated["Motion"]["easings"][ease_key]["css"] = "cubic-bezier(0.11, 0.22, 0.33, 0.88)"
            changed = self._changed_keys(cc.prepare_templates(mutated))
            for target in ("css_library", "js", "motion_python", "motion_swiftui", "cpp_motion"):
                self.assertIn(target, changed, f"Motion.easings.{ease_key} did not update {target}")


class FallbackResilienceAndCliDeterminismTests(unittest.TestCase):
    """Verify empty/partial input resilience, pure determinism, and zero build drift."""

    def test_empty_json_object_compiles_valid_artifacts_across_all_formats(self):
        outputs = cc.prepare_templates({})

        # Generated Python parses cleanly.
        ast.parse(outputs["python"])
        ast.parse(outputs["streamlit_helper"])

        # Generated JSON parses cleanly.
        for key in (
            "vscode_pkg",
            "vscode_dark",
            "vscode_light",
            "drawio_styles_json",
            "sublime_dark_scheme",
            "sublime_light_scheme",
            "sublime_dark_theme",
            "sublime_light_theme",
        ):
            self.assertIsInstance(json.loads(outputs[key]), dict)

        # Generated TOML, Plist, and XML parse cleanly.
        self.assertIn("theme", tomllib.loads(outputs["streamlit_config"]))
        self.assertIn("theme", tomllib.loads(outputs["streamlit_config_light"]))
        self.assertIn("DVTSourceTextBackground", plistlib.loads(outputs["xcode_dark"].encode("utf-8")))
        self.assertIn("DVTSourceTextBackground", plistlib.loads(outputs["xcode_light"].encode("utf-8")))
        self.assertEqual(ET.fromstring(outputs["drawio_stylesheet"]).tag, "mxStylesheet")
        self.assertEqual(ET.fromstring(outputs["drawio_example"]).tag, "mxGraphModel")
        self.assertEqual(outputs["sublime_texture_pngs"], {})

    def test_legacy_121212_dark_background_branch_sets_0d0d0d_activity_bar(self):
        data = _load_colors()
        custom_bg = "#14202C"
        data["Default_Colors"]["General_UI_Colors"]["Background"]["hex"] = custom_bg
        vsc_custom = json.loads(cc.prepare_templates(data)["vscode_dark"])
        self.assertEqual(
            vsc_custom["colors"]["activityBar.background"],
            cc._shift_bg(custom_bg, -5),
        )

        data["Default_Colors"]["General_UI_Colors"]["Background"]["hex"] = "#121212"
        outputs = cc.prepare_templates(data)
        vsc_dark = json.loads(outputs["vscode_dark"])
        self.assertEqual(vsc_dark["colors"]["activityBar.background"], "#0d0d0d")

    def test_prepare_templates_is_purely_deterministic(self):
        data = _load_colors()
        first = cc.prepare_templates(copy.deepcopy(data))
        second = cc.prepare_templates(copy.deepcopy(data))
        self.assertEqual(first, second)

    def test_cli_build_writes_all_files_and_matches_committed_build_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SRC_DIR / "compile_color.py"),
                    "--json_path",
                    str(REPO_ROOT / "colors.json"),
                    "--output_path",
                    tmp,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)

            tmp_root = Path(tmp)
            self.assertTrue((tmp_root / "rendered_palette.png").is_file())

            text_artifacts = [
                "version.json",
                "ColorPalette.css",
                "monad.css",
                "monad.js",
                "ColorPalette.cs",
                "ColorPaletteLight.cs",
                "TexturePatterns.cs",
                "MotionTokens.cs",
                "seaborn_palette.py",
                "themes/vscode/package.json",
                "themes/vscode/monad-dark-color-theme.json",
                "themes/vscode/monad-light-color-theme.json",
                "themes/vscode/README.md",
                "themes/vscode/LICENSE",
                "themes/ghostty/Monad Dark",
                "themes/ghostty/Monad Light",
                "themes/xcode/Monad Dark.xccolortheme",
                "themes/xcode/Monad Light.xccolortheme",
                "themes/swiftui/MonadStrata.swift",
                "themes/swiftui/MonadTextures.swift",
                "themes/swiftui/MonadMotion.swift",
                "cpp/Monad/src/Monad.h",
                "cpp/Monad/src/MonadPalette.h",
                "cpp/Monad/src/MonadMotion.h",
                "cpp/Monad/library.properties",
                "cpp/Monad/keywords.txt",
                "themes/streamlit/config.toml",
                "themes/streamlit/config-light.toml",
                "themes/streamlit/monad_streamlit.py",
                "themes/streamlit/README.md",
                "themes/drawio/monad-drawio-styles.json",
                "themes/drawio/monad-drawio-stylesheet.xml",
                "themes/drawio/monad-drawio-example.drawio",
                "themes/drawio/README.md",
                "themes/beamer/beamerthememonad.sty",
                "themes/beamer/monad-demo.tex",
                "themes/beamer/README.md",
                "themes/sublime/Monad Dark.sublime-color-scheme",
                "themes/sublime/Monad Light.sublime-color-scheme",
                "themes/sublime/Monad.sublime-theme",
                "themes/sublime/Monad Light.sublime-theme",
                "themes/sublime/README.md",
            ]
            for rel in text_artifacts:
                fresh_file = tmp_root / rel
                committed_file = REPO_ROOT / "build" / rel
                self.assertTrue(fresh_file.is_file(), f"CLI failed to emit {rel}")
                self.assertTrue(committed_file.is_file(), f"build/{rel} missing from workspace")
                self.assertEqual(
                    fresh_file.read_text(encoding="utf-8"),
                    committed_file.read_text(encoding="utf-8"),
                    f"build/{rel} is out of sync with colors.json and src/ — run make build",
                )

            for tid in ("dot", "hatch-v", "hatch-h", "hatch-x", "hatch-fwd", "hatch-bwd"):
                png_file = tmp_root / "themes" / "sublime" / "textures" / f"{tid}.png"
                self.assertTrue(png_file.is_file(), f"Missing Sublime texture {tid}.png")

    def test_cli_exits_nonzero_on_invalid_or_missing_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text("{broken json", encoding="utf-8")
            for path_arg in (str(Path(tmp) / "missing.json"), str(bad_json)):
                proc = subprocess.run(
                    [
                        sys.executable,
                        str(SRC_DIR / "compile_color.py"),
                        "--json_path",
                        path_arg,
                        "--output_path",
                        str(Path(tmp) / "out"),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(proc.returncode, 0)


class CompilerTemplateGeometryAndSemanticsTests(unittest.TestCase):
    """Verify template geometry, polarity flags, and derived token math."""

    colors: dict[str, Any]
    outputs: dict[str, Any]

    @classmethod
    def setUpClass(cls):
        cls.colors = _load_colors()
        cls.outputs = cc.prepare_templates(cls.colors)

    def test_drawio_example_diagram_lays_out_4_column_vertex_grid_and_bottom_edges(self):
        root = ET.fromstring(self.outputs["drawio_example"])
        vertices = [c for c in root.iter("mxCell") if c.get("vertex") == "1"]
        edges = [c for c in root.iter("mxCell") if c.get("edge") == "1"]

        # 13 surface + signal node styles; text-only and edge tokens excluded.
        self.assertEqual(len(vertices), 13)
        self.assertEqual(len(edges), 4)

        for idx, cell in enumerate(vertices):
            val = cell.get("value", "")
            self.assertFalse(val.startswith("edge"))
            self.assertFalse(val.startswith("text-"))
            geom = cell.find("mxGeometry")
            assert geom is not None
            expected_x = 20 + (idx % 4) * (160 + 40)
            expected_y = 20 + (idx // 4) * (60 + 40)
            self.assertEqual(int(geom.get("x") or "0"), expected_x)
            self.assertEqual(int(geom.get("y") or "0"), expected_y)
            self.assertEqual(int(geom.get("width") or "0"), 160)
            self.assertEqual(int(geom.get("height") or "0"), 60)

        expected_edge_y = 20 + ((len(vertices) // 4) + 1) * (60 + 40)
        for idx, edge in enumerate(edges):
            geom = edge.find("mxGeometry")
            assert geom is not None
            pts = {pt.get("as"): pt for pt in geom.findall("mxPoint")}
            expected_x1 = 20 + idx * 180
            self.assertEqual(int(pts["sourcePoint"].get("x") or "0"), expected_x1)
            self.assertEqual(int(pts["sourcePoint"].get("y") or "0"), expected_edge_y)
            self.assertEqual(int(pts["targetPoint"].get("x") or "0"), expected_x1 + 140)
            self.assertEqual(int(pts["targetPoint"].get("y") or "0"), expected_edge_y)

    def test_motion_csharp_and_js_formatting_contracts(self):
        cs = self.outputs["motion_csharp"]
        self.assertNotIn("AnimationCurve Linear", cs)
        for curve_name in ("EaseOut", "EaseIn", "EaseInOut"):
            self.assertIn(f"AnimationCurve {curve_name}", cs)

        js = self.outputs["js"]
        dur_m = re.search(r"duration:\s*\{([^}]+)\}", js)
        assert dur_m is not None
        dur_block = dur_m.group(1)
        dur_lines = [ln.strip() for ln in dur_block.strip().splitlines() if ln.strip()]
        self.assertEqual(len(dur_lines), 4)
        for ln in dur_lines[:-1]:
            self.assertTrue(ln.endswith(","), f"Missing comma on JS duration line: {ln!r}")
        self.assertFalse(dur_lines[-1].endswith(","), f"Unexpected trailing comma: {dur_lines[-1]!r}")

        ease_m = re.search(r"easing:\s*\{([^}]+)\}", js)
        assert ease_m is not None
        ease_block = ease_m.group(1)
        ease_lines = [ln.strip() for ln in ease_block.strip().splitlines() if ln.strip()]
        self.assertEqual(len(ease_lines), 4)
        for ln in ease_lines[:-1]:
            self.assertTrue(ln.endswith(","), f"Missing comma on JS easing line: {ln!r}")
        self.assertFalse(ease_lines[-1].endswith(","), f"Unexpected trailing comma: {ease_lines[-1]!r}")

    def test_texture_svg_coordinates_stroke_widths_and_python_density(self):
        uris = texture_template._build_svg_uris(self.colors["Textures"])
        self.assertEqual(set(uris.keys()), {"dot", "hatch-v", "hatch-h", "hatch-x", "hatch-fwd", "hatch-bwd"})

        def _parse_uri(tid):
            uri_str, sp = uris[tid]
            enc_m = re.search(r'data:image/svg\+xml,([^"]+)"', uri_str)
            assert enc_m is not None
            encoded = enc_m.group(1)
            return ET.fromstring(urllib.parse.unquote(encoded)), sp

        dot_svg, dot_sp = _parse_uri("dot")
        circle = dot_svg[0]
        self.assertAlmostEqual(float(circle.attrib["cx"]), dot_sp / 2)
        self.assertAlmostEqual(float(circle.attrib["cy"]), dot_sp / 2)
        self.assertAlmostEqual(float(circle.attrib["r"]), self.colors["Textures"]["dot"]["radius"])

        hv_svg, hv_sp = _parse_uri("hatch-v")
        self.assertAlmostEqual(float(hv_svg[0].attrib["x1"]), hv_sp / 2)
        self.assertAlmostEqual(float(hv_svg[0].attrib["x2"]), hv_sp / 2)
        self.assertAlmostEqual(float(hv_svg[0].attrib["stroke-width"]), 1.0)

        hh_svg, hh_sp = _parse_uri("hatch-h")
        self.assertAlmostEqual(float(hh_svg[0].attrib["y1"]), hh_sp / 2)
        self.assertAlmostEqual(float(hh_svg[0].attrib["y2"]), hh_sp / 2)

        hx_svg, hx_sp = _parse_uri("hatch-x")
        hx_lines = list(hx_svg[0])
        self.assertEqual(len(hx_lines), 2)
        self.assertAlmostEqual(float(hx_lines[0].attrib["x1"]), hx_sp / 2)
        self.assertAlmostEqual(float(hx_lines[1].attrib["y1"]), hx_sp / 2)

        hf_svg, hf_sp = _parse_uri("hatch-fwd")
        hf_lines = list(hf_svg[0])
        self.assertEqual(len(hf_lines), 3)
        self.assertAlmostEqual(float(hf_lines[1].attrib["x1"]), -hf_sp)
        self.assertAlmostEqual(float(hf_lines[1].attrib["y2"]), -hf_sp)
        self.assertAlmostEqual(float(hf_lines[2].attrib["y1"]), hf_sp * 2)
        self.assertAlmostEqual(float(hf_lines[2].attrib["x2"]), hf_sp * 2)

        hb_svg, hb_sp = _parse_uri("hatch-bwd")
        hb_lines = list(hb_svg[0])
        self.assertEqual(len(hb_lines), 3)
        self.assertAlmostEqual(float(hb_lines[1].attrib["x1"]), -hb_sp)
        self.assertAlmostEqual(float(hb_lines[1].attrib["y2"]), hb_sp * 2)
        self.assertAlmostEqual(float(hb_lines[2].attrib["y1"]), -hb_sp)
        self.assertAlmostEqual(float(hb_lines[2].attrib["x2"]), hb_sp * 2)

        # Custom stroke_width propagates to every line-based SVG texture.
        custom_tex = copy.deepcopy(self.colors["Textures"])
        for k in ("hatch_v", "hatch_h", "hatch_x", "hatch_fwd", "hatch_bwd"):
            custom_tex[k]["stroke_width"] = 3
        custom_uris = texture_template._build_svg_uris(custom_tex)
        for tid in ("hatch-v", "hatch-h", "hatch-x", "hatch-fwd", "hatch-bwd"):
            self.assertIn("stroke-width='3'", custom_uris[tid][0])

        # Python hatch density scales inversely with spacing: int(16 / sp).
        py_frag = texture_template.create_texture_python(self.colors["Textures"])
        self.assertIn('"hatch-v": {"density": 2,', py_frag)
        self.assertIn('"dot": {"density": 1,', py_frag)

    def test_sublime_ui_theme_polarity_flags_and_texture_png_geometry(self):
        dark_theme = json.loads(self.outputs["sublime_dark_theme"])
        light_theme = json.loads(self.outputs["sublime_light_theme"])

        def _by_class(doc, cls_name):
            return [r for r in doc["rules"] if r.get("class") == cls_name]

        self.assertIs(_by_class(dark_theme, "sidebar_tree")[0]["dark_content"], True)
        self.assertIs(_by_class(light_theme, "sidebar_tree")[0]["dark_content"], False)
        self.assertIs(_by_class(dark_theme, "sidebar_tree")[0]["spacer_rows"], True)
        self.assertIs(_by_class(dark_theme, "auto_complete")[0]["dark_content"], True)
        self.assertIs(_by_class(light_theme, "auto_complete")[0]["dark_content"], False)
        self.assertIs(_by_class(dark_theme, "sidebar_heading")[0]["font.bold"], False)
        self.assertIs(_by_class(dark_theme, "quick_panel_label")[0]["fg_blend"], False)
        self.assertIs(_by_class(dark_theme, "auto_complete_hint")[0]["font.italic"], True)
        self.assertIs(_by_class(dark_theme, "kind_label_control")[0]["font.bold"], True)

        # All 6 generated Sublime PNG textures must be mutually distinct and geometrically accurate.
        pngs = self.outputs["sublime_texture_pngs"]
        self.assertEqual(len(set(pngs.values())), 6)

        def _alpha_at(img: Image.Image, xy: tuple[int, int]) -> int:
            px: Any = img.getpixel(xy)
            return int(px[3])

        dot_img = Image.open(io.BytesIO(pngs["dot"]))
        self.assertGreater(_alpha_at(dot_img, (6, 6)), 0)
        self.assertEqual(_alpha_at(dot_img, (0, 0)), 0)

        hv_img = Image.open(io.BytesIO(pngs["hatch-v"]))
        self.assertGreater(_alpha_at(hv_img, (4, 0)), 0)
        self.assertGreater(_alpha_at(hv_img, (4, 7)), 0)
        self.assertEqual(_alpha_at(hv_img, (0, 4)), 0)

        hh_img = Image.open(io.BytesIO(pngs["hatch-h"]))
        self.assertGreater(_alpha_at(hh_img, (0, 4)), 0)
        self.assertGreater(_alpha_at(hh_img, (7, 4)), 0)
        self.assertEqual(_alpha_at(hh_img, (4, 0)), 0)

        hx_img = Image.open(io.BytesIO(pngs["hatch-x"]))
        self.assertGreater(_alpha_at(hx_img, (4, 0)), 0)
        self.assertGreater(_alpha_at(hx_img, (0, 4)), 0)
        self.assertEqual(_alpha_at(hx_img, (0, 0)), 0)

        hf_img = Image.open(io.BytesIO(pngs["hatch-fwd"]))
        hb_img = Image.open(io.BytesIO(pngs["hatch-bwd"]))
        # Backward diagonal (\) hits (0, 0) while forward diagonal (/) hits (0, spacing).
        self.assertGreater(_alpha_at(hb_img, (0, 0)), 0)
        self.assertEqual(_alpha_at(hf_img, (0, 0)), 0)
        self.assertGreater(_alpha_at(hf_img, (5, 5)), 0)

        # Thick diagonal hatches paint wrap-around seam corners for seamless tiling.
        thick_fwd = Image.open(
            io.BytesIO(
                sublime_template.create_sublime_texture_png(
                    {"id": "hatch-fwd", "spacing": 10, "opacity": 0.8, "stroke_width": 3}
                )
            )
        )
        thick_bwd = Image.open(
            io.BytesIO(
                sublime_template.create_sublime_texture_png(
                    {"id": "hatch-bwd", "spacing": 10, "opacity": 0.8, "stroke_width": 3}
                )
            )
        )
        self.assertGreater(_alpha_at(thick_fwd, (9, 9)), 0)
        self.assertGreater(_alpha_at(thick_bwd, (0, 9)), 0)

        # Opacity, radius, and stroke_width clamping & scaling in create_sublime_texture_png.
        zero_alpha_png = sublime_template.create_sublime_texture_png(
            {"id": "dot", "spacing": 12, "opacity": -0.5, "radius": 2.0}
        )
        self.assertEqual(max(Image.open(io.BytesIO(zero_alpha_png)).tobytes()[3::4]), 0)

        full_alpha_png = sublime_template.create_sublime_texture_png(
            {"id": "dot", "spacing": 12, "opacity": 2.0, "radius": 2.0}
        )
        self.assertEqual(max(Image.open(io.BytesIO(full_alpha_png)).tobytes()[3::4]), 255)

        small_dot = Image.open(
            io.BytesIO(
                sublime_template.create_sublime_texture_png({"id": "dot", "spacing": 16, "opacity": 0.5, "radius": 1.0})
            )
        )
        large_dot = Image.open(
            io.BytesIO(
                sublime_template.create_sublime_texture_png({"id": "dot", "spacing": 16, "opacity": 0.5, "radius": 5.0})
            )
        )
        self.assertGreater(
            sum(1 for a in large_dot.tobytes()[3::4] if a > 0),
            sum(1 for a in small_dot.tobytes()[3::4] if a > 0),
        )
        self.assertEqual(max(small_dot.tobytes()[3::4]), round(0.5 * 255))

        thin_v = Image.open(
            io.BytesIO(
                sublime_template.create_sublime_texture_png(
                    {"id": "hatch-v", "spacing": 12, "opacity": 0.6, "stroke_width": 0}
                )
            )
        )
        thick_v = Image.open(
            io.BytesIO(
                sublime_template.create_sublime_texture_png(
                    {"id": "hatch-v", "spacing": 12, "opacity": 0.6, "stroke_width": 4}
                )
            )
        )
        self.assertGreater(sum(1 for a in thin_v.tobytes()[3::4] if a > 0), 0)
        self.assertGreater(
            sum(1 for a in thick_v.tobytes()[3::4] if a > 0),
            sum(1 for a in thin_v.tobytes()[3::4] if a > 0),
        )

    def test_vscode_color_helpers_derived_shades_and_semantic_flags(self):
        self.assertEqual(vscode_template._mix("#000000", "#FFFFFF", 0.5), "#808080")
        self.assertEqual(vscode_template._mix("#FF0000", "#00FF00", 0.25), "#BF4000")
        self.assertEqual(vscode_template._mix("#104080", "#30A0C0", 0.5), "#2070A0")
        self.assertEqual(vscode_template._on_color("#FAF9F5", light="#FFFFFF", dark="#121210"), "#121210")
        self.assertEqual(vscode_template._on_color("#0D0D0C", light="#FFFFFF", dark="#121210"), "#FFFFFF")
        # Luminance right around 0.62 threshold: #9E9E9E -> 158/255 = 0.6196 <= 0.62 -> light; #A0A0A0 -> 160/255 = 0.627 > 0.62 -> dark.
        self.assertEqual(vscode_template._on_color("#9E9E9E", light="#FFFFFF", dark="#121210"), "#FFFFFF")
        self.assertEqual(vscode_template._on_color("#A0A0A0", light="#FFFFFF", dark="#121210"), "#121210")

        dark_doc = json.loads(self.outputs["vscode_dark"])
        light_doc = json.loads(self.outputs["vscode_light"])
        self.assertIs(dark_doc["semanticHighlighting"], True)
        self.assertIs(light_doc["semanticHighlighting"], True)

        sem_dark = dark_doc["semanticTokenColors"]
        self.assertIs(sem_dark["class.declaration"]["bold"], True)
        self.assertIs(sem_dark["parameter"]["italic"], True)
        self.assertIs(sem_dark["comment"]["italic"], True)
        self.assertIs(sem_dark["selfParameter"]["italic"], True)

        sem_light = light_doc["semanticTokenColors"]
        self.assertIs(sem_light["parameter"]["italic"], True)
        self.assertIs(sem_light["comment"]["italic"], True)

        sig = self.colors["Default_Colors"]["Signal_Colors"]
        expected_ia_light = vscode_template._mix(sig["Information"]["hex"], "#FFFFFF", 0.20)
        expected_info_light = vscode_template._mix(sig["Information"]["hex"], "#FFFFFF", 0.25)
        expected_succ_vivid = vscode_template._mix(sig["Start"]["hex"], "#FFFFFF", 0.15)
        expected_end_light = vscode_template._mix(sig["End"]["hex"], "#FFFFFF", 0.35)

        self.assertEqual(sem_dark["class"], expected_ia_light)
        self.assertEqual(sem_dark["method"], expected_info_light)
        self.assertEqual(sem_dark["regexp"], expected_succ_vivid)
        self.assertEqual(sem_dark["decorator"], expected_end_light)

        by_rule_name = {r["name"]: r["settings"] for r in dark_doc["tokenColors"]}
        self.assertEqual(by_rule_name["Type / class"]["foreground"], expected_ia_light)
        self.assertEqual(by_rule_name["Function call"]["foreground"], expected_info_light)
        self.assertEqual(by_rule_name["String — regexp"]["foreground"], expected_succ_vivid)
        self.assertEqual(by_rule_name["Decorator"]["foreground"], expected_end_light)

        pkg_with_repo = json.loads(
            vscode_template.create_vscode_package_json(repository_url="https://github.com/range-et/monad_system")
        )
        self.assertEqual(
            pkg_with_repo["repository"]["url"],
            "https://github.com/range-et/monad_system",
        )


class IconAndMotionGifGeneratorTests(unittest.TestCase):
    """Test branches, fallbacks, and error paths in gen_icon.py and gen_motion_gifs.py."""

    def test_gen_icon_hex_parsing_fallbacks_and_rendered_pixels(self):
        self.assertEqual(gen_icon._hex_rgb("#0D0D0C", (0, 0, 0)), (13, 13, 12))
        self.assertEqual(gen_icon._hex_rgb("F2F0E8", (0, 0, 0)), (242, 240, 232))
        self.assertEqual(gen_icon._hex_rgb("#123", (9, 8, 7)), (9, 8, 7))
        self.assertEqual(gen_icon._hex_rgb("", (9, 8, 7)), (9, 8, 7))
        self.assertEqual(gen_icon._hex_rgb(None, (9, 8, 7)), (9, 8, 7))

        bg, ink = gen_icon._load_theme_ink()
        colors = _load_colors()["Default_Colors"]["General_UI_Colors"]
        self.assertEqual(bg, tuple(colors["Background"]["rgb"]))
        self.assertEqual(ink, tuple(colors["Primary_Text"]["rgb"]))

        # Error branch: missing or unreadable colors.json falls back to carbon + warm white.
        with mock.patch("builtins.open", side_effect=OSError("disk error")):
            self.assertEqual(gen_icon._load_theme_ink(), ((13, 13, 12), (242, 240, 232)))

        with tempfile.TemporaryDirectory() as tmp:
            icon_path = Path(tmp) / "nested" / "icon_test.png"
            gen_icon.generate(str(icon_path), size=48)
            # Second write into existing directory exercises os.makedirs(..., exist_ok=True).
            gen_icon.generate(str(icon_path), size=48)
            self.assertTrue(icon_path.is_file())
            with Image.open(icon_path) as img:
                self.assertEqual(img.size, (48, 48))
                self.assertEqual(img.mode, "RGB")
                self.assertEqual(img.getpixel((0, 0)), bg)
                self.assertEqual(img.getpixel((24, 24)), ink)
                self.assertEqual(img.getpixel((39, 24)), bg)
                # Hand-derived 4x supersampled outer-ring subpixel averages from bg and ink:
                # At x=40 (subpixels 160..163, dx=64..67, ring [65.5, 68.5]): 8/16 subpixels hit ink, 8/16 hit bg.
                # At x=41 (subpixels 164..167, dx=68..71, ring [65.5, 68.5]): 4/16 subpixels hit ink, 12/16 hit bg.
                expected_x40 = tuple((8 * i + 8 * b) // 16 for i, b in zip(ink, bg, strict=True))
                expected_x41 = tuple((4 * i + 12 * b) // 16 for i, b in zip(ink, bg, strict=True))
                self.assertEqual(img.getpixel((40, 24)), expected_x40)
                self.assertEqual(img.getpixel((41, 24)), expected_x41)
                self.assertEqual(img.getpixel((42, 24)), bg)

    def test_gen_motion_gifs_branches_missing_motion_and_font_fallbacks(self):
        self.assertEqual(gen_motion_gifs._hex_rgb("#151514", (0, 0, 0)), (21, 21, 20))
        self.assertEqual(gen_motion_gifs._hex_rgb("bad", (1, 2, 3)), (1, 2, 3))
        self.assertEqual(
            gen_motion_gifs._ui_hex({"Background": {"hex": "#112233"}}, "Background", "#000000"), "#112233"
        )
        self.assertEqual(gen_motion_gifs._ui_hex({}, "Background", "#000000"), "#000000")
        self.assertEqual(gen_motion_gifs._ui_hex(None, "Background", "#000000"), "#000000")

        # Font fallback branch when no system TrueType font filenames resolve.
        orig_truetype = gen_motion_gifs.ImageFont.truetype

        def _fail_named_fonts(font, *args, **kwargs):
            if isinstance(font, str):
                raise OSError("no named font")
            return orig_truetype(font, *args, **kwargs)

        with mock.patch.object(gen_motion_gifs.ImageFont, "truetype", side_effect=_fail_named_fonts):
            fallback_font = gen_motion_gifs._load_font(14)
            self.assertIsNotNone(fallback_font)

        # Bezier math branches: linear (None), cubic endpoints, and near-zero derivative break.
        self.assertIsNone(gen_motion_gifs.parse_bezier("linear"))
        self.assertEqual(gen_motion_gifs.bezier_y(None, 0.42), 0.42)
        pts = gen_motion_gifs.parse_bezier("cubic-bezier(0.16, 1, 0.3, 1)")
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 0.0), 0.0, places=5)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 0.5), 0.97178, places=4)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 1.0), 1.0, places=5)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y((0.0, 0.5, 0.0, 0.5), 0.0), 0.0, places=5)

        # Empty easings / durations early-return branches.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            gen_motion_gifs.gen_easing_gif({"easings": {}}, {}, tmp_dir / "unused_ease.gif")
            gen_motion_gifs.gen_duration_gif({"durations": {}}, {}, tmp_dir / "unused_dur.gif")
            self.assertFalse((tmp_dir / "unused_ease.gif").exists())
            self.assertFalse((tmp_dir / "unused_dur.gif").exists())

            # Optional Motion omitted from colors.json must succeed with exit code 0 (no KeyError).
            no_motion_json = tmp_dir / "no_motion.json"
            data_no_motion = _load_colors()
            data_no_motion.pop("Motion", None)
            no_motion_json.write_text(json.dumps(data_no_motion), encoding="utf-8")
            rc = gen_motion_gifs.main(json_path=no_motion_json, out_dir=tmp_dir / "out_empty")
            self.assertEqual(rc, 0)
            self.assertFalse((tmp_dir / "out_empty" / "motion_easing_curves.gif").exists())

            # Full Motion section renders both animated GIFs even if Default_Colors is omitted.
            compact_motion = {
                "durations": {
                    "fast": {"ms": 40},
                    "base": {"ms": 80},
                },
                "easings": {
                    "linear": {"css": "linear"},
                    "ease_out": {"css": "cubic-bezier(0.16, 1, 0.3, 1)"},
                },
            }
            minimal_motion_json = tmp_dir / "minimal_motion.json"
            minimal_motion_json.write_text(
                json.dumps({"Motion": compact_motion}),
                encoding="utf-8",
            )
            out_gifs = tmp_dir / "out_gifs"
            rc_full = gen_motion_gifs.main(json_path=minimal_motion_json, out_dir=out_gifs)
            self.assertEqual(rc_full, 0)
            for gif_name in ("motion_easing_curves.gif", "motion_durations.gif"):
                gif_path = out_gifs / gif_name
                self.assertTrue(gif_path.is_file())
                with Image.open(gif_path) as gif_img:
                    self.assertEqual(gif_img.size, (880, 250))
                    self.assertTrue(getattr(gif_img, "is_animated", False))
                    self.assertGreater(getattr(gif_img, "n_frames", 1), 1)

    def test_matrix_stat_specificity_and_html_label_type_rules(self):
        css = cc.prepare_templates(_load_colors())["css_library"]
        for mod in ("signal", "success", "warning", "error"):
            self.assertIn(f".monad-matrix > .atomos-stat--{mod}", css)

        index_html = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
        comp_html = (REPO_ROOT / "samples" / "components.html").read_text(encoding="utf-8")
        dash_html = (REPO_ROOT / "samples" / "dashboard.html").read_text(encoding="utf-8")
        motion_html = (REPO_ROOT / "samples" / "motion.html").read_text(encoding="utf-8")

        self.assertNotIn("<span>MONAD SYSTEM</span>", index_html)
        self.assertNotIn("<span>COMPONENTS</span>", comp_html)
        self.assertNotIn("1.1 SURFACES AND TEXT", comp_html)
        self.assertNotIn("<span>MOTION TOKENS</span>", motion_html)
        self.assertNotIn("SOURCE: colors.json · OUTPUT: build/ · 11 TARGETS", dash_html)

        for selector, html_doc in (
            (".cover__meta", index_html),
            (".sheet-head__meta", comp_html),
            (".sublabel", comp_html),
            (".titlebar__meta", dash_html),
            (".sheet-head__meta", motion_html),
        ):
            rule_match = re.search(re.escape(selector) + r"\s*\{([^}]+)\}", html_doc)
            self.assertIsNotNone(rule_match, f"Missing CSS rule for {selector}")
            assert rule_match is not None
            self.assertIn("var(--font-sans)", rule_match.group(1))
            self.assertNotIn("var(--font-mono)", rule_match.group(1))


if __name__ == "__main__":
    unittest.main()
