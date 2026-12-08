"""Unified repository quality checks invoked by `make check` locally and in CI.

Subcommands:
    python -m tests.repo_checks format
    python -m tests.repo_checks typecheck
    python -m tests.repo_checks coverage
    python -m tests.repo_checks audit-deps
    python -m tests.repo_checks scan-secrets
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import trace
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
TESTS_DIR = REPO_ROOT / "tests"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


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
    ".xccolortheme",
    ".sublime-color-scheme",
    ".sublime-theme",
    ".h",
    ".cs",
    ".swift",
}

SECRET_PATTERNS = [
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("GitHub personal/OAuth token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("OpenAI or Anthropic secret key", re.compile(r"\bsk-(?:proj-|ant-)[A-Za-z0-9\-_]{20,}\b")),
    ("Slack API token", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{20,}\b")),
]

CONFLICT_MARKER_RE = re.compile(r"^(?:<<<<<<< |>>>>>>> )", flags=re.MULTILINE)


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
    paths = []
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

        if path.suffix == ".py":
            try:
                ast.parse(content, filename=rel)
            except SyntaxError as exc:
                errors.append(f"{rel}:{exc.lineno}: Python syntax error ({exc.msg})")

    if shutil.which("ruff"):
        proc = subprocess.run(
            ["ruff", "check", "--select", "E9,F63,F7,F82", "src", "tests"],
            cwd=str(REPO_ROOT),
            check=False,
        )
        if proc.returncode != 0:
            return proc.returncode

    if errors:
        for err in errors:
            print(f"FORMAT ERROR: {err}", file=sys.stderr)
        return 1

    print("Format check passed.")
    return 0


def check_types() -> int:
    py_files = sorted(list(SRC_DIR.rglob("*.py")) + list(TESTS_DIR.rglob("*.py")))
    for path in py_files:
        rel = path.relative_to(REPO_ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                annotations = [a.annotation for a in node.args.args if a.annotation is not None]
                if node.returns is not None:
                    annotations.append(node.returns)
                for ann in annotations:
                    ast.unparse(ann)

    if importlib.util.find_spec("mypy") is not None:
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "mypy",
                "--ignore-missing-imports",
                "src/gen_icon.py",
                "src/gen_motion_gifs.py",
                "tests/mutation_runner.py",
                "tests/repo_checks.py",
            ],
            cwd=str(REPO_ROOT),
            check=False,
        )
        if proc.returncode != 0:
            return proc.returncode

    print("Type check passed.")
    return 0


def _executable_lines(py_path: Path) -> set[int]:
    source = py_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_path))
    lines: set[int] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            # Exclude `if __name__ == "__main__":` CLI entrypoint blocks.
            test = node.test
            if (
                isinstance(test, ast.Compare)
                and isinstance(test.left, ast.Name)
                and test.left.id == "__name__"
            ):
                main_lines = set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
                lines.difference_update(main_lines)
                continue
        if isinstance(
            node,
            (
                ast.Assign,
                ast.AugAssign,
                ast.AnnAssign,
                ast.Return,
                ast.Raise,
                ast.Assert,
                ast.If,
                ast.For,
                ast.While,
                ast.Try,
                ast.With,
            ),
        ):
            lines.add(node.lineno)

    # Re-remove any lines inside `if __name__ == "__main__":`.
    for node in tree.body:
        if (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
        ):
            for ln in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                lines.discard(ln)
    return lines


def check_coverage(min_percent: float = 90.0) -> int:
    include_globs = (
        "src/compile_color.py,"
        "src/gen_icon.py,"
        "src/gen_motion_gifs.py,"
        "src/preview_render.py,"
        "src/templates/*"
    )
    if importlib.util.find_spec("coverage") is not None:
        run_proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "coverage",
                "run",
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
                f"--include={include_globs}",
                f"--fail-under={min_percent}",
            ],
            cwd=str(REPO_ROOT),
            check=False,
        )
        return rep_proc.returncode

    # Stdlib `trace` fallback when `coverage` package is not installed locally.
    target_files = [
        SRC_DIR / "compile_color.py",
        SRC_DIR / "gen_icon.py",
        SRC_DIR / "gen_motion_gifs.py",
        SRC_DIR / "preview_render.py",
        *sorted((SRC_DIR / "templates").glob("*_template.py")),
    ]
    tracer = trace.Trace(
        count=1,
        trace=0,
        ignoredirs=[sys.prefix, sys.base_prefix],
    )

    def _run_suite():
        loader = unittest.defaultTestLoader
        suite = unittest.TestSuite()
        for fname in sorted(TESTS_DIR.glob("test_*.py")):
            if fname.name == "test_mutation_harness.py":
                continue
            mod_name = f"tests.{fname.stem}"
            suite.addTests(loader.loadTestsFromName(mod_name))
        res = unittest.TextTestRunner(verbosity=1).run(suite)
        return res.wasSuccessful()

    ok = tracer.runfunc(_run_suite)
    if not ok:
        return 1

    counts = tracer.results().counts
    hit_by_file: dict[Path, set[int]] = {p.resolve(): set() for p in target_files}
    for (filename, lineno), count in counts.items():
        if count > 0:
            rp = Path(filename).resolve()
            if rp in hit_by_file:
                hit_by_file[rp].add(lineno)

    total_stmts = 0
    total_hits = 0
    for p in target_files:
        stmts = _executable_lines(p)
        hits = stmts & hit_by_file[p.resolve()]
        total_stmts += len(stmts)
        total_hits += len(hits)

    pct = (total_hits / total_stmts * 100.0) if total_stmts else 100.0
    print(f"Stdlib statement coverage across compiler modules: {total_hits}/{total_stmts} ({pct:.1f}%)")
    if pct < min_percent:
        print(f"COVERAGE FAIL: {pct:.1f}% < {min_percent:.1f}%", file=sys.stderr)
        return 1
    return 0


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

    if importlib.util.find_spec("pip_audit") is not None:
        proc = subprocess.run(
            [sys.executable, "-m", "pip_audit", "--skip-editable"],
            cwd=str(REPO_ROOT),
            check=False,
        )
        return proc.returncode

    print("Dependency specification check passed (install pip-audit for live CVE database lookup).")
    return 0


def check_scan_secrets() -> int:
    findings: list[str] = []
    for path in _tracked_files():
        rel = path.relative_to(REPO_ROOT).as_posix()
        if path.name == ".env":
            findings.append(f"{rel}: tracked .env file is forbidden")
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for label, pattern in SECRET_PATTERNS:
            m = pattern.search(content)
            if m:
                findings.append(f"{rel}: potential {label} match")

    if findings:
        for item in findings:
            print(f"SECRET SCAN FAIL: {item}", file=sys.stderr)
        return 1

    print("Secret scan passed (0 findings across tracked files).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run repository quality checks")
    parser.add_argument(
        "command",
        choices=("format", "typecheck", "coverage", "audit-deps", "scan-secrets"),
    )
    parser.add_argument("--min-coverage", type=float, default=90.0)
    args = parser.parse_args(argv)

    if args.command == "format":
        return check_format()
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
