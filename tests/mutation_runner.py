"""Cross-platform AST mutation testing runner for the Monad Python compiler.

Mutates executable AST nodes in memory across src/compile_color.py and all
src/templates/*_template.py generators without modifying source files on disk.

Usage:
    python -m tests.mutation_runner
    python -m tests.mutation_runner --min-score 85
    python -m tests.mutation_runner --module compile_color
    python -m tests.mutation_runner --summary-file mutation_summary.md
"""

from __future__ import annotations

import argparse
import ast
import io
import subprocess
import sys
import time
import types
import unittest
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
TESTS_DIR = REPO_ROOT / "tests"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


COMPILER_MODULES = [
    ("compile_color", SRC_DIR / "compile_color.py"),
    ("gen_icon", SRC_DIR / "gen_icon.py"),
    ("gen_motion_gifs", SRC_DIR / "gen_motion_gifs.py"),
    ("preview_render", SRC_DIR / "preview_render.py"),
    ("version_check", SRC_DIR / "version_check.py"),
    ("templates.beamer_template", SRC_DIR / "templates" / "beamer_template.py"),
    ("templates.c_sharp_template", SRC_DIR / "templates" / "c_sharp_template.py"),
    ("templates.cpp_template", SRC_DIR / "templates" / "cpp_template.py"),
    ("templates.css_template", SRC_DIR / "templates" / "css_template.py"),
    ("templates.drawio_template", SRC_DIR / "templates" / "drawio_template.py"),
    ("templates.ghostty_template", SRC_DIR / "templates" / "ghostty_template.py"),
    ("templates.js_template", SRC_DIR / "templates" / "js_template.py"),
    ("templates.motion_template", SRC_DIR / "templates" / "motion_template.py"),
    ("templates.python_template", SRC_DIR / "templates" / "python_template.py"),
    ("templates.streamlit_template", SRC_DIR / "templates" / "streamlit_template.py"),
    ("templates.sublime_template", SRC_DIR / "templates" / "sublime_template.py"),
    ("templates.swiftui_template", SRC_DIR / "templates" / "swiftui_template.py"),
    ("templates.texture_template", SRC_DIR / "templates" / "texture_template.py"),
    ("templates.vscode_template", SRC_DIR / "templates" / "vscode_template.py"),
    ("templates.xcode_template", SRC_DIR / "templates" / "xcode_template.py"),
]


BINOP_SWAPS = {
    ast.Add: (ast.Sub, "+ -> -"),
    ast.Sub: (ast.Add, "- -> +"),
    ast.Mult: (ast.Div, "* -> /"),
    ast.Div: (ast.Mult, "/ -> *"),
    ast.FloorDiv: (ast.Mult, "// -> *"),
    ast.Mod: (ast.FloorDiv, "% -> //"),
    ast.LShift: (ast.RShift, "<< -> >>"),
    ast.RShift: (ast.LShift, ">> -> <<"),
    ast.BitOr: (ast.BitAnd, "| -> &"),
    ast.BitAnd: (ast.BitOr, "& -> |"),
}

CMPOP_SWAPS = {
    ast.Eq: (ast.NotEq, "== -> !="),
    ast.NotEq: (ast.Eq, "!= -> =="),
    ast.Lt: (ast.GtE, "< -> >="),
    ast.LtE: (ast.Gt, "<= -> >"),
    ast.Gt: (ast.LtE, "> -> <="),
    ast.GtE: (ast.Lt, ">= -> <"),
    ast.In: (ast.NotIn, "in -> not in"),
    ast.NotIn: (ast.In, "not in -> in"),
    ast.Is: (ast.IsNot, "is -> is not"),
    ast.IsNot: (ast.Is, "is not -> is"),
}

BOOLOP_SWAPS = {
    ast.And: (ast.Or, "and -> or"),
    ast.Or: (ast.And, "or -> and"),
}


@dataclass(frozen=True)
class MutantSpec:
    module_name: str
    file_path: Path
    func_name: str
    lineno: int
    kind: str
    description: str
    site_index: int


@dataclass
class ModuleMutationResult:
    module_name: str
    total: int
    killed: int
    survived: list[MutantSpec]
    elapsed_sec: float

    @property
    def score(self) -> float:
        if self.total == 0:
            return 100.0
        return (self.killed / self.total) * 100.0


