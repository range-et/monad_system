"""Unit, HTTP manifest, and repository alignment tests for Monad System versioning."""

from __future__ import annotations

import contextlib
import http.server
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import compile_color as cc
import version_check as vc


class _ManifestServer:
    """Ephemeral 127.0.0.1 HTTP server for version_check tests."""

    def __init__(
        self,
        *,
        status: int = 200,
        body: bytes = b"{}",
        headers: dict[str, str] | None = None,
        delay: float = 0.0,
        omit_content_length: bool = False,
    ) -> None:
        self.status = status
        self.body = body
        self.headers = headers or {"Content-Type": "application/json"}
        self.delay = delay
        self.omit_content_length = omit_content_length
        self.requests: list[tuple[str, str, str | None]] = []
        self._server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def __enter__(self) -> _ManifestServer:
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0" if parent.omit_content_length else "HTTP/1.1"

            def do_GET(self) -> None:
                parent.requests.append((self.command, self.path, self.headers.get("Accept")))
                if parent.delay > 0:
                    time.sleep(parent.delay)
                self.send_response(parent.status)
                for key, val in parent.headers.items():
                    self.send_header(key, val)
                if not parent.omit_content_length:
                    self.send_header("Content-Length", str(len(parent.body)))
                self.end_headers()
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    self.wfile.write(parent.body)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    @property
    def url(self) -> str:
        assert self._server is not None
        port = self._server.server_address[1]
        return f"http://127.0.0.1:{port}/version.json"

    def __exit__(self, *_exc: object) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)


