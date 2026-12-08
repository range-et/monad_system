"""Property-based (Hypothesis) and 100% branch/error-path tests for all src/ modules."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import compile_color as cc
import extract_nasa
import gen_icon
import gen_motion_gifs
import preview_render
from templates import (
    drawio_template,
    sublime_template,
    texture_template,
    vscode_template,
)

# Deterministic Hypothesis profile so local and CI runs are 100% reproducible.
settings.register_profile("ci_deterministic", max_examples=60, derandomize=True, deadline=None)
settings.load_profile("ci_deterministic")

_HEX_STRATEGY = st.builds(
    lambda r, g, b: f"#{r:02X}{g:02X}{b:02X}",
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=0, max_value=255),
)


class HypothesisColorAndCurvePropertyTests(unittest.TestCase):
    """Property-based tests over generated hex colors, blend ratios, and bezier curves."""

    @given(
        hex_color=_HEX_STRATEGY,
        factor=st.floats(min_value=0.0, max_value=3.0, allow_nan=False, allow_infinity=False),
    )
    def test_darken_preserves_valid_hex_bounds_and_identity_at_one(self, hex_color: str, factor: float) -> None:
        out = cc._darken(hex_color, factor)
        self.assertEqual(len(out), 7)
        self.assertTrue(out.startswith("#"))
        channels = [int(out[i : i + 2], 16) for i in (1, 3, 5)]
        for ch in channels:
            self.assertGreaterEqual(ch, 0)
            self.assertLessEqual(ch, 255)
        self.assertEqual(cc._darken(hex_color, 1.0), hex_color)
        self.assertEqual(cc._darken(hex_color, 0.0), "#000000")

    @given(
        fg=_HEX_STRATEGY,
        bg=_HEX_STRATEGY,
        opacity=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    )
    def test_blend_and_vscode_mix_satisfy_idempotence_endpoints_and_symmetry(
        self,
        fg: str,
        bg: str,
        opacity: float,
    ) -> None:
        self.assertEqual(cc._blend(fg, fg, opacity), fg)
        self.assertEqual(cc._blend(fg, bg, 0.0), bg)
        self.assertEqual(cc._blend(fg, bg, 1.0), fg)
        self.assertEqual(cc._blend(fg, bg, 0.5), cc._blend(bg, fg, 0.5))

        self.assertEqual(vscode_template._mix(fg, fg, opacity), fg)
        self.assertEqual(vscode_template._mix(fg, bg, 0.0), fg)
        self.assertEqual(vscode_template._mix(fg, bg, 1.0), bg)

    @given(
        hex_color=_HEX_STRATEGY,
        delta=st.integers(min_value=-300, max_value=300),
    )
    def test_shift_bg_clamps_within_byte_bounds(self, hex_color: str, delta: int) -> None:
        shifted = cc._shift_bg(hex_color, delta)
        self.assertEqual(len(shifted), 7)
        for idx in (1, 3, 5):
            val = int(shifted[idx : idx + 2], 16)
            self.assertGreaterEqual(val, 0)
            self.assertLessEqual(val, 255)
        if delta == 0:
            self.assertEqual(shifted, hex_color)

    @given(
        r=st.integers(min_value=0, max_value=255),
        g=st.integers(min_value=0, max_value=255),
        b=st.integers(min_value=0, max_value=255),
        alpha=st.floats(min_value=-2.0, max_value=2.0, allow_nan=False, allow_infinity=False),
    )
    def test_rgba_alpha_clamps_valid_rgba_strings_and_hex_rgb_roundtrips(
        self,
        r: int,
        g: int,
        b: int,
        alpha: float,
    ) -> None:
        rgba = f"rgba({r}, {g}, {b}, {alpha:.4f})"
        parsed = cc._rgba_alpha(rgba, default=0.5)
        self.assertGreaterEqual(parsed, 0.0)
        self.assertLessEqual(parsed, 1.0)

        hex_str = f"#{r:02X}{g:02X}{b:02X}"
        self.assertEqual(gen_icon._hex_rgb(hex_str, (0, 0, 0)), (r, g, b))
        self.assertEqual(gen_motion_gifs._hex_rgb(hex_str, (0, 0, 0)), (r, g, b))

    @given(
        x1=st.floats(min_value=0.05, max_value=0.95, allow_nan=False, allow_infinity=False),
        y1=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        x2=st.floats(min_value=0.05, max_value=0.95, allow_nan=False, allow_infinity=False),
        y2=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        x=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    )
    def test_cubic_bezier_roundtrips_and_stays_bounded(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        x: float,
    ) -> None:
        pts = gen_motion_gifs.parse_bezier(f"cubic-bezier({x1:.4f}, {y1:.4f}, {x2:.4f}, {y2:.4f})")
        assert pts is not None
        y = gen_motion_gifs.bezier_y(pts, x)
        self.assertGreaterEqual(y, -1e-6)
        self.assertLessEqual(y, 1.0 + 1e-6)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 0.0), 0.0, places=4)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 1.0), 1.0, places=4)


class CompleteBranchAndErrorPathTests(unittest.TestCase):
    """Cover every remaining branch and error path across all src/ modules."""

    colors: dict[str, Any]

    @classmethod
    def setUpClass(cls) -> None:
        cls.colors = json.loads((REPO_ROOT / "colors.json").read_text(encoding="utf-8"))

    def test_compile_color_main_branches_visualize_no_visualize_and_errors(self) -> None:
        json_arg = str(REPO_ROOT / "colors.json")
        with tempfile.TemporaryDirectory() as tmp:
            out_vis = Path(tmp) / "with_vis"
            rc = cc.main(["--json_path", json_arg, "--output_path", str(out_vis)])
            self.assertEqual(rc, 0)
            self.assertTrue((out_vis / "rendered_palette.png").is_file())
            self.assertTrue((out_vis / "monad.css").is_file())

            out_no_vis = Path(tmp) / "no_vis"
            rc_no = cc.main(["--json_path", json_arg, "--output_path", str(out_no_vis), "--no-visualize"])
            self.assertEqual(rc_no, 0)
            self.assertFalse((out_no_vis / "rendered_palette.png").exists())
            self.assertTrue((out_no_vis / "monad.css").is_file())

            # Preview renderer failure logs a warning and still writes all compiled artifacts.
            out_warn = Path(tmp) / "warn_vis"
            with mock.patch("preview_render.render_palette", side_effect=RuntimeError("render boom")):
                rc_warn = cc.main(["--json_path", json_arg, "--output_path", str(out_warn)])
            self.assertEqual(rc_warn, 0)
            self.assertTrue((out_warn / "monad.css").is_file())

            # Missing input JSON logs error and re-raises.
            with self.assertRaises(FileNotFoundError):
                cc.main(["--json_path", str(Path(tmp) / "missing.json"), "--output_path", str(Path(tmp) / "err")])

        # Sublime PNG render exception branch inside prepare_templates.
        with mock.patch.object(cc, "create_sublime_texture_png", side_effect=RuntimeError("pil unavailable")):
            res = cc.prepare_templates(copy.deepcopy(self.colors))
            self.assertEqual(res["sublime_texture_pngs"], {})

    def test_gen_icon_main_and_corrupt_json_branches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_src_file = str(Path(tmp) / "default_root" / "src" / "gen_icon.py")
            with (
                mock.patch.object(gen_icon, "__file__", fake_src_file),
                mock.patch.object(gen_icon, "SCALE", 1),
            ):
                rc = gen_icon.main(root_dir=tmp)
                self.assertEqual(rc, 0)
                self.assertTrue((Path(tmp) / "assets" / "icon.png").is_file())
                self.assertTrue((Path(tmp) / "assets" / "icon_128.png").is_file())
                self.assertTrue((Path(tmp) / "build" / "themes" / "vscode" / "icon.png").is_file())

                # Default root_dir=None branch writes into tmp/default_root without touching repo files.
                self.assertEqual(gen_icon.main(root_dir=None), 0)
                self.assertTrue((Path(tmp) / "default_root" / "assets" / "icon.png").is_file())

        # Malformed JSON inside colors.json falls back cleanly.
        m_open = mock.mock_open(read_data="{not valid json")
        with mock.patch("builtins.open", m_open):
            self.assertEqual(gen_icon._load_theme_ink(), ((13, 13, 12), (242, 240, 232)))

    def test_gen_motion_gifs_remaining_branches_and_partial_inputs(self) -> None:
        # _ui_hex when entry exists but is not a dict (e.g. a bare string).
        self.assertEqual(gen_motion_gifs._ui_hex({"Background": "#123456"}, "Background", "#000000"), "#000000")

        # _load_font when first font fails and second candidate succeeds.
        orig_truetype = gen_motion_gifs.ImageFont.truetype
        calls = {"n": 0}

        def _fail_first_only(font: object, *args: object, **kwargs: object) -> object:
            if isinstance(font, str):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise OSError("first font missing")
                return mock.sentinel.second_font
            return orig_truetype(font, *args, **kwargs)  # type: ignore[arg-type]

        with mock.patch.object(gen_motion_gifs.ImageFont, "truetype", side_effect=_fail_first_only):
            self.assertIs(gen_motion_gifs._load_font(14), mock.sentinel.second_font)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # Empty dict Motion (`"Motion": {}`) exercises `or not motion` branch.
            empty_motion_path = tmp_dir / "empty_motion.json"
            empty_motion_path.write_text(json.dumps({"Motion": {}}), encoding="utf-8")
            self.assertEqual(gen_motion_gifs.main(json_path=empty_motion_path, out_dir=tmp_dir / "out1"), 0)

            # Default_Colors=None and partial easing/duration entries without css/ms keys.
            partial_path = tmp_dir / "partial_motion.json"
            partial_path.write_text(
                json.dumps(
                    {
                        "Default_Colors": None,
                        "Motion": {
                            "durations": {"zero": {}},
                            "easings": {"custom_curve": {}},
                        },
                    }
                ),
                encoding="utf-8",
            )
            out2 = tmp_dir / "out2"
            self.assertEqual(gen_motion_gifs.main(json_path=partial_path, out_dir=out2), 0)
            self.assertTrue((out2 / "motion_easing_curves.gif").is_file())
            self.assertTrue((out2 / "motion_durations.gif").is_file())

    def test_preview_render_rgb_extraction_and_fallbacks(self) -> None:
        self.assertEqual(preview_render._rgb({"rgb": [10, 20, 30, 99]}, fallback=(1, 2, 3)), (10, 20, 30))
        self.assertEqual(preview_render._rgb({}, fallback=(4, 5, 6)), (4, 5, 6))
        self.assertEqual(preview_render._rgb({"rgb": [1, 2]}, fallback=(4, 5, 6)), (4, 5, 6))

    def test_preview_render_all_branches_and_canvas_resizing(self) -> None:

        # Unknown texture id leaves tile solid chip_bg without raising.
        canvas = Image.new("RGB", (40, 40), (0, 0, 0))
        preview_render._draw_texture_pattern(
            canvas,
            0,
            0,
            20,
            20,
            {"id": "unknown-pattern", "spacing": 8},
            (255, 255, 255),
            (10, 20, 30),
        )
        self.assertEqual(canvas.getpixel((5, 5)), (10, 20, 30))

        orig_truetype = preview_render.ImageFont.truetype

        def _fail_named_fonts(font: object, *args: object, **kwargs: object) -> object:
            if isinstance(font, str):
                raise OSError("missing font")
            return orig_truetype(font, *args, **kwargs)  # type: ignore[arg-type]

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Font fallback + shorter initial height so `new_height > img.height` expands canvas,
            #    plus a bright signal color (`#F0F0F0`) so `chip_text = paper_ink` branch runs.
            bright_sig_data = copy.deepcopy(self.colors)
            bright_sig_data["Default_Colors"]["Signal_Colors"]["Warning"]["rgb"] = [240, 240, 240]
            bright_sig_data["Default_Colors"]["Signal_Colors"]["Warning"]["hex"] = "#F0F0F0"
            with mock.patch.object(preview_render.ImageFont, "truetype", side_effect=_fail_named_fonts):
                preview_render.render_palette(bright_sig_data, tmp, width=2200, height=900)
            with Image.open(Path(tmp) / "rendered_palette.png") as rendered:
                exact_height = rendered.height
                self.assertGreater(exact_height, 900)

            # 2) Exact matching height so `if texture_bottom + 60 != img.height:` takes False branch.
            preview_render.render_palette(self.colors, tmp, width=2200, height=exact_height)

            # 3) Empty Textures dict so `else: img = img.crop(...)` branch runs.
            no_tex_data = copy.deepcopy(self.colors)
            no_tex_data.pop("Textures", None)
            preview_render.render_palette(no_tex_data, tmp, width=2200, height=2400)

    def test_template_optional_branches_in_drawio_sublime_texture_and_vscode(self) -> None:
        self.assertIn("dashed=1;", drawio_template._node("#000000", "#111111", "#FFFFFF", extra="dashed=1"))
        self.assertIn("fontStyle=1;", drawio_template._text("#FFFFFF", extra="fontStyle=1"))

        with mock.patch.object(sublime_template, "_PIL_OK", False), self.assertRaises(RuntimeError):
            sublime_template.create_sublime_texture_png({"id": "dot", "spacing": 8})

        # Unknown texture id in sublime_template and texture_template.
        blank_png = sublime_template.create_sublime_texture_png({"id": "unknown", "spacing": 8})
        with Image.open(Path(REPO_ROOT / "assets" / "icon_128.png")) as _:
            pass
        self.assertTrue(blank_png.startswith(b"\x89PNG"))

        self.assertEqual(
            texture_template._build_svg_uris({"custom": {"id": "unknown", "spacing": 8, "opacity": 0.5}}),
            {},
        )
        self.assertEqual(texture_template.create_texture_css_fragment({}), "")
        self.assertEqual(texture_template.create_texture_python({}), "")
        self.assertEqual(texture_template.create_texture_csharp({}), "")
        self.assertEqual(texture_template.create_texture_swiftui({}), "")

        # Direct keyword-arg palette builders when palette=None in vscode_template.
        dark_direct = json.loads(vscode_template.create_vscode_dark_theme(bg="#0D0D0C"))
        light_direct = json.loads(vscode_template.create_vscode_light_theme(bg="#F4F2EC"))
        self.assertEqual(dark_direct["colors"]["editor.background"], "#0D0D0C")
        self.assertEqual(light_direct["colors"]["editor.background"], "#F4F2EC")

    def test_extract_nasa_offline_with_mocked_gemini_client(self) -> None:
        self.assertEqual(extract_nasa.strip_code_fences("plain text"), "plain text")
        self.assertEqual(extract_nasa.strip_code_fences('```json\n{"a": 1}\n```'), '{"a": 1}')
        self.assertEqual(extract_nasa.strip_code_fences('```{"a": 1}'), '```{"a": 1}')
        self.assertEqual(extract_nasa.strip_code_fences('```json\n{"a": 1}'), '{"a": 1}')

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            env_file = tmp_dir / ".env"
            pdf_file = tmp_dir / "manual.pdf"
            md_out = tmp_dir / "docs" / "manual.md"
            json_out = tmp_dir / "bench" / "system.json"

            with (
                mock.patch.object(extract_nasa, "ENV_PATH", env_file),
                mock.patch.object(extract_nasa, "PDF_PATH", pdf_file),
                mock.patch.object(extract_nasa, "MD_OUT", md_out),
                mock.patch.object(extract_nasa, "JSON_OUT", json_out),
                mock.patch.object(extract_nasa.time, "sleep"),
            ):
                # 1) Missing .env raises SystemExit.
                with self.assertRaises(SystemExit):
                    extract_nasa.load_api_key()

                # 2) .env without GEMENI_KEY (with comments, blanks, and malformed lines) raises SystemExit.
                env_file.write_text("\n# comment\nINVALID_LINE\nOTHER=1\n", encoding="utf-8")
                with self.assertRaises(SystemExit):
                    extract_nasa.load_api_key()

                # 3) Valid quoted GEMENI_KEY loads cleanly.
                env_file.write_text('GEMENI_KEY="test-key-value"\n', encoding="utf-8")
                self.assertEqual(extract_nasa.load_api_key(), "test-key-value")

                # 4) main() with missing PDF raises SystemExit.
                with self.assertRaises(SystemExit):
                    extract_nasa.main()

                pdf_file.write_bytes(b"%PDF-1.4 mock")

                # 5) upload_pdf: PROCESSING -> ACTIVE transition, unnamed handle error, and FAILED state error.
                proc_file = types.SimpleNamespace(
                    name="files/123",
                    state=types.SimpleNamespace(name="PROCESSING"),
                )
                active_file = types.SimpleNamespace(
                    name="files/123",
                    state=types.SimpleNamespace(name="ACTIVE"),
                )
                fake_client = mock.MagicMock()
                fake_client.files.upload.return_value = proc_file
                fake_client.files.get.return_value = active_file
                uploaded = extract_nasa.upload_pdf(fake_client)
                self.assertEqual(uploaded.name, "files/123")

                unnamed_proc = types.SimpleNamespace(
                    name=None,
                    state=types.SimpleNamespace(name="PROCESSING"),
                )
                fake_client.files.upload.return_value = unnamed_proc
                with self.assertRaises(SystemExit):
                    extract_nasa.upload_pdf(fake_client)

                failed_file = types.SimpleNamespace(name="files/999", state=None)
                fake_client.files.upload.return_value = failed_file
                with self.assertRaises(SystemExit):
                    extract_nasa.upload_pdf(fake_client)

                # 6) main() happy path (fenced markdown + valid JSON + usage metadata + delete cleanup exception).
                fake_client.files.upload.return_value = active_file
                fake_client.models.generate_content.side_effect = [
                    types.SimpleNamespace(text="```markdown\n# Manual\n```", usage_metadata={"tokens": 10}),
                    types.SimpleNamespace(text='```json\n{"colors": [{"name": "Red"}]}\n```', usage_metadata=None),
                ]
                fake_client.files.delete.side_effect = RuntimeError("cleanup network glitch")

                with mock.patch.object(extract_nasa.genai, "Client", return_value=fake_client):
                    self.assertEqual(extract_nasa.main(), 0)
                self.assertEqual(md_out.read_text(encoding="utf-8"), "# Manual")
                self.assertEqual(json.loads(json_out.read_text(encoding="utf-8"))["colors"][0]["name"], "Red")

                # Also exercise normal `client.files.delete` return without exception.
                fake_client.files.delete.side_effect = None
                fake_client.models.generate_content.side_effect = [
                    types.SimpleNamespace(text="# Clean", usage_metadata=None),
                    types.SimpleNamespace(text='{"colors": []}', usage_metadata=None),
                ]
                with mock.patch.object(extract_nasa.genai, "Client", return_value=fake_client):
                    self.assertEqual(extract_nasa.main(), 0)

                # 7) main() when markdown has no fence, JSON is invalid -> writes .raw.txt and returns 2,
                #    and pdf_file.name is None in finally block.
                unnamed_active = types.SimpleNamespace(
                    name=None,
                    state=types.SimpleNamespace(name="ACTIVE"),
                )
                fake_client.files.upload.return_value = unnamed_active
                fake_client.models.generate_content.side_effect = [
                    types.SimpleNamespace(text="# Plain Markdown", usage_metadata=None),
                    types.SimpleNamespace(text="not-json", usage_metadata=None),
                ]
                with mock.patch.object(extract_nasa.genai, "Client", return_value=fake_client):
                    self.assertEqual(extract_nasa.main(), 2)
                self.assertTrue(json_out.with_suffix(".raw.txt").is_file())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