def _is_docstring_expr(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)


def _is_cosmetic_pad_subtree(node: ast.AST) -> bool:
    """Skip cosmetic whitespace-alignment padding expressions (e.g. ' ' * pad)."""
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "pad":
                return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        for side in (node.left, node.right):
            if isinstance(side, ast.Constant) and isinstance(side.value, str) and side.value.strip() == "":
                return True
    return False


class _SiteCollector(ast.NodeVisitor):
    """Collect deterministic mutation sites inside executable function bodies."""

    def __init__(self, module_name: str, file_path: Path):
        self.module_name = module_name
        self.file_path = file_path
        self.current_func: str | None = None
        self.in_pad_assign = False
        self.sites: list[MutantSpec] = []

    def _record(self, node: ast.AST, kind: str, description: str) -> None:
        if self.current_func is None or self.in_pad_assign:
            return
        idx = len(self.sites)
        self.sites.append(
            MutantSpec(
                module_name=self.module_name,
                file_path=self.file_path,
                func_name=self.current_func,
                lineno=getattr(node, "lineno", 0),
                kind=kind,
                description=description,
                site_index=idx,
            )
        )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        prev_func = self.current_func
        self.current_func = node.name
        # Only traverse executable statements (skip signature defaults and docstring).
        for idx, stmt in enumerate(node.body):
            if idx == 0 and _is_docstring_expr(stmt):
                continue
            self.visit(stmt)
        self.current_func = prev_func

    def visit_Assign(self, node: ast.Assign) -> None:
        if _is_cosmetic_pad_subtree(node):
            prev = self.in_pad_assign
            self.in_pad_assign = True
            self.generic_visit(node)
            self.in_pad_assign = prev
            return
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if not _is_cosmetic_pad_subtree(node):
            op_type = type(node.op)
            if op_type in BINOP_SWAPS:
                # Skip large multi-line template string concatenations.
                is_big_str = (
                    op_type is ast.Add
                    and isinstance(node.left, ast.Constant)
                    and isinstance(node.left.value, str)
                    and len(node.left.value) > 40
                )
                if not is_big_str:
                    _, desc = BINOP_SWAPS[op_type]
                    self._record(node, "binop", desc)
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        if len(node.ops) == 1 and type(node.ops[0]) in CMPOP_SWAPS:
            _, desc = CMPOP_SWAPS[type(node.ops[0])]
            self._record(node, "compare", desc)
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        op_type = type(node.op)
        if op_type in BOOLOP_SWAPS:
            _, desc = BOOLOP_SWAPS[op_type]
            self._record(node, "boolop", desc)
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.Not):
            self._record(node, "unary_not", "not x -> x")
        elif isinstance(node.op, ast.USub):
            self._record(node, "unary_sign", "-x -> +x")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in ("min", "max"):
            replacement = "max" if node.func.id == "min" else "min"
            self._record(node, "clamp_call", f"{node.func.id}() -> {replacement}()")
        elif (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            key_str = node.args[0].value
            self._record(node, "dict_get_key", f'.get("{key_str}") -> .get("__MUTATED__")')
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        # Boolean constants (note: bool is a subclass of int in Python).
        if isinstance(node.value, bool):
            self._record(node, "bool_const", f"{node.value} -> {not node.value}")


class _SingleSiteMutator(ast.NodeTransformer):
    """Apply exactly one mutation matching target_site_index."""

    def __init__(self, target_site_index: int):
        self.target_site_index = target_site_index
        self.current_func: str | None = None
        self.in_pad_assign = False
        self.counter = 0
        self.applied = False

    def _should_mutate(self) -> bool:
        if self.current_func is None or self.in_pad_assign:
            return False
        hit = self.counter == self.target_site_index
        self.counter += 1
        if hit:
            self.applied = True
        return hit

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        prev_func = self.current_func
        self.current_func = node.name
        new_body = []
        for idx, stmt in enumerate(node.body):
            if idx == 0 and _is_docstring_expr(stmt):
                new_body.append(stmt)
            else:
                new_body.append(self.visit(stmt))
        node.body = new_body
        self.current_func = prev_func
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        if _is_cosmetic_pad_subtree(node):
            prev = self.in_pad_assign
            self.in_pad_assign = True
            self.generic_visit(node)
            self.in_pad_assign = prev
            return node
        return self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        if not _is_cosmetic_pad_subtree(node):
            op_type = type(node.op)
            if op_type in BINOP_SWAPS:
                is_big_str = (
                    op_type is ast.Add
                    and isinstance(node.left, ast.Constant)
                    and isinstance(node.left.value, str)
                    and len(node.left.value) > 40
                )
                if not is_big_str and self._should_mutate():
                    new_op_cls, _ = BINOP_SWAPS[op_type]
                    node.op = new_op_cls()
        return self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        if len(node.ops) == 1 and type(node.ops[0]) in CMPOP_SWAPS and self._should_mutate():
            new_op_cls, _ = CMPOP_SWAPS[type(node.ops[0])]
            node.ops = [new_op_cls()]
        return self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        op_type = type(node.op)
        if op_type in BOOLOP_SWAPS and self._should_mutate():
            new_op_cls, _ = BOOLOP_SWAPS[op_type]
            node.op = new_op_cls()
        return self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        if isinstance(node.op, ast.Not):
            if self._should_mutate():
                operand = self.visit(node.operand)
                return ast.copy_location(operand, node)
        elif isinstance(node.op, ast.USub) and self._should_mutate():
            node.op = ast.UAdd()
        return self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> ast.AST:
        if isinstance(node.func, ast.Name) and node.func.id in ("min", "max"):
            if self._should_mutate():
                node.func.id = "max" if node.func.id == "min" else "min"
        elif (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ) and self._should_mutate():
            node.args[0] = ast.copy_location(ast.Constant(value="__MUTATED__"), node.args[0])
        return self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, bool) and self._should_mutate():
            return ast.copy_location(ast.Constant(value=not node.value), node)
        return node


