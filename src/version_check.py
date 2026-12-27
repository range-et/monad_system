"""Master version manifest loader and remote update checker for Monad System.

Consuming repositories call this stdlib-only tool to compare their local Monad
version, optional project monad.json pin, and the published GitHub Pages master
manifest at https://range-et.github.io/monad_system/version.json.

Usage:
    python3 src/version_check.py
    python3 src/version_check.py --project-dir /path/to/repo --json
    python3 src/version_check.py --strict
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOCAL_MANIFEST = REPO_ROOT / "version.json"

MONAD_MASTER_VERSION_URL = "https://range-et.github.io/monad_system/version.json"
MONAD_DEFAULT_RELEASE_URL = "https://github.com/range-et/monad_system/releases"

MAX_MANIFEST_BYTES = 65_536
MIN_TIMEOUT_SECONDS = 0.1
MAX_TIMEOUT_SECONDS = 15.0
DEFAULT_TIMEOUT_SECONDS = 4.0

SEMVER_2_RE = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*)?"
    r"(?:\+[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*)?$"
)


def is_valid_semver(value: str) -> bool:
    """Return True when value matches SemVer 2.0.0."""
    return bool(SEMVER_2_RE.match(value.strip()))


def _semver_tuple(version: str) -> tuple[int, int, int]:
    cleaned = version.strip()
    if not is_valid_semver(cleaned):
        raise ValueError(f"Invalid SemVer 2.0.0 version: {version!r}")
    core = cleaned.lstrip("v").split("+", 1)[0].split("-", 1)[0]
    major, minor, patch = core.split(".")
    return (int(major), int(minor), int(patch))


def compare_semver(a: str, b: str) -> int:
    """Compare two SemVer 2.0.0 strings by major, minor, and patch."""
    a_parts = _semver_tuple(a)
    b_parts = _semver_tuple(b)
    if a_parts < b_parts:
        return -1
    if a_parts > b_parts:
        return 1
    return 0


def evaluate_version_status(local_version: str, project_version: str, remote_version: str) -> str:
    """Classify version health across local, project, and remote versions."""
    if not remote_version:
        if project_version and compare_semver(local_version, project_version) != 0:
            return "project_mismatch"
        return "offline"
    if compare_semver(remote_version, local_version) > 0:
        return "update_available"
    if project_version and compare_semver(local_version, project_version) != 0:
        return "project_mismatch"
    return "up_to_date"


def validate_manifest_url(url: str) -> str:
    """Allow only HTTPS manifest URLs or localhost HTTP URLs for tests."""
    cleaned = url.strip()
    parsed = urllib.parse.urlparse(cleaned)
    is_local_http = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")
    if not parsed.netloc or (parsed.scheme != "https" and not is_local_http):
        raise ValueError(f"Refusing invalid or non-HTTPS manifest URL: {cleaned!r}")
    return cleaned


def parse_manifest(raw_text: str) -> tuple[str, int | None, str]:
    """Validate a manifest JSON string and return (version, schema_version, release_url)."""
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise ValueError("Manifest JSON must be an object.")

    raw_ver = data.get("monadVersion")
    if not isinstance(raw_ver, str) or not is_valid_semver(raw_ver):
        raise ValueError("monadVersion must be a valid SemVer 2.0.0 string.")
    version = raw_ver.strip()

    raw_schema = data.get("schemaVersion")
    schema_version: int | None = None
    if isinstance(raw_schema, int) and not isinstance(raw_schema, bool) and raw_schema > 0:
        schema_version = raw_schema

    raw_rel = data.get("releaseUrl")
    release_url = MONAD_DEFAULT_RELEASE_URL
    if isinstance(raw_rel, str):
        candidate = raw_rel.strip()
        rel_parsed = urllib.parse.urlparse(candidate)
        if rel_parsed.scheme == "https" and rel_parsed.netloc:
            release_url = candidate

    return version, schema_version, release_url


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject HTTP redirects when fetching the remote version manifest."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        raise urllib.error.URLError(f"HTTP redirect {code} refused")


def fetch_remote_manifest(
    manifest_url: str,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[str, int | None, str]:
    """Fetch and validate the remote version manifest with a 64 KiB cap."""
    safe_url = validate_manifest_url(manifest_url)
    clamped_timeout = max(MIN_TIMEOUT_SECONDS, min(MAX_TIMEOUT_SECONDS, float(timeout)))
    req = urllib.request.Request(safe_url, headers={"Accept": "application/json"}, method="GET")
    opener = urllib.request.build_opener(_NoRedirectHandler())
    try:
        with opener.open(req, timeout=clamped_timeout) as resp:
            content_length = resp.headers.get("Content-Length")
            if content_length is not None and content_length.isdigit() and int(content_length) > MAX_MANIFEST_BYTES:
                raise ValueError(f"Manifest exceeds {MAX_MANIFEST_BYTES} byte cap.")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(4096)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_MANIFEST_BYTES:
                    raise ValueError(f"Manifest exceeds {MAX_MANIFEST_BYTES} byte cap.")
                chunks.append(chunk)
            raw_text = b"".join(chunks).decode("utf-8")
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise RuntimeError(f"HTTP {code}") from exc
    return parse_manifest(raw_text)


def load_local_manifest(manifest_path: Path | None = None) -> dict[str, Any]:
    """Load and validate the local Monad version.json manifest."""
    path = manifest_path if manifest_path is not None else DEFAULT_LOCAL_MANIFEST
    raw_text = path.read_text(encoding="utf-8")
    parse_manifest(raw_text)
    data: dict[str, Any] = json.loads(raw_text)
    return data


def load_local_version(manifest_path: Path | None = None) -> str:
    """Return the validated monadVersion string from the local version.json."""
    manifest = load_local_manifest(manifest_path)
    return str(manifest["monadVersion"]).strip()


def load_project_version(project_dir: Path) -> str:
    """Read an optional monadVersion pin from <project_dir>/monad.json."""
    pin_path = project_dir / "monad.json"
    if not pin_path.is_file():
        return ""
    data = json.loads(pin_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("monad.json must contain a JSON object.")
    raw_ver = data.get("monadVersion")
    if not isinstance(raw_ver, str) or not is_valid_semver(raw_ver):
        raise ValueError("monad.json monadVersion must be a valid SemVer 2.0.0 string.")
    return raw_ver.strip()


def check_updates(
    *,
    local_version: str | None = None,
    local_manifest: Path | None = None,
    project_dir: Path | None = None,
    manifest_url: str = MONAD_MASTER_VERSION_URL,
    skip_remote: bool = False,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Compare local Monad version, optional project pin, and remote master manifest."""
    safe_url = validate_manifest_url(manifest_url)
    if local_version is not None:
        cleaned_local = local_version.strip()
        if not is_valid_semver(cleaned_local):
            raise ValueError(f"Invalid local version: {local_version!r}")
        resolved_local = cleaned_local
    else:
        resolved_local = load_local_version(local_manifest)

    project_ver = load_project_version(project_dir) if project_dir is not None else ""

    remote_ver = ""
    remote_schema: int | None = None
    release_url = MONAD_DEFAULT_RELEASE_URL
    fetch_error: str | None = None

    if not skip_remote:
        try:
            remote_ver, remote_schema, release_url = fetch_remote_manifest(safe_url, timeout=timeout)
        except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
            fetch_error = str(exc)

    status = evaluate_version_status(resolved_local, project_ver, remote_ver)
    ask_user = status in ("update_available", "project_mismatch")

    if status == "update_available":
        message = (
            f"A newer Monad System version ({remote_ver}) is available on GitHub Pages "
            f"(local: {resolved_local}). Ask the user before updating."
        )
    elif status == "project_mismatch":
        cmp_val = compare_semver(resolved_local, project_ver)
        message = (
            f'Project monad.json pins "{project_ver}", which differs from local Monad '
            f'"{resolved_local}" (cmp={cmp_val}). Ask the user whether to update Monad or monad.json.'
        )
    elif status == "offline":
        reason = fetch_error if fetch_error else "skipped"
        pin_note = f" (matches project {project_ver})" if project_ver else ""
        message = f"Could not fetch remote manifest ({reason}). Local Monad is {resolved_local}{pin_note}."
    else:
        message = f"Monad System is up to date ({resolved_local})."

    result: dict[str, Any] = {
        "ok": status == "up_to_date",
        "status": status,
        "localVersion": resolved_local,
        "projectVersion": project_ver or None,
        "remoteVersion": remote_ver or None,
        "remoteSchemaVersion": remote_schema,
        "manifestUrl": safe_url,
        "releaseUrl": release_url,
        "askUserToUpdate": ask_user,
        "message": message,
    }
    if fetch_error is not None:
        result["fetchError"] = fetch_error
    return result


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for checking Monad System version status."""
    parser = argparse.ArgumentParser(description="Check local Monad System version against the master manifest.")
    parser.add_argument("--project-dir", type=Path, default=None, help="Consuming repository directory with monad.json")
    parser.add_argument("--local-manifest", type=Path, default=None, help="Path to local Monad version.json")
    parser.add_argument("--local-version", type=str, default=None, help="Explicit local Monad SemVer string")
    parser.add_argument("--manifest-url", type=str, default=MONAD_MASTER_VERSION_URL, help="Remote version.json URL")
    parser.add_argument("--skip-remote", action="store_true", help="Skip the remote HTTP check")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS, help="HTTP timeout in seconds")
    parser.add_argument("--json", dest="as_json", action="store_true", help="Print structured JSON output")
    parser.add_argument("--strict", action="store_true", help="Exit nonzero when offline or out of date")
    args = parser.parse_args(argv)

    try:
        result = check_updates(
            local_version=args.local_version,
            local_manifest=args.local_manifest,
            project_dir=args.project_dir,
            manifest_url=args.manifest_url,
            skip_remote=args.skip_remote,
            timeout=args.timeout,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"VERSION CHECK ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        print(result["message"])

    status = result["status"]
    if status == "up_to_date":
        return 0
    if status == "offline" and not args.strict:
        return 0
    return 1


if __name__ == "__main__":  # pragma: no cover — CLI entrypoint tested via main()
    raise SystemExit(main())
