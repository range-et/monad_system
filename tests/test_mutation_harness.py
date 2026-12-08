"""Unit tests for the AST mutation testing engine."""

import ast
import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import compile_color as cc
from tests import mutation_runner as mr


class MutationHarnessUnitTests(unittest.TestCase):
    """Verify AST mutant discovery, compilation, and module state restoration."""

    def test_site_collector_discovers_all_operator_classes_and_skips_docstrings_and_pad(self):
        sample = '''
"""Module docstring should never mutate."""

def demo(a=1 + 2):
    """Function docstring should never mutate."""
    pad = max(1, 20 - len("abc"))
    spacer = " " * pad
    x = min(255, max(0, a + 5))
    ok = (x >= 10) and (not False)
    val = {"k": 1}.get("k", 0)
    return -x if ok else val
'''
        specs = mr.collect_mutants_for_source(sample, "demo_mod", Path("demo.py"))
        kinds = {s.kind for s in specs}
        self.assertEqual(
            kinds,
            {
                "clamp_call",
                "binop",
                "compare",
                "boolop",
                "unary_not",
                "bool_const",
                "dict_get_key",
                "unary_sign",
            },
        )
        # Signature default `a=1 + 2` and `pad = ...` / `" " * pad` must be excluded.
        for s in specs:
            self.assertNotIn(s.lineno, {4, 6, 7})
            code_obj = mr.build_mutated_code(sample, s)
            self.assertIsNotNone(code_obj)

    def test_every_compiler_module_yields_valid_compilable_ast_mutants(self):
        total = 0
        for mod_name, mod_path in mr.COMPILER_MODULES:
            source = mod_path.read_text(encoding="utf-8")
            specs = mr.collect_mutants_for_source(source, mod_name, mod_path)
            total += len(specs)
            for spec in specs:
                compiled = mr.build_mutated_code(source, spec)
                self.assertIsNotNone(compiled)
        self.assertGreater(total, 100)

    def test_mutation_runner_restores_compile_color_state_after_evaluation(self):
        before = cc._darken("#3586E8", 0.85)
        results = mr.run_mutation_suite(module_filter="compile_color", max_per_module=6)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].total, 6)
        self.assertEqual(results[0].killed, 6)
        after = cc._darken("#3586E8", 0.85)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