def collect_mutants_for_source(source: str, module_name: str, file_path: Path) -> list[MutantSpec]:
    tree = ast.parse(source, filename=str(file_path))
    collector = _SiteCollector(module_name=module_name, file_path=file_path)
    collector.visit(tree)
    return collector.sites


def build_mutated_code(source: str, spec: MutantSpec) -> types.CodeType:
    tree = ast.parse(source, filename=str(spec.file_path))
    mutator = _SingleSiteMutator(spec.site_index)
    mutated_tree = mutator.visit(tree)
    if not mutator.applied:
        raise RuntimeError(f"Failed to apply mutant site {spec.site_index} in {spec.module_name}")
    ast.fix_missing_locations(mutated_tree)
    return compile(mutated_tree, filename=str(spec.file_path), mode="exec")


def _load_in_memory_test_classes() -> list[type[unittest.TestCase]]:
    """Load fast in-memory test classes ordered so failfast kills mutants in ms."""
    from tests import test_compile_color_pipeline as t_pipe
    from tests import test_compiler_properties as t_prop
    from tests import test_target_languages as t_lang

    return [
        t_prop.ColorMathPropertyAndBoundaryTests,
        t_prop.IconAndMotionGifGeneratorTests,
        t_prop.CompilerTemplateGeometryAndSemanticsTests,
        t_prop.FallbackResilienceAndCliDeterminismTests,
        t_pipe.CompileColorPipelineTests,
        t_prop.InputMutationTokenSensitivityTests,
        t_lang.PythonGeneratedArtifactsTests,
        t_lang.CssAndSvgGrammarTests,
        t_lang.JsonTomlXmlPlistGhosttyTests,
        t_lang.CppCompilerAndHeaderTests,
        t_lang.SwiftUiSyntaxAndTypecheckTests,
    ]


# Subprocess-based tests read source files from disk or external compilers, so
# skip them in the inner in-memory AST mutant loop for speed and purity.
_SKIP_IN_MUTANT_LOOP = {
    "test_cpp_headers_compile_and_pass_constexpr_static_asserts",
    "test_swift_files_typecheck_and_run_with_swiftc_when_available",
    "test_render_palette_produces_valid_png",
    "test_render_palette_without_textures",
    "test_cli_build_writes_all_files_and_matches_committed_build_directory",
    "test_cli_exits_nonzero_on_invalid_or_missing_json",
    "test_compile_color_main_branches_visualize_no_visualize_and_errors",
    "test_gen_icon_main_and_corrupt_json_branches",
    "test_gen_motion_gifs_branches_missing_motion_and_font_fallbacks",
    "test_preview_render_all_branches_and_canvas_resizing",
    "test_extract_nasa_offline_with_mocked_gemini_client",
}


