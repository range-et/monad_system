"""Unified repository quality checks invoked by `make check` locally and in CI.

Subcommands (matching `make check` gate order):
    python -m tests.repo_checks format
    python -m tests.repo_checks lint
    python -m tests.repo_checks typecheck
    python -m tests.repo_checks coverage
    python -m tests.repo_checks audit-deps
    python -m tests.repo_checks scan-secrets
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
TESTS_DIR = REPO_ROOT / "tests"

TEXT_EXTENSIONS = {
    ".py",
    ".html",
    ".css",
    ".js",
    ".json",
    ".yml",
    ".yaml",
    ".md",
    ".toml",
    ".xml",
    ".drawio",
    ".sty",
    ".tex",
    ".xccolortheme",
    ".sublime-color-scheme",
    ".sublime-theme",
    ".h",
    ".cs",
    ".swift",
}

CONFLICT_MARKER_RE = re.compile(r"^(?:<<<<<<< |>>>>>>> )", flags=re.MULTILINE)

# Reviewed upstream vulnerabilities that have no patched PyPI release yet.
# Remove each entry after a patched release ships and requirements.txt requires it.
IGNORED_UNFIXED_VULNS: dict[str, str] = {
    "CVE-2026-137940": (
        "Pillow 13.0.0 is the latest release on PyPI. "
        "This bug affects PIL.ImageMath on untrusted mode-I TIFF files. "
        "This repository does not import or call PIL.ImageMath."
    ),
}

GITLEAKS_VERSION = "8.24.2"
GITLEAKS_ARCHIVES: dict[tuple[str, str], tuple[str, str]] = {
    ("linux", "x86_64"): (
        f"gitleaks_{GITLEAKS_VERSION}_linux_x64.tar.gz",
        "fa0500f6b7e41d28791ebc680f5dd9899cd42b58629218a5f041efa899151a8e",
    ),
    ("linux", "amd64"): (
        f"gitleaks_{GITLEAKS_VERSION}_linux_x64.tar.gz",
        "fa0500f6b7e41d28791ebc680f5dd9899cd42b58629218a5f041efa899151a8e",
    ),
    ("darwin", "arm64"): (
        f"gitleaks_{GITLEAKS_VERSION}_darwin_arm64.tar.gz",
        "90d13686937ac7429b97a3acbf1e1d0ce90d92ae2d0cf46a690bd8ae5230bea0",
    ),
    ("darwin", "aarch64"): (
        f"gitleaks_{GITLEAKS_VERSION}_darwin_arm64.tar.gz",
        "90d13686937ac7429b97a3acbf1e1d0ce90d92ae2d0cf46a690bd8ae5230bea0",
    ),
    ("darwin", "x86_64"): (
        f"gitleaks_{GITLEAKS_VERSION}_darwin_x64.tar.gz",
        "bc3c46f8039ba716ba8461fa6745c9d1cfb90ca2f5f881d8d0cf66b7ba7b742c",
    ),
    ("windows", "amd64"): (
        f"gitleaks_{GITLEAKS_VERSION}_windows_x64.zip",
        "cc47fdc0364964e2d346fbbcbe4cc87f34d490b2647508fb05930d0ec2fbff07",
    ),
    ("windows", "x86_64"): (
        f"gitleaks_{GITLEAKS_VERSION}_windows_x64.zip",
        "cc47fdc0364964e2d346fbbcbe4cc87f34d490b2647508fb05930d0ec2fbff07",
    ),
}


def _tracked_files() -> list[Path]:
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return [p for p in REPO_ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
    paths: list[Path] = []
    for rel in proc.stdout.splitlines():
        p = REPO_ROOT / rel
        if p.is_file():
            paths.append(p)
    return paths


def check_format() -> int:
    errors: list[str] = []
    for path in _tracked_files():
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        rel = path.relative_to(REPO_ROOT).as_posix()
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"{rel}: invalid UTF-8 ({exc})")
            continue

        if CONFLICT_MARKER_RE.search(content):
            errors.append(f"{rel}: contains unresolved Git merge conflict markers")

    if errors:
        for err in errors:
            print(f"FORMAT ERROR: {err}", file=sys.stderr)
        return 1

    proc = subprocess.run(
        [sys.executable, "-m", "ruff", "format", "--check", "src", "tests"],
        cwd=str(REPO_ROOT),
        check=False,
    )
    if proc.returncode != 0:
        return proc.returncode

    print("Format check passed.")
    return 0


def check_lint() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "src", "tests"],
        cwd=str(REPO_ROOT),
        check=False,
    )
    if proc.returncode != 0:
        return proc.returncode

    print("Lint check passed.")
    return 0


def check_types() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "mypy", "src", "tests"],
        cwd=str(REPO_ROOT),
        check=False,
    )
    if proc.returncode != 0:
        return proc.returncode

    print("Type check passed.")
    return 0


def check_coverage(min_percent: float = 100.0) -> int:
    run_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--source=src",
            "-m",
            "unittest",
            "discover",
            "-s",
            "tests",
            "-p",
            "test_*.py",
        ],
        cwd=str(REPO_ROOT),
        check=False,
    )
    if run_proc.returncode != 0:
        return run_proc.returncode

    rep_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "report",
            f"--fail-under={min_percent}",
            "--show-missing",
        ],
        cwd=str(REPO_ROOT),
        check=False,
    )
    return rep_proc.returncode


def check_audit_deps() -> int:
    req_path = REPO_ROOT / "requirements.txt"
    for idx, raw in enumerate(req_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "http://" in line:
            print(f"DEPENDENCY AUDIT ERROR: insecure http:// URL at requirements.txt:{idx}", file=sys.stderr)
            return 1
        if not any(op in line for op in (">=", "==", "~=", "<=")):
            print(f"DEPENDENCY AUDIT ERROR: unconstrained requirement {line!r} at line {idx}", file=sys.stderr)
            return 1

    cmd = [sys.executable, "-m", "pip_audit", "--skip-editable"]
    for vuln_id in sorted(IGNORED_UNFIXED_VULNS):
        cmd.extend(["--ignore-vuln", vuln_id])
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        check=False,
    )
    return proc.returncode


def _resolve_gitleaks_binary() -> str:
    found = shutil.which("gitleaks")
    if found:
        return found

    exe_name = "gitleaks.exe" if os.name == "nt" else "gitleaks"
    venv_candidate = Path(sys.executable).resolve().parent / exe_name
    if venv_candidate.is_file():
        return str(venv_candidate)

    cache_dir = REPO_ROOT / ".venv" / ".cache" / f"gitleaks-{GITLEAKS_VERSION}"
    cached_bin = cache_dir / exe_name
    if cached_bin.is_file():
        return str(cached_bin)

    sys_key = (platform.system().lower(), platform.machine().lower())
    if sys_key not in GITLEAKS_ARCHIVES:
        raise RuntimeError(f"gitleaks not found on PATH and unsupported platform {sys_key}")

    archive_name, expected_sha256 = GITLEAKS_ARCHIVES[sys_key]
    url = f"https://github.com/gitleaks/gitleaks/releases/download/v{GITLEAKS_VERSION}/{archive_name}"
    with urllib.request.urlopen(url, timeout=30) as resp:
        payload = resp.read()

    actual_sha256 = hashlib.sha256(payload).hexdigest()
    if actual_sha256 != expected_sha256:
        raise RuntimeError(
            f"gitleaks SHA-256 mismatch for {archive_name}: expected {expected_sha256}, got {actual_sha256}"
        )

    cache_dir.mkdir(parents=True, exist_ok=True)
    if archive_name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            cached_bin.write_bytes(zf.read(exe_name))
    else:
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as tf:
            member = tf.extractfile(exe_name)
            if member is None:
                raise RuntimeError(f"{exe_name} missing inside {archive_name}")
            cached_bin.write_bytes(member.read())

    if os.name != "nt":
        cached_bin.chmod(cached_bin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(cached_bin)


def _staged_files() -> list[Path]:
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=d"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [REPO_ROOT / rel for rel in proc.stdout.splitlines() if rel.strip()]


def check_scan_secrets() -> int:
    for path in (*_tracked_files(), *_staged_files()):
        if path.name == ".env":
            rel = path.relative_to(REPO_ROOT).as_posix()
            print(f"SECRET SCAN FAIL: {rel}: .env file must not be tracked or staged", file=sys.stderr)
            return 1

    gitleaks_bin = _resolve_gitleaks_binary()
    for scan_label, cmd in (
        ("staged changes", [gitleaks_bin, "git", "--staged", "--no-banner", "--redact"]),
        ("git history", [gitleaks_bin, "git", "--no-banner", "--redact"]),
    ):
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), check=False)
        if proc.returncode != 0:
            print(f"SECRET SCAN FAIL: gitleaks detected leaks in {scan_label}", file=sys.stderr)
            return proc.returncode

    print("Secret scan passed (gitleaks reported 0 leaks in staged changes and git history).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run repository quality checks")
    parser.add_argument(
        "command",
        choices=("format", "lint", "typecheck", "coverage", "audit-deps", "scan-secrets"),
    )
    parser.add_argument("--min-coverage", type=float, default=100.0)
    args = parser.parse_args(argv)

    if args.command == "format":
        return check_format()
    if args.command == "lint":
        return check_lint()
    if args.command == "typecheck":
        return check_types()
    if args.command == "coverage":
        return check_coverage(min_percent=args.min_coverage)
    if args.command == "audit-deps":
        return check_audit_deps()
    if args.command == "scan-secrets":
        return check_scan_secrets()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
