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
from tests import repo_checks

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

    def test_repo_checks_scan_secrets_runs_staged_and_history_scans(self) -> None:
        # Staged .env file must fail immediately before running gitleaks.
        with (
            mock.patch.object(repo_checks, "_tracked_files", return_value=[]),
            mock.patch.object(repo_checks, "_staged_files", return_value=[REPO_ROOT / ".env"]),
        ):
            self.assertEqual(repo_checks.check_scan_secrets(), 1)

        # Clean repo runs both `gitleaks git --staged` and `gitleaks git`.
        invoked: list[list[str]] = []

        def _fake_run(cmd: list[str], **_kwargs: object) -> types.SimpleNamespace:
            invoked.append(cmd)
            return types.SimpleNamespace(returncode=0)

        with (
            mock.patch.object(repo_checks, "_tracked_files", return_value=[]),
            mock.patch.object(repo_checks, "_staged_files", return_value=[]),
            mock.patch.object(repo_checks, "_resolve_gitleaks_binary", return_value="gitleaks"),
            mock.patch.object(repo_checks.subprocess, "run", side_effect=_fake_run),
        ):
            self.assertEqual(repo_checks.check_scan_secrets(), 0)
        self.assertEqual(len(invoked), 2)
        self.assertIn("--staged", invoked[0])
        self.assertNotIn("--staged", invoked[1])

        # Nonzero exit on staged scan fails immediately without masking the leak.
        with (
            mock.patch.object(repo_checks, "_tracked_files", return_value=[]),
            mock.patch.object(repo_checks, "_staged_files", return_value=[]),
            mock.patch.object(repo_checks, "_resolve_gitleaks_binary", return_value="gitleaks"),
            mock.patch.object(
                repo_checks.subprocess,
                "run",
                return_value=types.SimpleNamespace(returncode=1),
            ),
        ):
            self.assertEqual(repo_checks.check_scan_secrets(), 1)

    def test_repo_checks_audit_deps_passes_reviewed_unfixed_ignores(self) -> None:
        invoked: list[list[str]] = []

        def _fake_run(cmd: list[str], **_kwargs: object) -> types.SimpleNamespace:
            invoked.append(cmd)
            return types.SimpleNamespace(returncode=0)

        with mock.patch.object(repo_checks.subprocess, "run", side_effect=_fake_run):
            self.assertEqual(repo_checks.check_audit_deps(), 0)

        self.assertEqual(len(invoked), 1)
        cmd = invoked[0]
        self.assertIn("pip_audit", cmd)
        self.assertIn("--skip-editable", cmd)
        for vuln_id in sorted(repo_checks.IGNORED_UNFIXED_VULNS):
            idx = cmd.index(vuln_id)
            self.assertEqual(cmd[idx - 1], "--ignore-vuln")

        # Unconstrained and insecure http:// lines must fail before invoking pip_audit.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "requirements.txt").write_text("pillow\n", encoding="utf-8")
            with mock.patch.object(repo_checks, "REPO_ROOT", tmp_root):
                self.assertEqual(repo_checks.check_audit_deps(), 1)

            (tmp_root / "requirements.txt").write_text("http://example.com/pkg.whl\n", encoding="utf-8")
            with mock.patch.object(repo_checks, "REPO_ROOT", tmp_root):
                self.assertEqual(repo_checks.check_audit_deps(), 1)

    def test_preview_render_texture_tiles_and_board_pixels(self) -> None:
        def _count_rgb(img: Image.Image, box: tuple[int, int, int, int], target: tuple[int, int, int]) -> int:
            raw = img.crop(box).tobytes()
            t0, t1, t2 = target
            return sum(1 for i in range(0, len(raw), 3) if raw[i] == t0 and raw[i + 1] == t1 and raw[i + 2] == t2)

        def _count_near_rgb(
            img: Image.Image,
            box: tuple[int, int, int, int],
            target: tuple[int, int, int],
            bg_ref: tuple[int, int, int],
        ) -> int:
            raw = img.crop(box).tobytes()
            t0, t1, t2 = target
            b0, b1, b2 = bg_ref
            hits = 0
            for i in range(0, len(raw), 3):
                r, g, b = raw[i], raw[i + 1], raw[i + 2]
                if (r, g, b) == bg_ref:
                    continue
                if abs(r - t0) + abs(g - t1) + abs(b - t2) < abs(r - b0) + abs(g - b1) + abs(b - b2):
                    hits += 1
            return hits

        # 1) Verify _draw_texture_pattern color blending, spacing clamping (sp<6 vs sp>6),
        #    radius, stroke_width, and exact geometry across all 6 patterns.
        fg = (200, 100, 50)
        bg = (20, 40, 60)
        expected_fill = (
            int(fg[0] * 0.5 + bg[0] * 0.5),
            int(fg[1] * 0.5 + bg[1] * 0.5),
            int(fg[2] * 0.5 + bg[2] * 0.5),
        )
        expected_counts = {
            ("dot", 4): 850,
            ("dot", 8): 516,
            ("hatch-v", 4): 352,
            ("hatch-v", 8): 256,
            ("hatch-h", 4): 352,
            ("hatch-h", 8): 256,
            ("hatch-x", 4): 583,
            ("hatch-x", 8): 448,
            ("hatch-fwd", 4): 429,
            ("hatch-fwd", 8): 316,
            ("hatch-bwd", 4): 430,
            ("hatch-bwd", 8): 316,
        }
        for (tid, sp), exp_count in expected_counts.items():
            canvas = Image.new("RGB", (40, 40), (0, 0, 0))
            preview_render._draw_texture_pattern(
                canvas,
                4,
                4,
                32,
                32,
                {"id": tid, "spacing": sp, "opacity": 0.5, "radius": 2.5, "stroke_width": 2},
                fg,
                bg,
            )
            self.assertEqual(canvas.getpixel((0, 0)), (0, 0, 0))
            self.assertEqual(
                _count_rgb(canvas, (4, 4, 36, 36), expected_fill),
                exp_count,
                f"Unexpected fill pixel count for {tid} sp={sp}",
            )
            if sp == 4:
                if tid == "dot":
                    self.assertEqual(canvas.getpixel((4 + 6, 4 + 6)), expected_fill)
                elif tid == "hatch-v":
                    self.assertEqual(canvas.getpixel((4 + 6, 4 + 0)), expected_fill)
                elif tid == "hatch-h":
                    self.assertEqual(canvas.getpixel((4 + 0, 4 + 6)), expected_fill)
                elif tid == "hatch-x":
                    self.assertEqual(canvas.getpixel((4 + 6, 4 + 0)), expected_fill)
                    self.assertEqual(canvas.getpixel((4 + 0, 4 + 6)), expected_fill)

            # Verify thinner stroke_width / smaller radius strictly reduces fill pixels.
            thin_canvas = Image.new("RGB", (40, 40), (0, 0, 0))
            preview_render._draw_texture_pattern(
                thin_canvas,
                4,
                4,
                32,
                32,
                {"id": tid, "spacing": sp, "opacity": 0.5, "radius": 1.0, "stroke_width": 1},
                fg,
                bg,
            )
            self.assertLess(_count_rgb(thin_canvas, (4, 4, 36, 36), expected_fill), exp_count)

        # 2) Verify render_palette layout, colors, signal contrast, crop, and expand in memory.
        captured: list[Image.Image] = []

        def _capture_save(img_self: Image.Image, *_args: object, **_kwargs: object) -> None:
            captured.append(img_self.copy())

        with mock.patch.object(Image.Image, "save", _capture_save):
            preview_render.render_palette(self.colors, "unused_dir", width=2200, height=2400)
            full_img = captured[-1]
            self.assertEqual(full_img.size, (2200, 1904))

            g_dark = self.colors["Default_Colors"]["General_UI_Colors"]
            g_light = self.colors["Light_Mode"]["General_UI_Colors"]
            sig = self.colors["Default_Colors"]["Signal_Colors"]
            dark_bg = tuple(g_dark["Background"]["rgb"])
            panel_bg = tuple(g_dark["Layer_01"]["rgb"])
            border_rgb = tuple(g_dark["Border"]["rgb"])
            ink_rgb = tuple(g_dark["Primary_Text"]["rgb"])
            paper_ink = tuple(g_light["Primary_Text"]["rgb"])

            # Header ground, title rule bar, and column borders.
            self.assertEqual(full_img.getpixel((10, 10)), dark_bg)
            self.assertEqual(full_img.getpixel((60, 137)), ink_rgb)
            self.assertEqual(full_img.getpixel((2140, 138)), ink_rgb)
            self.assertEqual(full_img.getpixel((60, 166)), border_rgb)
            self.assertEqual(full_img.getpixel((1070, 1176)), border_rgb)
            self.assertEqual(full_img.getpixel((1130, 166)), border_rgb)
            self.assertEqual(full_img.getpixel((2140, 1176)), border_rgb)
            self.assertEqual(full_img.getpixel((70, 180)), panel_bg)

            # Verify every dark and light chip fill in columns 1 and 2 (right half avoids text).
            dark_order = [
                "Background",
                "Layer_01",
                "Layer_02",
                "Layer_03",
                "Primary_Text",
                "Secondary_Text",
                "Disabled_Text",
                "Border",
                "Border_Subtle",
            ]
            for idx, tok_key in enumerate(dark_order):
                cy = 244 + idx * (84 + 12) + 42
                self.assertEqual(full_img.getpixel((800, cy)), tuple(g_dark[tok_key]["rgb"]))
                self.assertEqual(full_img.getpixel((1870, cy)), tuple(g_light[tok_key]["rgb"]))

            # Sample bars at column bottom (background and primary/secondary text samples).
            self.assertEqual(full_img.getpixel((1000, 1130)), dark_bg)
            self.assertEqual(full_img.getpixel((2050, 1130)), tuple(g_light["Layer_01"]["rgb"]))
            self.assertGreater(_count_near_rgb(full_img, (84, 1110, 450, 1162), ink_rgb, dark_bg), 10)
            self.assertGreater(
                _count_near_rgb(full_img, (570, 1110, 950, 1162), tuple(g_dark["Secondary_Text"]["rgb"]), dark_bg),
                10,
            )

            # Section titles and chip labels sit in their designated bands.
            sub_rgb = tuple(g_dark["Secondary_Text"]["rgb"])
            self.assertGreater(_count_near_rgb(full_img, (80, 182, 550, 226), ink_rgb, panel_bg), 10)
            self.assertGreater(_count_near_rgb(full_img, (1150, 182, 1620, 226), ink_rgb, panel_bg), 10)
            self.assertGreater(_count_near_rgb(full_img, (80, 1230, 450, 1274), ink_rgb, panel_bg), 10)
            self.assertGreater(_count_near_rgb(full_img, (80, 1612, 450, 1656), ink_rgb, panel_bg), 10)
            self.assertGreater(_count_near_rgb(full_img, (92, 1672 + 104, 300, 1672 + 134), sub_rgb, dark_bg), 5)

            # Column chip text contrast: top band (name) and bottom band (token), with clean left/top margin.
            light_bg = tuple(g_light["Background"]["rgb"])
            self.assertEqual(_count_near_rgb(full_img, (85, 245, 95, 327), ink_rgb, dark_bg), 0)
            self.assertEqual(_count_near_rgb(full_img, (85, 245, 400, 253), ink_rgb, dark_bg), 0)
            self.assertGreater(_count_near_rgb(full_img, (96, 254, 400, 284), ink_rgb, dark_bg), 8)
            self.assertGreater(_count_near_rgb(full_img, (96, 286, 400, 324), ink_rgb, dark_bg), 8)
            self.assertGreater(_count_near_rgb(full_img, (1166, 254, 1470, 284), paper_ink, light_bg), 8)
            self.assertGreater(
                _count_near_rgb(full_img, (96, 244 + 4 * 96 + 8, 400, 244 + 4 * 96 + 78), paper_ink, ink_rgb),
                10,
            )

            # Luminance threshold boundary (< 138 vs >= 138) on column and signal chips.
            lum_data = copy.deepcopy(self.colors)
            lum_data["Default_Colors"]["General_UI_Colors"]["Layer_02"]["rgb"] = [0, 255, 0]
            lum_data["Default_Colors"]["General_UI_Colors"]["Layer_03"]["rgb"] = [255, 0, 0]
            lum_data["Default_Colors"]["Signal_Colors"]["Information"]["rgb"] = [0, 255, 0]
            lum_data["Default_Colors"]["Signal_Colors"]["Start"]["rgb"] = [255, 0, 0]
            preview_render.render_palette(lum_data, "unused_dir", width=2200, height=1904)
            lum_img = captured[-1]
            self.assertGreater(
                _count_near_rgb(lum_img, (96, 244 + 2 * 96 + 8, 400, 244 + 2 * 96 + 78), paper_ink, (0, 255, 0)),
                10,
            )
            self.assertGreater(
                _count_near_rgb(lum_img, (96, 244 + 3 * 96 + 8, 400, 244 + 3 * 96 + 78), ink_rgb, (255, 0, 0)),
                10,
            )
            self.assertGreater(_count_near_rgb(lum_img, (94, 1298, 400, 1380), paper_ink, (0, 255, 0)), 10)
            self.assertGreater(
                _count_near_rgb(lum_img, (84 + 2 * 682 + 10, 1298, 84 + 2 * 682 + 300, 1380), ink_rgb, (255, 0, 0)),
                10,
            )

            # Verify all 6 signal cards (3 per row, 2 rows) and NASA Red white-ink contrast.
            sig_order = [
                sig["Information"],
                sig["Warning"],
                sig["Start"],
                sig["End"],
                sig["Alert"],
                g_dark["Disabled_Text"],
            ]
            for idx, node in enumerate(sig_order):
                cx = 84 + (idx % 3) * (668 + 14) + 500
                cy = 1212 + 78 + (idx // 3) * (104 + 16) + 50
                self.assertEqual(full_img.getpixel((cx, cy)), tuple(node["rgb"]))

            # NASA Red chip uses warm-white ink_rgb text; bright Warning chip uses dark paper_ink text.
            nasa_rgb = tuple(sig["Alert"]["rgb"])
            warn_rgb = tuple(sig["Warning"]["rgb"])
            nasa_text_box = (
                84 + 1 * (668 + 14) + 10,
                1212 + 78 + 120 + 8,
                84 + 1 * (668 + 14) + 300,
                1212 + 78 + 120 + 80,
            )
            warn_text_box = (84 + 1 * (668 + 14) + 10, 1212 + 78 + 8, 84 + 1 * (668 + 14) + 300, 1212 + 78 + 80)
            self.assertGreater(_count_near_rgb(full_img, nasa_text_box, ink_rgb, nasa_rgb), 15)
            self.assertGreater(_count_near_rgb(full_img, warn_text_box, paper_ink, warn_rgb), 15)

            # Explicit NASA Red hex override keeps warm-white ink even when RGB luminance >= 138.
            bright_nasa = copy.deepcopy(self.colors)
            bright_nasa["Default_Colors"]["Signal_Colors"]["Alert"]["rgb"] = [230, 230, 230]
            bright_nasa["Default_Colors"]["Signal_Colors"]["Alert"]["hex"] = "#E4002B"
            preview_render.render_palette(bright_nasa, "unused_dir", width=2200, height=1904)
            self.assertGreater(_count_near_rgb(captured[-1], nasa_text_box, ink_rgb, (230, 230, 230)), 15)

            # Texture panel & all 6 texture tiles render blended pattern pixels.
            for idx in range(6):
                tx = 84 + idx * (324 + 14) + 4
                ty = 1672 + 4
                self.assertGreater(
                    _count_rgb(full_img, (tx, ty, tx + 316, ty + 100), dark_bg),
                    1000,
                )
                self.assertEqual(full_img.getpixel((tx - 4, ty - 4)), border_rgb)

            # Shorter initial height expands canvas to exact same size.
            preview_render.render_palette(self.colors, "unused_dir", width=2200, height=900)
            self.assertEqual(captured[-1].size, (2200, 1904))
            self.assertEqual(captured[-1].getpixel((100, 137)), ink_rgb)

            # Without Textures, canvas crops right below Signal Colors section.
            no_tex = copy.deepcopy(self.colors)
            no_tex.pop("Textures", None)
            preview_render.render_palette(no_tex, "unused_dir", width=2200, height=2400)
            self.assertEqual(captured[-1].size, (2200, 1618))

    def test_gen_motion_gifs_frame_geometry_colors_and_math(self) -> None:
        def _count_rgb(img: Image.Image, box: tuple[int, int, int, int], target: tuple[int, int, int]) -> int:
            raw = img.crop(box).tobytes()
            t0, t1, t2 = target
            return sum(1 for i in range(0, len(raw), 3) if raw[i] == t0 and raw[i + 1] == t1 and raw[i + 2] == t2)

        def _count_near_rgb(
            img: Image.Image,
            box: tuple[int, int, int, int],
            target: tuple[int, int, int],
            bg_ref: tuple[int, int, int],
        ) -> int:
            raw = img.crop(box).tobytes()
            t0, t1, t2 = target
            b0, b1, b2 = bg_ref
            hits = 0
            for i in range(0, len(raw), 3):
                r, g, b = raw[i], raw[i + 1], raw[i + 2]
                if (r, g, b) == bg_ref:
                    continue
                if abs(r - t0) + abs(g - t1) + abs(b - t2) < abs(r - b0) + abs(g - b1) + abs(b - b2):
                    hits += 1
            return hits

        self.assertEqual(gen_motion_gifs._hex_rgb("#151514", (0, 0, 0)), (21, 21, 20))
        self.assertEqual(gen_motion_gifs._hex_rgb("bad", (1, 2, 3)), (1, 2, 3))
        self.assertEqual(
            gen_motion_gifs._ui_hex({"Background": {"hex": "#112233"}}, "Background", "#000000"), "#112233"
        )
        self.assertEqual(gen_motion_gifs._ui_hex({"Background": "not-dict"}, "Background", "#000000"), "#000000")
        self.assertEqual(gen_motion_gifs._ui_hex(None, "Background", "#000000"), "#000000")

        self.assertIsNone(gen_motion_gifs.parse_bezier("linear"))
        self.assertEqual(gen_motion_gifs.bezier_y(None, 0.42), 0.42)
        pts = gen_motion_gifs.parse_bezier("cubic-bezier(0.16, 1, 0.3, 1)")
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 0.0), 0.0, places=5)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 0.25), 0.8256, places=3)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 0.5), 0.97178, places=4)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y(pts, 1.0), 1.0, places=5)
        self.assertAlmostEqual(gen_motion_gifs.bezier_y((0.0, 0.5, 0.0, 0.5), 0.0), 0.0, places=5)

        saved_gifs: list[dict[str, Any]] = []

        def _capture_gif_save(img_self: Image.Image, out_path: object, **kwargs: Any) -> None:
            saved_gifs.append({"path": Path(str(out_path)), "first": img_self, "kwargs": kwargs})

        compact_motion = {
            "durations": {"fast": {"ms": 40}, "base": {"ms": 80}},
            "easings": {
                "linear": {"css": "linear"},
                "ease_out": {"css": "cubic-bezier(0.16, 1, 0.3, 1)"},
            },
        }
        custom_ui = {
            "Background": {"hex": "#101214"},
            "Layer_01": {"hex": "#202224"},
            "Border_Subtle": {"hex": "#303234"},
            "Border": {"hex": "#404244"},
            "Primary_Text": {"hex": "#F0F2F4"},
            "Secondary_Text": {"hex": "#20D080"},
            "Disabled_Text": {"hex": "#D04020"},
        }
        c_bg = (16, 18, 20)
        c_panel = (32, 34, 36)
        c_grid = (48, 50, 52)
        c_rule = (64, 66, 68)
        c_ink = (240, 242, 244)
        c_sub = (32, 208, 128)
        c_dis = (208, 64, 32)

        def _count_near_hue(
            img: Image.Image,
            box: tuple[int, int, int, int],
            target: tuple[int, int, int],
            bg_ref: tuple[int, int, int],
            other_ref: tuple[int, int, int],
        ) -> int:
            raw = img.crop(box).tobytes()
            t0, t1, t2 = target
            b0, b1, b2 = bg_ref
            o0, o1, o2 = other_ref
            hits = 0
            for i in range(0, len(raw), 3):
                r, g, b = raw[i], raw[i + 1], raw[i + 2]
                if (r, g, b) == bg_ref:
                    continue
                d_target = abs(r - t0) + abs(g - t1) + abs(b - t2)
                d_bg = abs(r - b0) + abs(g - b1) + abs(b - b2)
                d_other = abs(r - o0) + abs(g - o1) + abs(b - o2)
                if d_target < d_bg and d_target < d_other:
                    hits += 1
            return hits

        orig_image_new = Image.new
        alloc_counter = {"n": 0}

        def _bounded_image_new(*args: Any, **kwargs: Any) -> Image.Image:
            alloc_counter["n"] += 1
            if alloc_counter["n"] > 200:
                raise MemoryError("Mutant exceeded frame allocation budget")
            return orig_image_new(*args, **kwargs)

        with (
            mock.patch.object(Image.Image, "save", _capture_gif_save),
            mock.patch.object(gen_motion_gifs.Image, "new", side_effect=_bounded_image_new),
        ):
            gen_motion_gifs.gen_easing_gif({"easings": {}}, custom_ui, Path("unused_e.gif"))
            gen_motion_gifs.gen_duration_gif({"durations": {}}, custom_ui, Path("unused_d.gif"))
            self.assertEqual(saved_gifs, [])

            # Easing GIF exact plot-box geometry across frames 0, 15, 31, and hold frame 41.
            gen_motion_gifs.gen_easing_gif(compact_motion, custom_ui, Path("ease.gif"))
            self.assertEqual(len(saved_gifs), 1)
            ease_rec = saved_gifs[0]
            e_frames: list[Image.Image] = [ease_rec["first"], *ease_rec["kwargs"]["append_images"]]
            self.assertEqual(len(e_frames), 42)
            self.assertEqual(e_frames[0].size, (880, 250))
            self.assertEqual(ease_rec["kwargs"]["duration"], 40)
            self.assertEqual(ease_rec["kwargs"]["loop"], 0)
            self.assertIs(ease_rec["kwargs"]["save_all"], True)
            self.assertIs(ease_rec["kwargs"]["optimize"], True)
            # First plot box starts at left_x = (880 - (4*164 + 3*36)) // 2 = 58.
            self.assertEqual(e_frames[0].getpixel((57, 60)), c_bg)
            self.assertEqual(e_frames[0].getpixel((58, 60)), c_rule)
            self.assertEqual(e_frames[0].getpixel((59, 60)), c_panel)

            plot_box = (0, 48, 880, 214)
            self.assertEqual(_count_rgb(e_frames[0], plot_box, c_bg), 91610)
            self.assertEqual(_count_rgb(e_frames[0], plot_box, c_panel), 50126)
            self.assertEqual(_count_rgb(e_frames[0], plot_box, c_grid), 1906)
            self.assertEqual(_count_rgb(e_frames[0], plot_box, c_rule), 1384)
            self.assertEqual(_count_rgb(e_frames[0], plot_box, c_ink), 1054)

            self.assertEqual(_count_rgb(e_frames[15], plot_box, c_bg), 91689)
            self.assertEqual(_count_rgb(e_frames[15], plot_box, c_ink), 1066)
            self.assertEqual(_count_rgb(e_frames[31], plot_box, c_bg), 91619)
            self.assertEqual(_count_rgb(e_frames[31], plot_box, c_ink), 1044)
            self.assertEqual(e_frames[31].tobytes(), e_frames[41].tobytes())

            # Duration GIF exact bar-interior fill counts across frames 0, 1, 2, and final hold frame 17.
            gen_motion_gifs.gen_duration_gif(compact_motion, custom_ui, Path("dur.gif"))
            self.assertEqual(len(saved_gifs), 2)
            dur_rec = saved_gifs[1]
            d_frames: list[Image.Image] = [dur_rec["first"], *dur_rec["kwargs"]["append_images"]]
            self.assertEqual(len(d_frames), 18)
            self.assertEqual(d_frames[0].size, (880, 250))
            self.assertEqual(dur_rec["kwargs"]["duration"], 40)
            self.assertEqual(dur_rec["kwargs"]["loop"], 0)
            self.assertIs(dur_rec["kwargs"]["save_all"], True)
            self.assertIs(dur_rec["kwargs"]["optimize"], True)

            bar_box = (128, 38, 749, 130)
            self.assertEqual(_count_rgb(d_frames[0], bar_box, c_panel), 33426)
            self.assertEqual(_count_rgb(d_frames[0], bar_box, c_rule), 2592)
            self.assertEqual(_count_rgb(d_frames[0], bar_box, c_ink), 0)

            self.assertEqual(_count_rgb(d_frames[1], bar_box, c_panel), 8343)
            self.assertEqual(_count_rgb(d_frames[1], bar_box, c_ink), 25083)

            self.assertEqual(_count_rgb(d_frames[2], bar_box, c_panel), 0)
            self.assertEqual(_count_rgb(d_frames[2], bar_box, c_ink), 33426)
            self.assertEqual(d_frames[2].tobytes(), d_frames[17].tobytes())

            # Duration row labels use Secondary_Text and ms readouts use Disabled_Text.
            self.assertGreater(_count_near_hue(d_frames[0], (28, 40, 120, 68), c_sub, c_bg, c_dis), 5)
            self.assertGreater(_count_near_hue(d_frames[0], (28, 86, 120, 114), c_sub, c_bg, c_dis), 5)
            self.assertGreater(_count_near_hue(d_frames[0], (760, 40, 860, 68), c_dis, c_bg, c_sub), 5)
            self.assertGreater(_count_near_hue(d_frames[0], (760, 86, 860, 114), c_dis, c_bg, c_sub), 5)

            # main() skips missing/empty Motion and runs both generators on valid Motion.
            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                empty_p = tmp_dir / "empty.json"
                empty_p.write_text(json.dumps({"Motion": {}}), encoding="utf-8")
                self.assertEqual(gen_motion_gifs.main(json_path=empty_p, out_dir=tmp_dir / "o1"), 0)
                self.assertEqual(len(saved_gifs), 2)

                valid_p = tmp_dir / "valid.json"
                valid_p.write_text(
                    json.dumps({"Default_Colors": {"General_UI_Colors": custom_ui}, "Motion": compact_motion}),
                    encoding="utf-8",
                )
                self.assertEqual(gen_motion_gifs.main(json_path=valid_p, out_dir=tmp_dir / "o2"), 0)
                self.assertEqual(len(saved_gifs), 4)
                self.assertEqual(saved_gifs[2]["first"].getpixel((2, 2)), c_bg)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