def _build_fast_suite(test_classes: list[type[unittest.TestCase]]) -> unittest.TestSuite:
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in test_classes:
        for name in loader.getTestCaseNames(cls):
            if name in _SKIP_IN_MUTANT_LOOP:
                continue
            suite.addTest(cls(name))
    return suite


def evaluate_mutant(
    spec: MutantSpec,
    source: str,
    orig_cc_code: types.CodeType,
    test_classes: list[type[unittest.TestCase]],
) -> bool:
    """Return True when the test suite kills the mutant, False if it survives."""
    import compile_color as cc

    target_mod = sys.modules[spec.module_name]
    saved_target_dict = dict(target_mod.__dict__)
    saved_cc_dict = dict(cc.__dict__)

    try:
        mutated_code = build_mutated_code(source, spec)
        fresh_ns = {
            "__name__": spec.module_name,
            "__file__": str(spec.file_path),
            "__package__": target_mod.__package__,
            "__builtins__": __builtins__,
        }
        exec(mutated_code, fresh_ns)
        target_mod.__dict__.clear()
        target_mod.__dict__.update(fresh_ns)

        if spec.module_name == "gen_icon":
            from tests import test_compiler_properties as t_prop

            suite = unittest.TestSuite(
                [t_prop.IconAndMotionGifGeneratorTests("test_gen_icon_hex_parsing_fallbacks_and_rendered_pixels")]
            )
        elif spec.module_name == "gen_motion_gifs":
            from tests import test_branch_and_property_coverage as t_branch

            suite = unittest.TestSuite(
                [
                    t_branch.CompleteBranchAndErrorPathTests("test_gen_motion_gifs_frame_geometry_colors_and_math"),
                ]
            )
        elif spec.module_name == "preview_render":
            from tests import test_branch_and_property_coverage as t_branch

            suite = unittest.TestSuite(
                [
                    t_branch.CompleteBranchAndErrorPathTests("test_preview_render_rgb_extraction_and_fallbacks"),
                    t_branch.CompleteBranchAndErrorPathTests("test_preview_render_texture_tiles_and_board_pixels"),
                ]
            )
        elif spec.module_name == "version_check":
            from tests import test_version_updates as t_ver

            loader = unittest.TestLoader()
            suite = unittest.TestSuite(
                [
                    loader.loadTestsFromTestCase(t_ver.VersionCoreAndManifestTests),
                    loader.loadTestsFromTestCase(t_ver.VersionUpdateHttpAndCliTests),
                ]
            )
        else:
            if spec.module_name != "compile_color":
                cc_ns = {
                    "__name__": "compile_color",
                    "__file__": str(SRC_DIR / "compile_color.py"),
                    "__package__": cc.__package__,
                    "__builtins__": __builtins__,
                }
                exec(orig_cc_code, cc_ns)
                cc.__dict__.clear()
                cc.__dict__.update(cc_ns)

            suite = _build_fast_suite(test_classes)
        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, verbosity=0, failfast=True)
        result = runner.run(suite)
        return not result.wasSuccessful()
    except Exception:
        # Import-time or compile-time exception caused by the mutant counts as killed.
        return True
    finally:
        target_mod.__dict__.clear()
        target_mod.__dict__.update(saved_target_dict)
        cc.__dict__.clear()
        cc.__dict__.update(saved_cc_dict)