class VersionCoreAndManifestTests(unittest.TestCase):
    """Test SemVer comparison, status classification, URL/manifest validation, and repo alignment."""

    def test_semver_validation_and_comparison_boundaries(self) -> None:
        for valid in ("1.0.0", "v1.1.0", "0.9.0+build.1", "2.3.4-rc.1", "10.20.30-alpha.1+exp.sha.5114f85"):
            self.assertTrue(vc.is_valid_semver(valid), valid)

        for invalid in ("", "   ", "latest", "1.0", "00.1.0", "1.01.0", "1.0.0-..", "1.0.0+"):
            self.assertFalse(vc.is_valid_semver(invalid), invalid)
            with self.assertRaises(ValueError):
                vc.compare_semver(invalid, "1.0.0")

        self.assertEqual(vc.compare_semver("1.0.0", "1.1.0"), -1)
        self.assertEqual(vc.compare_semver("1.1.0", "1.0.0"), 1)
        self.assertEqual(vc.compare_semver("1.1.0", "1.1.0"), 0)
        self.assertEqual(vc.compare_semver("v1.1.0+build.1", "1.1.0-rc.1"), 0)
        self.assertEqual(vc.compare_semver("1.1.0", "1.1.1"), -1)
        self.assertEqual(vc.compare_semver("2.0.0", "1.9.9"), 1)

    def test_evaluate_version_status_covers_all_states(self) -> None:
        self.assertEqual(vc.evaluate_version_status("1.1.0", "", ""), "offline")
        self.assertEqual(vc.evaluate_version_status("1.1.0", "1.1.0", ""), "offline")
        self.assertEqual(vc.evaluate_version_status("1.1.0", "1.0.0", ""), "project_mismatch")
        self.assertEqual(vc.evaluate_version_status("1.0.0", "1.0.0", "1.1.0"), "update_available")
        self.assertEqual(vc.evaluate_version_status("1.1.0", "1.0.0", "1.1.0"), "project_mismatch")
        self.assertEqual(vc.evaluate_version_status("1.1.0", "1.1.0", "1.1.0"), "up_to_date")
        self.assertEqual(vc.evaluate_version_status("1.1.0", "", "1.1.0"), "up_to_date")
        self.assertEqual(vc.evaluate_version_status("1.2.0", "", "1.1.0"), "up_to_date")

    def test_validate_manifest_url_enforces_https_or_localhost(self) -> None:
        self.assertEqual(vc.validate_manifest_url(vc.MONAD_MASTER_VERSION_URL), vc.MONAD_MASTER_VERSION_URL)
        self.assertEqual(
            vc.validate_manifest_url("http://127.0.0.1:8080/version.json"),
            "http://127.0.0.1:8080/version.json",
        )
        self.assertEqual(
            vc.validate_manifest_url("http://localhost:8080/version.json"),
            "http://localhost:8080/version.json",
        )
        for bad in (
            "http://example.com/version.json",
            "file:///etc/passwd",
            "https://",
            "not-a-url",
            "",
        ):
            with self.assertRaises(ValueError, msg=bad):
                vc.validate_manifest_url(bad)

    def test_parse_manifest_validates_schema_and_release_url(self) -> None:
        ver, schema, rel = vc.parse_manifest(
            json.dumps(
                {
                    "monadVersion": "1.2.0+build.1",
                    "schemaVersion": 2,
                    "releaseUrl": "https://github.com/range-et/monad_system/releases/tag/v1.2.0",
                }
            )
        )
        self.assertEqual(ver, "1.2.0+build.1")
        self.assertEqual(schema, 2)
        self.assertEqual(rel, "https://github.com/range-et/monad_system/releases/tag/v1.2.0")

        # Fractional, zero, boolean, and missing schemaVersion normalize to None.
        # Insecure or malformed releaseUrl falls back to default release URL.
        for bad_schema, bad_rel in (
            (1.5, "http://insecure.example.com/releases"),
            (0, "not-a-url"),
            (True, "https://"),
            ("1", 123),
        ):
            ver2, schema2, rel2 = vc.parse_manifest(
                json.dumps({"monadVersion": "1.1.0", "schemaVersion": bad_schema, "releaseUrl": bad_rel})
            )
            self.assertEqual(ver2, "1.1.0")
            self.assertIsNone(schema2)
            self.assertEqual(rel2, vc.MONAD_DEFAULT_RELEASE_URL)

        for bad_json in (
            "[]",
            json.dumps({"monadVersion": "latest"}),
            json.dumps({"monadVersion": 123}),
            json.dumps({}),
        ):
            with self.assertRaises(ValueError):
                vc.parse_manifest(bad_json)

    def test_load_project_version_round_trips_and_rejects_invalid_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(vc.load_project_version(root), "")

            (root / "monad.json").write_text(json.dumps({"monadVersion": "1.1.0"}), encoding="utf-8")
            self.assertEqual(vc.load_project_version(root), "1.1.0")

            for bad in ("[]", json.dumps({"monadVersion": "   "}), json.dumps({"monadVersion": 1})):
                (root / "monad.json").write_text(bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    vc.load_project_version(root)

    def test_repo_manifests_compiled_packages_and_docs_stay_aligned(self) -> None:
        local_manifest = vc.load_local_manifest()
        local_version = vc.load_local_version()
        self.assertEqual(local_manifest["monadVersion"], local_version)
        self.assertEqual(local_manifest["schemaVersion"], 1)
        self.assertEqual(local_manifest["manifestUrl"], vc.MONAD_MASTER_VERSION_URL)
        self.assertEqual(local_manifest["releaseUrl"], vc.MONAD_DEFAULT_RELEASE_URL)

        with open(REPO_ROOT / "colors.json", encoding="utf-8") as fh:
            outputs = cc.prepare_templates(json.load(fh))

        build_manifest = json.loads(outputs["version_manifest"])
        self.assertEqual(build_manifest, local_manifest)

        vscode_pkg = json.loads(outputs["vscode_pkg"])
        self.assertEqual(vscode_pkg["version"], local_version)
        self.assertIn(f"version={local_version}\n", outputs["cpp_library_properties"])

        committed_build_manifest = json.loads((REPO_ROOT / "build" / "version.json").read_text(encoding="utf-8"))
        self.assertEqual(committed_build_manifest, local_manifest)

        agents_md = (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        readme_md = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("version_check.py", agents_md)
        self.assertIn(vc.MONAD_MASTER_VERSION_URL, agents_md)
        self.assertIn("version_check.py", readme_md)
        self.assertIn(vc.MONAD_MASTER_VERSION_URL, readme_md)


class VersionUpdateHttpAndCliTests(unittest.TestCase):
    """Test remote HTTP manifest fetch, caps, redirects, timeouts, and CLI exit codes."""

    def test_check_updates_reports_up_to_date_update_available_mismatch_and_offline(self) -> None:
        local_ver = vc.load_local_version()
        with tempfile.TemporaryDirectory() as tmp:
            proj_same = Path(tmp) / "same"
            proj_same.mkdir()
            (proj_same / "monad.json").write_text(json.dumps({"monadVersion": local_ver}), encoding="utf-8")

            proj_old = Path(tmp) / "old"
            proj_old.mkdir()
            (proj_old / "monad.json").write_text(json.dumps({"monadVersion": "1.0.0"}), encoding="utf-8")

            same_body = json.dumps({"monadVersion": local_ver, "schemaVersion": 1}).encode("utf-8")
            newer_body = json.dumps({"monadVersion": "2.0.0", "schemaVersion": 2, "padding": "a" * 5000}).encode(
                "utf-8"
            )

            with _ManifestServer(body=same_body) as srv_same, _ManifestServer(body=newer_body) as srv_newer:
                # up_to_date
                res_up = vc.check_updates(project_dir=proj_same, manifest_url=srv_same.url)
                self.assertTrue(res_up["ok"])
                self.assertEqual(res_up["status"], "up_to_date")
                self.assertFalse(res_up["askUserToUpdate"])
                self.assertEqual(res_up["remoteVersion"], local_ver)
                self.assertEqual(res_up["remoteSchemaVersion"], 1)
                self.assertNotIn("fetchError", res_up)
                self.assertEqual(srv_same.requests[0], ("GET", "/version.json", "application/json"))

                # update_available (also exercises multi-chunk >4096-byte body read)
                res_new = vc.check_updates(project_dir=proj_same, manifest_url=srv_newer.url)
                self.assertFalse(res_new["ok"])
                self.assertEqual(res_new["status"], "update_available")
                self.assertTrue(res_new["askUserToUpdate"])
                self.assertEqual(res_new["remoteVersion"], "2.0.0")
                self.assertIn("2.0.0", res_new["message"])

                # project_mismatch
                res_mis = vc.check_updates(project_dir=proj_old, manifest_url=srv_same.url)
                self.assertEqual(res_mis["status"], "project_mismatch")
                self.assertTrue(res_mis["askUserToUpdate"])
                self.assertIn("cmp=1", res_mis["message"])

                # offline (skip_remote) with and without matching project pin
                res_off_pin = vc.check_updates(project_dir=proj_same, manifest_url=srv_same.url, skip_remote=True)
                self.assertEqual(res_off_pin["status"], "offline")
                self.assertFalse(res_off_pin["askUserToUpdate"])
                self.assertIn("skipped", res_off_pin["message"])
                self.assertIn(f"matches project {local_ver}", res_off_pin["message"])

                res_off_nopin = vc.check_updates(local_version="1.1.0", manifest_url=srv_same.url, skip_remote=True)
                self.assertEqual(res_off_nopin["status"], "offline")
                self.assertIsNone(res_off_nopin["projectVersion"])

    def test_http_errors_redirects_byte_caps_and_timeouts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj_old = Path(tmp) / "old"
            proj_old.mkdir()
            (proj_old / "monad.json").write_text(json.dumps({"monadVersion": "1.0.0"}), encoding="utf-8")

            huge_body = json.dumps({"monadVersion": "2.0.0", "pad": "x" * 70_000}).encode("utf-8")

            with (
                _ManifestServer(status=500, body=b"Internal Server Error") as srv_500,
                _ManifestServer(status=302, body=b"", headers={"Location": "https://example.com/"}) as srv_redir,
                _ManifestServer(body=huge_body) as srv_huge_header,
                _ManifestServer(body=huge_body, omit_content_length=True) as srv_huge_stream,
                _ManifestServer(body=json.dumps({"monadVersion": "1.1.0"}).encode("utf-8"), delay=0.35) as srv_slow,
                _ManifestServer(body=json.dumps({"monadVersion": "latest"}).encode("utf-8")) as srv_invalid,
            ):
                # HTTP 500 -> offline
                r500 = vc.check_updates(local_version="1.1.0", manifest_url=srv_500.url)
                self.assertEqual(r500["status"], "offline")
                self.assertEqual(r500["fetchError"], "HTTP 500")

                # HTTP 500 with project mismatch still surfaces project_mismatch + fetchError
                r500_old = vc.check_updates(local_version="1.1.0", project_dir=proj_old, manifest_url=srv_500.url)
                self.assertEqual(r500_old["status"], "project_mismatch")
                self.assertTrue(r500_old["askUserToUpdate"])
                self.assertEqual(r500_old["fetchError"], "HTTP 500")

                # HTTP 302 redirect refused
                r_redir = vc.check_updates(local_version="1.1.0", manifest_url=srv_redir.url)
                self.assertEqual(r_redir["status"], "offline")
                self.assertIn("redirect", r_redir["fetchError"].lower())

                # Oversized Content-Length rejected
                r_huge_hdr = vc.check_updates(local_version="1.1.0", manifest_url=srv_huge_header.url)
                self.assertEqual(r_huge_hdr["status"], "offline")
                self.assertIn("byte cap", r_huge_hdr["fetchError"])

                # Oversized streamed body without Content-Length rejected
                r_huge_str = vc.check_updates(local_version="1.1.0", manifest_url=srv_huge_stream.url)
                self.assertEqual(r_huge_str["status"], "offline")
                self.assertIn("byte cap", r_huge_str["fetchError"])

                # Timeout clamped at lower bound (0.01 -> 0.1s) falls back to offline
                r_slow = vc.check_updates(local_version="1.1.0", manifest_url=srv_slow.url, timeout=0.01)
                self.assertEqual(r_slow["status"], "offline")
                self.assertTrue(r_slow["fetchError"])

                # Invalid SemVer in remote manifest rejected
                r_inv = vc.check_updates(local_version="1.1.0", manifest_url=srv_invalid.url)
                self.assertEqual(r_inv["status"], "offline")
                self.assertIn("SemVer", r_inv["fetchError"])

    def test_timeout_clamps_upper_bound_and_rejects_bad_local_version(self) -> None:
        with self.assertRaises(ValueError):
            vc.check_updates(local_version="not-semver", skip_remote=True)

        seen_timeouts: list[float] = []
        real_build = vc.urllib.request.build_opener

        class _FakeResp:
            headers: dict[str, str] = {}

            def __init__(self) -> None:
                self._chunks = [json.dumps({"monadVersion": "1.1.0"}).encode("utf-8"), b""]

            def read(self, _n: int = -1) -> bytes:
                return self._chunks.pop(0)

            def __enter__(self) -> _FakeResp:
                return self

            def __exit__(self, *_args: object) -> None:
                return

        class _FakeOpener:
            def open(self, _req: Any, timeout: float = 0.0) -> _FakeResp:
                seen_timeouts.append(timeout)
                return _FakeResp()

        with mock.patch.object(vc.urllib.request, "build_opener", return_value=_FakeOpener()):
            vc.fetch_remote_manifest(vc.MONAD_MASTER_VERSION_URL, timeout=999.0)
            vc.fetch_remote_manifest(vc.MONAD_MASTER_VERSION_URL, timeout=0.001)

        self.assertEqual(seen_timeouts, [vc.MAX_TIMEOUT_SECONDS, vc.MIN_TIMEOUT_SECONDS])
        self.assertIsNotNone(real_build)

    def test_cli_main_formats_output_and_exit_codes(self) -> None:
        local_ver = vc.load_local_version()
        same_body = json.dumps({"monadVersion": local_ver, "schemaVersion": 1}).encode("utf-8")
        newer_body = json.dumps({"monadVersion": "9.0.0", "schemaVersion": 1}).encode("utf-8")

        with _ManifestServer(body=same_body) as srv_same, _ManifestServer(body=newer_body) as srv_newer:
            # Up to date -> exit 0, JSON output
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = vc.main(["--manifest-url", srv_same.url, "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["status"], "up_to_date")

            # Update available -> exit 1, human text output
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = vc.main(["--manifest-url", srv_newer.url])
            self.assertEqual(rc, 1)
            self.assertIn("9.0.0", out.getvalue())

            # Offline without --strict -> exit 0; with --strict -> exit 1
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc_soft = vc.main(["--skip-remote"])
            self.assertEqual(rc_soft, 0)

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc_strict = vc.main(["--skip-remote", "--strict"])
            self.assertEqual(rc_strict, 1)

            # Invalid manifest URL -> exit 2 with error on stderr
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc_err = vc.main(["--manifest-url", "http://example.com/version.json"])
            self.assertEqual(rc_err, 2)
            self.assertIn("VERSION CHECK ERROR", err.getvalue())

            # Explicit --local-manifest works for copied-artifact consumers
            with tempfile.TemporaryDirectory() as tmp:
                custom_manifest = Path(tmp) / "version.json"
                custom_manifest.write_text(json.dumps({"monadVersion": local_ver}), encoding="utf-8")
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    rc_local = vc.main(["--local-manifest", str(custom_manifest), "--manifest-url", srv_same.url])
                self.assertEqual(rc_local, 0)


if __name__ == "__main__":
    unittest.main()
