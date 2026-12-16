"""Behavioral contracts for SWE-bench AST alpha-renaming & oracle verification."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from bencheval.exceptions import BenchEvalError
from bencheval.swebench_variants import (
    SWE_VARIANT_MANIFEST_NAME,
    derive_alpha_symbol_map,
    materialize_swe_alpha_variant,
    rename_python_source_tokens,
    rewrite_unified_diff,
    scrub_problem_statement,
    verify_swe_three_way_oracle_local,
)


def _git_exec(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def test_derive_alpha_symbol_map_determinism_prefixes_and_guards() -> None:
    symbols = ("ASCIIUsernameValidator", "_helper_fn", "__clear", "validate_email")
    m1 = derive_alpha_symbol_map(symbols, instance_id="django__django-11099", seed="s1")
    m2 = derive_alpha_symbol_map(symbols, instance_id="django__django-11099", seed="s1")
    m3 = derive_alpha_symbol_map(symbols, instance_id="django__django-11099", seed="s2")
    assert m1 == m2
    assert m1 != m3
    assert len(set(m1.values())) == len(symbols)
    assert set(m1.values()).isdisjoint(symbols)

    assert m1["ASCIIUsernameValidator"].startswith("Sym_")
    assert m1["_helper_fn"].startswith("_sym_")
    assert m1["__clear"].startswith("__sym_")
    assert m1["validate_email"].startswith("sym_")

    # Collision avoidance against forbidden set
    forced = derive_alpha_symbol_map(
        ["validate_email"],
        instance_id="x",
        seed="s1",
        forbidden=[m1["validate_email"]],
    )
    assert forced["validate_email"] != m1["validate_email"]

    for bad in ([], ["a", "a"], ["__init__"], ["class"], ["1abc"]):
        with pytest.raises(BenchEvalError):
            derive_alpha_symbol_map(bad, instance_id="id", seed="s1")


def test_rename_python_source_tokens_preserves_strings_comments_and_fstrings() -> None:
    src = (
        "# comment mentioning ASCIIValidator and helper_fn\n"
        "class ASCIIValidator:\n"
        "    pattern = 'ASCIIValidator should not change inside string literals'\n"
        "    def __clear(self, x):\n"
        "        return f'result={helper_fn(x)}'\n"
        "def helper_fn(v):\n"
        "    return ASCIIValidator.__name__ + str(v)\n"
    )
    smap = {
        "ASCIIValidator": "Sym_aaaaaa",
        "__clear": "__sym_bbbbbb",
        "helper_fn": "sym_cccccc",
    }
    out, count = rename_python_source_tokens(src, smap)
    assert count == 5
    assert "# comment mentioning ASCIIValidator and helper_fn\n" in out
    assert "'ASCIIValidator should not change inside string literals'" in out
    assert "class Sym_aaaaaa:" in out
    assert "def __sym_bbbbbb(self, x):" in out
    assert "return f'result={sym_cccccc(x)}'" in out
    assert "def sym_cccccc(v):" in out
    assert "return Sym_aaaaaa.__name__ + str(v)" in out

    with pytest.raises(BenchEvalError):
        rename_python_source_tokens("def broken(:\n", smap)


def test_rewrite_unified_diff_and_scrub_problem_statement() -> None:
    diff_text = (
        "diff --git a/pkg/validators.py b/pkg/validators.py\n"
        "index 1111111..2222222 100644\n"
        "--- a/pkg/validators.py\n"
        "+++ b/pkg/validators.py\n"
        "@@ -1,4 +1,4 @@ class ASCIIValidator:\n"
        " class ASCIIValidator:\n"
        "-    regex = r'^[a-z]+$'\n"
        "+    regex = r'^[a-z]+\\Z'\n"
        "     msg = 'bad ASCIIValidator suffix'\n"
    )
    rewritten = rewrite_unified_diff(diff_text, {"ASCIIValidator": "Sym_112233"})
    assert "diff --git a/pkg/validators.py b/pkg/validators.py" in rewritten
    assert "--- a/pkg/validators.py" in rewritten
    assert "+++ b/pkg/validators.py" in rewritten
    assert " class Sym_112233:" in rewritten
    assert "msg = 'bad Sym_112233 suffix'" in rewritten

    issue_text = (
        "ASCIIValidator fails on django__django-11099. "
        "See https://code.djangoproject.com/ticket/30300 and #11099 plus #42."
    )
    scrubbed, count = scrub_problem_statement(
        issue_text,
        {"ASCIIValidator": "Sym_112233"},
        instance_id="django__django-11099",
    )
    assert "Sym_112233" in scrubbed
    assert "ASCIIValidator" not in scrubbed
    assert "django__django-11099" not in scrubbed
    assert "code.djangoproject.com" not in scrubbed
    assert "#11099" not in scrubbed
    assert "#42" in scrubbed  # fewer than 3 digits is preserved
    assert count == 3


def test_materialize_and_verify_swe_three_way_oracle_local(tmp_path: Path) -> None:
    repo = tmp_path / "canon_repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)

    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "val.py").write_text(
        "import re\n"
        "\n"
        "class UsernameValidator:\n"
        "    pattern = re.compile(r'^[a-z]+$')\n"
        "    def is_valid(self, s: str) -> bool:\n"
        "        return bool(self.pattern.match(s))\n",
        encoding="utf-8",
    )
    (repo / "tests" / "test_val.py").write_text(
        "from pkg.val import UsernameValidator\n"
        "\n"
        "def test_valid():\n"
        "    assert UsernameValidator().is_valid('alice') is True\n",
        encoding="utf-8",
    )

    _git_exec(repo, "init")
    _git_exec(repo, "config", "user.name", "Test")
    _git_exec(repo, "config", "user.email", "test@local")
    _git_exec(repo, "add", "-A")
    _git_exec(repo, "commit", "-m", "Commit 1")
    (repo / "NOTES.txt").write_text("secret history leak #99999\n", encoding="utf-8")
    _git_exec(repo, "add", "-A")
    _git_exec(repo, "commit", "-m", "Commit 2 with historical clue")

    gold_patch = (
        "diff --git a/pkg/val.py b/pkg/val.py\n"
        "--- a/pkg/val.py\n"
        "+++ b/pkg/val.py\n"
        "@@ -2,4 +2,4 @@ import re\n"
        " \n"
        " class UsernameValidator:\n"
        "-    pattern = re.compile(r'^[a-z]+$')\n"
        "+    pattern = re.compile(r'^[a-z]+\\Z')\n"
        "     def is_valid(self, s: str) -> bool:\n"
    )
    test_patch = (
        "diff --git a/tests/test_val.py b/tests/test_val.py\n"
        "--- a/tests/test_val.py\n"
        "+++ b/tests/test_val.py\n"
        "@@ -2,3 +2,4 @@ from pkg.val import UsernameValidator\n"
        " \n"
        " def test_valid():\n"
        "     assert UsernameValidator().is_valid('alice') is True\n"
        "+    assert UsernameValidator().is_valid('alice\\n') is False\n"
    )

    mut_dir = tmp_path / "mutated"
    manifest = materialize_swe_alpha_variant(
        repo_dir=repo,
        output_dir=mut_dir,
        instance_id="demo__demo-99999",
        repo_name="demo/demo",
        symbols=["UsernameValidator", "is_valid"],
        gold_patch=gold_patch,
        test_patch=test_patch,
        problem_statement=(
            "Fix UsernameValidator.is_valid trailing newline on demo__demo-99999 (#99999)."
        ),
        seed="unit-oracle-seed",
    )

    assert manifest.git_history_squashed is True
    assert manifest.token_replacements >= 4
    assert set(manifest.renamed_files) == {"pkg/val.py", "tests/test_val.py"}
    assert _git_exec(mut_dir / "repo", "rev-list", "--count", "HEAD").strip() == "1"
    saved = json.loads((mut_dir / SWE_VARIANT_MANIFEST_NAME).read_text(encoding="utf-8"))
    assert saved["interpretation_label"] == "diagnostic"
    assert "#99999" not in (mut_dir / "problem_statement.txt").read_text(encoding="utf-8")

    proof = verify_swe_three_way_oracle_local(
        canonical_repo=repo,
        mutated_dir=mut_dir,
        test_cmd=[sys.executable, "-m", "pytest", "-q", "tests/test_val.py"],
    )
    assert proof.canonical_gold_on_canonical is True
    assert proof.unpatched_on_mutated_failed is True
    assert proof.canonical_gold_on_mutated_failed is True
    assert proof.mutated_gold_on_mutated is True
    assert proof.all_passed is True