def _changed_module_paths() -> set[Path]:
    for diff_target in ("origin/main...HEAD", "HEAD~1...HEAD"):
        proc = subprocess.run(
            ["git", "diff", "--name-only", diff_target],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return {(REPO_ROOT / ln.strip()).resolve() for ln in proc.stdout.splitlines() if ln.strip()}
    return set()


def run_mutation_suite(
    module_filter: str | None = None,
    max_per_module: int | None = None,
    changed_only: bool = False,
) -> list[ModuleMutationResult]:
    import compile_color  # noqa: F401 — ensure all template modules are imported
    import gen_icon  # noqa: F401
    import gen_motion_gifs  # noqa: F401
    import preview_render  # noqa: F401
    import version_check  # noqa: F401

    changed_paths = _changed_module_paths() if changed_only else set()

    cc_source = (SRC_DIR / "compile_color.py").read_text(encoding="utf-8")
    orig_cc_code = compile(
        ast.parse(cc_source, filename=str(SRC_DIR / "compile_color.py")),
        filename=str(SRC_DIR / "compile_color.py"),
        mode="exec",
    )
    test_classes = _load_in_memory_test_classes()

    # Sanity-check unmutated baseline passes 100% before mutating anything.
    baseline_stream = io.StringIO()
    baseline_res = unittest.TextTestRunner(stream=baseline_stream, verbosity=0).run(_build_fast_suite(test_classes))
    if not baseline_res.wasSuccessful():
        raise RuntimeError(f"Unmutated baseline test suite failed:\n{baseline_stream.getvalue()}")

    results: list[ModuleMutationResult] = []
    for mod_name, mod_path in COMPILER_MODULES:
        if module_filter and module_filter not in mod_name:
            continue
        if changed_only and changed_paths and mod_path.resolve() not in changed_paths:
            continue
        source = mod_path.read_text(encoding="utf-8")
        specs = collect_mutants_for_source(source, mod_name, mod_path)
        if max_per_module is not None:
            specs = specs[:max_per_module]

        t0 = time.perf_counter()
        killed = 0
        survived: list[MutantSpec] = []
        for spec in specs:
            if evaluate_mutant(spec, source, orig_cc_code, test_classes):
                killed += 1
            else:
                survived.append(spec)
        dt = time.perf_counter() - t0
        results.append(
            ModuleMutationResult(
                module_name=mod_name,
                total=len(specs),
                killed=killed,
                survived=survived,
                elapsed_sec=dt,
            )
        )
    return results


def format_markdown_report(results: list[ModuleMutationResult]) -> str:
    total_mutants = sum(r.total for r in results)
    total_killed = sum(r.killed for r in results)
    total_survived = total_mutants - total_killed
    overall_score = (total_killed / total_mutants * 100.0) if total_mutants else 100.0
    total_time = sum(r.elapsed_sec for r in results)

    lines = [
        "## Compiler Mutation Testing Report",
        "",
        f"- **Total mutants:** `{total_mutants}`",
        f"- **Killed:** `{total_killed}`",
        f"- **Survived:** `{total_survived}`",
        f"- **Overall mutation score:** `{overall_score:.1f}%`",
        f"- **Elapsed time:** `{total_time:.2f}s`",
        "",
        "| Module | Killed | Total | Score | Time |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(f"| `{r.module_name}` | `{r.killed}` | `{r.total}` | `{r.score:.1f}%` | `{r.elapsed_sec:.2f}s` |")

    survivors = [s for r in results for s in r.survived]
    if survivors:
        lines.append("")
        lines.append("### Surviving mutants")
        lines.append("")
        for s in survivors[:40]:
            rel = s.file_path.relative_to(REPO_ROOT).as_posix()
            lines.append(f"- `{rel}:{s.lineno}` in `{s.func_name}()` — `{s.kind}` (`{s.description}`)")
        if len(survivors) > 40:
            lines.append(f"- ... and `{len(survivors) - 40}` additional survivors")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run AST mutation testing on Monad compiler")
    parser.add_argument("--module", type=str, default=None, help="Filter by module name substring")
    parser.add_argument("--changed-only", action="store_true", help="Mutate only changed compiler modules")
    parser.add_argument("--max-per-module", type=int, default=None, help="Cap mutants per module")
    parser.add_argument("--min-score", type=float, default=85.0, help="Minimum required kill rate (%%)")
    parser.add_argument("--summary-file", type=str, default=None, help="Optional Markdown output file")
    args = parser.parse_args(argv)

    results = run_mutation_suite(
        module_filter=args.module,
        max_per_module=args.max_per_module,
        changed_only=args.changed_only,
    )
    report = format_markdown_report(results)
    print(report)

    if args.summary_file:
        Path(args.summary_file).write_text(report, encoding="utf-8")

    total = sum(r.total for r in results)
    killed = sum(r.killed for r in results)
    score = (killed / total * 100.0) if total else 100.0

    if score < args.min_score:
        print(
            f"FAIL: Mutation score {score:.1f}% is below required threshold {args.min_score:.1f}%",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
