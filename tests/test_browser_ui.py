"""Headless Chromium UI, texture pixel, keyboard, a11y, and reduced-motion tests."""

from __future__ import annotations

import functools
import http.server
import io
import os
import threading
import tempfile
import unittest
from pathlib import Path

from PIL import Image


REPO_ROOT = Path(__file__).resolve().parents[1]

try:
    from playwright.sync_api import sync_playwright
    _PLAYWRIGHT_OK = True
except ImportError:
    sync_playwright = None
    _PLAYWRIGHT_OK = False


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


class BrowserUiVerificationTests(unittest.TestCase):
    """Render all Monad HTML pages in Chromium across dark and light themes."""

    @classmethod
    def setUpClass(cls):
        if not _PLAYWRIGHT_OK:
            if os.environ.get("MONAD_REQUIRE_BROWSER") == "1":
                raise RuntimeError("Playwright is required in CI (MONAD_REQUIRE_BROWSER=1)")
            raise unittest.SkipTest("playwright is not installed in this Python environment")

        handler = functools.partial(_QuietHandler, directory=str(REPO_ROOT))
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = cls.httpd.server_address[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        cls.server_thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.server_thread.start()

        cls._pw = sync_playwright().start()
        try:
            cls.browser = cls._pw.chromium.launch(headless=True)
        except Exception as exc:
            cls._pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()
            if os.environ.get("MONAD_REQUIRE_BROWSER") == "1":
                raise
            raise unittest.SkipTest(f"Chromium browser binary unavailable: {exc}")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "browser", None):
            cls.browser.close()
        if getattr(cls, "_pw", None):
            cls._pw.stop()
        if getattr(cls, "httpd", None):
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def test_textures_render_visible_patterns_and_unclipped_children_in_both_themes(self):
        context = self.browser.new_context(viewport={"width": 1280, "height": 900})
        try:
            page = context.new_page()
            page.goto(f"{self.base_url}/samples/components.html#atomos-texture", wait_until="networkidle")

            texture_ids = ("dot", "hatch-v", "hatch-h", "hatch-x", "hatch-fwd", "hatch-bwd")
            for theme in ("dark", "light"):
                page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                page.wait_for_timeout(120)

                for tid in texture_ids:
                    loc = page.locator(f".atomos-texture--{tid}").first
                    loc.scroll_into_view_if_needed()
                    png_bytes = loc.screenshot()
                    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
                    w, h = img.size
                    self.assertGreater(w, 40)
                    self.assertGreater(h, 40)

                    # Crop interior away from 1px matrix borders to measure pure surface + pattern pixels.
                    interior = img.crop((6, 6, w - 6, h - 6))
                    raw = interior.tobytes()
                    lums = [
                        0.2126 * raw[i] + 0.7152 * raw[i + 1] + 0.0722 * raw[i + 2]
                        for i in range(0, len(raw), 3)
                    ]
                    spread = max(lums) - min(lums)
                    self.assertGreater(
                        spread,
                        20.0,
                        f"Texture {tid!r} in {theme} mode rendered flat/invisible (luminance spread {spread:.2f})",
                    )

                # Verify child content inside .atomos-texture sits above ::before unclipped.
                child_check = page.evaluate(
                    """() => {
                        const host = document.querySelector('.atomos-texture--dot');
                        const span = document.createElement('span');
                        span.textContent = 'Series A';
                        span.style.padding = '4px';
                        host.appendChild(span);
                        const childStyle = getComputedStyle(span);
                        const beforeStyle = getComputedStyle(host, '::before');
                        const rect = span.getBoundingClientRect();
                        const res = {
                            childZ: childStyle.zIndex,
                            beforeZ: beforeStyle.zIndex,
                            width: rect.width,
                            height: rect.height,
                        };
                        span.remove();
                        return res;
                    }"""
                )
                self.assertEqual(child_check["childZ"], "1")
                self.assertEqual(child_check["beforeZ"], "0")
                self.assertGreater(child_check["width"], 20)
                self.assertGreater(child_check["height"], 10)
        finally:
            context.close()

    def test_matrix_stat_warning_and_error_bars_render_in_both_themes(self):
        context = self.browser.new_context(viewport={"width": 1280, "height": 900})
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

    def test_keyboard_theme_toggle_mobile_drawers_and_escape_handling(self):
        context = self.browser.new_context(viewport={"width": 760, "height": 900})
        try:
            page = context.new_page()
            page.goto(f"{self.base_url}/samples/dashboard.html", wait_until="networkidle")

            # Keyboard focus and activation of theme toggle button.
            toggle = page.locator("[data-mn-theme-toggle]")
            toggle.focus()
            outline_width = page.evaluate("el => getComputedStyle(el).outlineWidth", toggle.element_handle())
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

    def test_all_pages_pass_a11y_type_checks_and_capture_screenshots_in_both_themes(self):
        pages = [
            ("index", "/index.html", ".cover__meta"),
            ("dashboard", "/samples/dashboard.html", ".titlebar__meta"),
            ("components", "/samples/components.html", ".sheet-head__meta"),
            ("motion", "/samples/motion.html", ".sheet-head__meta"),
        ]
        context = self.browser.new_context(viewport={"width": 1440, "height": 960})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                for slug, url_path, meta_selector in pages:
                    page = context.new_page()
                    console_errors = []
                    failed_responses = []
                    page.on("console", lambda msg, errs=console_errors: errs.append(msg.text) if msg.type == "error" else None)
                    page.on("pageerror", lambda err, errs=console_errors: errs.append(str(err)))
                    page.on("response", lambda resp, bad=failed_responses: bad.append((resp.status, resp.url)) if resp.status >= 400 else None)

                    page.goto(f"{self.base_url}{url_path}", wait_until="networkidle")
                    self.assertEqual(console_errors, [], f"Console errors on {url_path}: {console_errors}")
                    self.assertEqual(failed_responses, [], f"HTTP errors on {url_path}: {failed_responses}")

                    mean_lums = {}
                    for theme in ("dark", "light"):
                        page.evaluate(f"document.documentElement.dataset.strata = '{theme}'")
                        page.wait_for_timeout(120)

                        shot_path = tmp_dir / f"{slug}_{theme}.png"
                        page.screenshot(path=str(shot_path), full_page=True)
                        with Image.open(shot_path) as raw_shot:
                            shot_img = raw_shot.convert("RGB")
                            thumb_bytes = shot_img.resize((64, 64)).tobytes()
                        self.assertGreaterEqual(shot_img.size[0], 1400)
                        self.assertGreaterEqual(shot_img.size[1], 800)
                        px_count = len(thumb_bytes) // 3
                        mean_lums[theme] = sum(
                            0.2126 * thumb_bytes[i] + 0.7152 * thumb_bytes[i + 1] + 0.0722 * thumb_bytes[i + 2]
                            for i in range(0, len(thumb_bytes), 3)
                        ) / px_count

                        audit = page.evaluate(
                            """(metaSel) => {
                                const lang = document.documentElement.getAttribute('lang');
                                const h1Count = document.querySelectorAll('h1').length;
                                const hasMain = !!document.querySelector('main');
                                const unlabeledButtons = Array.from(document.querySelectorAll('button'))
                                    .filter(b => !(b.textContent.trim() || b.getAttribute('aria-label')))
                                    .length;
                                const brokenImages = Array.from(document.querySelectorAll('img'))
                                    .filter(img => !img.getAttribute('alt') || img.naturalWidth === 0)
                                    .length;
                                const unlabeledInputs = Array.from(document.querySelectorAll('input, select, textarea'))
                                    .filter(el => !(el.labels && el.labels.length > 0) && !el.getAttribute('aria-label'))
                                    .length;
                                const bodyBg = getComputedStyle(document.body).backgroundColor;
                                const metaFont = getComputedStyle(document.querySelector(metaSel)).fontFamily;
                                return { lang, h1Count, hasMain, unlabeledButtons, brokenImages, unlabeledInputs, metaFont, bodyBg };
                            }""",
                            meta_selector,
                        )
                        self.assertEqual(audit["lang"], "en")
                        self.assertEqual(audit["h1Count"], 1, f"{url_path} must have one h1")
                        self.assertTrue(audit["hasMain"], f"{url_path} missing <main>")
                        self.assertEqual(audit["unlabeledButtons"], 0, f"{url_path} has unlabeled buttons")
                        self.assertEqual(audit["brokenImages"], 0, f"{url_path} has broken or unlabeled images")
                        self.assertEqual(audit["unlabeledInputs"], 0, f"{url_path} has unlabeled form inputs")
                        self.assertIn("Helvetica", audit["metaFont"])
                        expected_bg = "rgb(13, 13, 12)" if theme == "dark" else "rgb(244, 242, 236)"
                        self.assertEqual(audit["bodyBg"], expected_bg)

                        if slug == "index":
                            redfield_colors = page.evaluate(
                                """() => {
                                    const rf = document.querySelector('.redfield');
                                    const rfBg = getComputedStyle(rf).backgroundColor;
                                    const clashes = [];
                                    rf.querySelectorAll('*').forEach(el => {
                                        const cs = getComputedStyle(el);
                                        if (cs.backgroundColor !== 'rgba(0, 0, 0, 0)' && cs.backgroundColor === cs.color) {
                                            clashes.push(el.tagName + ':' + el.textContent.trim());
                                        }
                                    });
                                    return { rfBg, clashes };
                                }"""
                            )
                            self.assertEqual(redfield_colors["rfBg"], "rgb(228, 0, 43)")
                            self.assertEqual(redfield_colors["clashes"], [])

                    self.assertLess(mean_lums["dark"], 115.0)
                    self.assertGreater(mean_lums["light"], mean_lums["dark"] + 30.0)
                    page.close()
        finally:
            context.close()

    def test_prefers_reduced_motion_collapses_durations_in_both_themes(self):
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


if __name__ == "__main__":
    unittest.main()
