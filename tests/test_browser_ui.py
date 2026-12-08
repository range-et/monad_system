"""Headless Chromium UI, texture pixel, axe-core a11y, keyboard, and reduced-motion tests."""

from __future__ import annotations

import functools
import http.server
import io
import tempfile
import threading
import unittest
from pathlib import Path

from axe_playwright_python.sync_playwright import Axe
from PIL import Image
from playwright.sync_api import (
    Browser,
    ConsoleMessage,
    Error,
    Playwright,
    Response,
    ViewportSize,
    sync_playwright,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


class BrowserUiVerificationTests(unittest.TestCase):
    """Render all Monad HTML pages in Chromium across dark and light themes."""

    httpd: http.server.ThreadingHTTPServer
    base_url: str
    server_thread: threading.Thread
    _pw: Playwright
    browser: Browser

    @classmethod
    def setUpClass(cls) -> None:
        handler = functools.partial(_QuietHandler, directory=str(REPO_ROOT))
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = cls.httpd.server_address[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        cls.server_thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.server_thread.start()

        cls._pw = sync_playwright().start()
        cls.browser = cls._pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls) -> None:
        if getattr(cls, "browser", None) is not None:
            cls.browser.close()
        if getattr(cls, "_pw", None) is not None:
            cls._pw.stop()
        if getattr(cls, "httpd", None) is not None:
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def test_textures_render_visible_patterns_and_unmasked_child_pixels_in_both_themes(self) -> None:
        context = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        try:
            page = context.new_page()
            page.goto(f"{self.base_url}/samples/components.html#atomos-texture", wait_until="networkidle")

            texture_ids = ("dot", "hatch-v", "hatch-h", "hatch-x", "hatch-fwd", "hatch-bwd")
            for theme in ("dark", "light"):
                page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                page.wait_for_timeout(40)

                for tid in texture_ids:
                    loc = page.locator(f".atomos-texture--{tid}").first
                    loc.scroll_into_view_if_needed()
                    png_bytes = loc.screenshot()
                    with Image.open(io.BytesIO(png_bytes)) as raw_img:
                        img = raw_img.convert("RGB")
                        w, h = img.size
                        self.assertGreater(w, 40)
                        self.assertGreater(h, 40)

                        # Crop interior away from 1px matrix borders to measure pure surface + pattern pixels.
                        interior = img.crop((6, 6, w - 6, h - 6))
                        raw = interior.tobytes()
                    lums = [0.2126 * raw[i] + 0.7152 * raw[i + 1] + 0.0722 * raw[i + 2] for i in range(0, len(raw), 3)]
                    spread = max(lums) - min(lums)
                    self.assertGreater(
                        spread,
                        20.0,
                        f"Texture {tid!r} in {theme} mode rendered flat/invisible (luminance spread {spread:.2f})",
                    )

                # Verify child content inside .atomos-texture renders solid unmasked pixels above ::before.
                for tid in ("dot", "hatch-x"):
                    page.evaluate(
                        """(texId) => {
                            const host = document.querySelector('.atomos-texture--' + texId);
                            const badge = document.createElement('div');
                            badge.id = 'mn-test-texture-child';
                            badge.style.width = '36px';
                            badge.style.height = '24px';
                            badge.style.background = 'var(--strata-error)';
                            host.appendChild(badge);
                        }""",
                        tid,
                    )
                    try:
                        child_loc = page.locator("#mn-test-texture-child")
                        child_png = child_loc.screenshot()
                        with Image.open(io.BytesIO(child_png)) as c_raw:
                            c_img = c_raw.convert("RGB")
                            cw, ch = c_img.size
                            self.assertGreaterEqual(cw, 30)
                            self.assertGreaterEqual(ch, 20)
                            center_rgb = c_img.getpixel((cw // 2, ch // 2))
                            corner_rgb = c_img.getpixel((4, 4))
                        # If mask-image leaked onto the host instead of ::before, pixels would blend with ground.
                        self.assertEqual(center_rgb, (228, 0, 43))
                        self.assertEqual(corner_rgb, (228, 0, 43))
                    finally:
                        page.evaluate("document.getElementById('mn-test-texture-child')?.remove()")
        finally:
            context.close()

    def test_matrix_stat_warning_and_error_bars_render_in_both_themes(self) -> None:
        context = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        try:
            page = context.new_page()

            page.goto(f"{self.base_url}/samples/dashboard.html", wait_until="networkidle")
            for theme in ("dark", "light"):
                page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                styles = page.evaluate(
                    """() => {
                        const warn = document.querySelector('.monad-matrix > .atomos-stat--warning');
                        const plain = document.querySelector('.monad-matrix > .atomos-stat:not([class*="--"])');
                        const ws = getComputedStyle(warn);
                        const ps = getComputedStyle(plain);
                        return {
                            warnTopWidth: ws.borderTopWidth,
                            warnBottomWidth: ws.borderBottomWidth,
                            warnTopColor: ws.borderTopColor,
                            plainTopWidth: ps.borderTopWidth,
                        };
                    }"""
                )
                self.assertEqual(styles["warnTopWidth"], "2px")
                self.assertEqual(styles["warnBottomWidth"], "0px")
                self.assertEqual(styles["warnTopColor"], "rgb(224, 164, 25)")
                self.assertEqual(styles["plainTopWidth"], "0px")

            page.goto(f"{self.base_url}/samples/components.html#atomos-card", wait_until="networkidle")
            for theme in ("dark", "light"):
                page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                err_styles = page.evaluate(
                    """() => {
                        const err = document.querySelector('.monad-matrix > .atomos-stat--error');
                        const es = getComputedStyle(err);
                        return { topWidth: es.borderTopWidth, topColor: es.borderTopColor };
                    }"""
                )
                self.assertEqual(err_styles["topWidth"], "2px")
                self.assertEqual(err_styles["topColor"], "rgb(228, 0, 43)")
        finally:
            context.close()

    def test_keyboard_only_navigation_theme_toggle_drawers_and_escape(self) -> None:
        context = self.browser.new_context(viewport={"width": 760, "height": 900}, reduced_motion="reduce")
        try:
            page = context.new_page()
            page.goto(f"{self.base_url}/samples/dashboard.html", wait_until="networkidle")

            # Tab from document start reaches interactive header controls with visible focus indicator.
            page.keyboard.press("Tab")
            active_tag = page.evaluate("document.activeElement ? document.activeElement.tagName : ''")
            self.assertIn(active_tag, {"A", "BUTTON", "INPUT"})

            toggle = page.locator("[data-mn-theme-toggle]")
            toggle.focus()
            handle = toggle.element_handle()
            assert handle is not None
            outline_width = page.evaluate("el => getComputedStyle(el).outlineWidth", handle)
            self.assertIn(outline_width, {"2px", "1px"})

            initial_pressed = toggle.get_attribute("aria-pressed")
            page.keyboard.press("Enter")
            self.assertNotEqual(toggle.get_attribute("aria-pressed"), initial_pressed)
            self.assertEqual(
                page.evaluate("document.documentElement.dataset.strata"),
                "light" if initial_pressed == "false" else "dark",
            )
            page.keyboard.press("Space")
            self.assertEqual(toggle.get_attribute("aria-pressed"), initial_pressed)

            # Keyboard activation and Escape close on mobile rail drawer.
            rail_btn = page.locator("[data-mn-rail-toggle]")
            rail_btn.focus()
            self.assertEqual(rail_btn.get_attribute("aria-expanded"), "false")
            page.keyboard.press("Enter")
            self.assertEqual(rail_btn.get_attribute("aria-expanded"), "true")
            self.assertTrue(page.evaluate("document.querySelector('[data-mn-rail]').classList.contains('is-open')"))

            page.keyboard.press("Escape")
            self.assertEqual(rail_btn.get_attribute("aria-expanded"), "false")
            self.assertFalse(page.evaluate("document.querySelector('[data-mn-rail]').classList.contains('is-open')"))

            # Keyboard activation and Escape close on mobile top navigation menu.
            page.goto(f"{self.base_url}/samples/components.html", wait_until="networkidle")
            nav_btn = page.locator("[data-mn-threshold-toggle]")
            nav_btn.focus()
            page.keyboard.press("Enter")
            self.assertEqual(nav_btn.get_attribute("aria-expanded"), "true")
            page.keyboard.press("Escape")
            self.assertEqual(nav_btn.get_attribute("aria-expanded"), "false")
        finally:
            context.close()

    def test_all_pages_pass_axe_accessibility_and_screenshots_in_both_themes(self) -> None:
        pages = [
            ("index", "/index.html", ".cover__meta"),
            ("dashboard", "/samples/dashboard.html", ".titlebar__meta"),
            ("components", "/samples/components.html", ".sheet-head__meta"),
            ("motion", "/samples/motion.html", ".sheet-head__meta"),
        ]
        axe = Axe()

        viewports: list[tuple[str, ViewportSize]] = [
            ("desktop", {"width": 1440, "height": 960}),
            ("mobile", {"width": 760, "height": 900}),
        ]
        for vp_label, viewport in viewports:
            context = self.browser.new_context(viewport=viewport, reduced_motion="reduce")
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_dir = Path(tmp)
                    for slug, url_path, meta_selector in pages:
                        page = context.new_page()
                        console_errors: list[str] = []
                        failed_responses: list[tuple[int, str]] = []

                        def _on_console(msg: ConsoleMessage, errs: list[str] = console_errors) -> None:
                            if msg.type == "error":
                                errs.append(msg.text)

                        def _on_pageerror(err: Error, errs: list[str] = console_errors) -> None:
                            errs.append(str(err))

                        def _on_response(resp: Response, bad: list[tuple[int, str]] = failed_responses) -> None:
                            if resp.status >= 400:
                                bad.append((resp.status, resp.url))

                        page.on("console", _on_console)
                        page.on("pageerror", _on_pageerror)
                        page.on("response", _on_response)

                        page.goto(f"{self.base_url}{url_path}", wait_until="networkidle")
                        self.assertEqual(console_errors, [], f"Console errors on {url_path}: {console_errors}")
                        self.assertEqual(failed_responses, [], f"HTTP errors on {url_path}: {failed_responses}")

                        mean_lums: dict[str, float] = {}
                        for theme in ("dark", "light"):
                            expected_bg = "rgb(13, 13, 12)" if theme == "dark" else "rgb(244, 242, 236)"
                            page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                            page.wait_for_function(
                                "expected => getComputedStyle(document.body).backgroundColor === expected",
                                arg=expected_bg,
                            )

                            # Full axe-core WCAG accessibility scan must report zero violations.
                            axe_results = axe.run(page)
                            violations = axe_results.response.get("violations", [])
                            self.assertEqual(
                                violations,
                                [],
                                f"axe-core violations on {url_path} ({vp_label}, {theme}): "
                                + ", ".join(f"{v['id']} ({len(v['nodes'])} nodes)" for v in violations),
                            )

                            if vp_label == "desktop":
                                shot_path = tmp_dir / f"{slug}_{theme}.png"
                                page.screenshot(path=str(shot_path), full_page=True)
                                with Image.open(shot_path) as raw_shot:
                                    shot_img = raw_shot.convert("RGB")
                                    shot_size = shot_img.size
                                    thumb_bytes = shot_img.resize((64, 64)).tobytes()
                                self.assertGreaterEqual(shot_size[0], 1400)
                                self.assertGreaterEqual(shot_size[1], 800)
                                px_count = len(thumb_bytes) // 3
                                mean_lums[theme] = (
                                    sum(
                                        0.2126 * thumb_bytes[i]
                                        + 0.7152 * thumb_bytes[i + 1]
                                        + 0.0722 * thumb_bytes[i + 2]
                                        for i in range(0, len(thumb_bytes), 3)
                                    )
                                    / px_count
                                )

                                meta_info = page.evaluate(
                                    """(metaSel) => ({
                                        bodyBg: getComputedStyle(document.body).backgroundColor,
                                        metaFont: getComputedStyle(document.querySelector(metaSel)).fontFamily,
                                    })""",
                                    meta_selector,
                                )
                                self.assertIn("Helvetica", meta_info["metaFont"])
                                expected_bg = "rgb(13, 13, 12)" if theme == "dark" else "rgb(244, 242, 236)"
                                self.assertEqual(meta_info["bodyBg"], expected_bg)

                                if slug == "index":
                                    redfield_colors = page.evaluate(
                                        """() => {
                                            const rf = document.querySelector('.redfield');
                                            const rfBg = getComputedStyle(rf).backgroundColor;
                                            const clashes = [];
                                            rf.querySelectorAll('*').forEach(el => {
                                                const cs = getComputedStyle(el);
                                                if (
                                                    cs.backgroundColor !== 'rgba(0, 0, 0, 0)'
                                                    && cs.backgroundColor === cs.color
                                                ) {
                                                    clashes.push(el.tagName + ':' + el.textContent.trim());
                                                }
                                            });
                                            return { rfBg, clashes };
                                        }"""
                                    )
                                    self.assertEqual(redfield_colors["rfBg"], "rgb(228, 0, 43)")
                                    self.assertEqual(redfield_colors["clashes"], [])

                        if vp_label == "desktop":
                            self.assertLess(mean_lums["dark"], 115.0)
                            self.assertGreater(mean_lums["light"], mean_lums["dark"] + 30.0)
                        page.close()
            finally:
                context.close()

    def test_prefers_reduced_motion_collapses_durations_in_both_themes(self) -> None:
        context = self.browser.new_context(
            viewport={"width": 1280, "height": 800},
            reduced_motion="reduce",
        )
        try:
            page = context.new_page()
            page.goto(f"{self.base_url}/samples/motion.html", wait_until="networkidle")
            for theme in ("dark", "light"):
                page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                durations = page.evaluate(
                    """() => {
                        const cs = getComputedStyle(document.documentElement);
                        return [
                            cs.getPropertyValue('--threshold-duration-fast').trim(),
                            cs.getPropertyValue('--threshold-duration-base').trim(),
                            cs.getPropertyValue('--threshold-duration-slow').trim(),
                            cs.getPropertyValue('--threshold-duration-slower').trim(),
                        ];
                    }"""
                )
                self.assertEqual(durations, ["0.01ms", "0.01ms", "0.01ms", "0.01ms"])
        finally:
            context.close()


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
