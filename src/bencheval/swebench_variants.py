"""SWE-bench Verified AST alpha-renaming & oracle verification (M-AP1 Tier 2)."""

from __future__ import annotations

import ast
import hashlib
import io
import json
import keyword
import os
import re
import shutil
import subprocess
import tempfile
import tokenize
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from bencheval.exceptions import BenchEvalError
from bencheval.run_isolation import open_owned_dir_fd, write_text_at_exclusive

SWE_VARIANT_MANIFEST_NAME = "swe-variant-manifest.json"
DEFAULT_SWE_MUTATE_SEED = "m-ap1-swe-v1"
_DUNDER_RE = re.compile(r"^__.*__$")
_ISSUE_URL_RE = re.compile(
    r"https?://(?:github\.com|code\.djangoproject\.com)/[^\s)\]>\"']+",
    re.IGNORECASE,
)
_ISSUE_REF_RE = re.compile(r"(?<![A-Za-z0-9_])#\d{3,}\b")
_DIFF_HEADER_PREFIXES = (
    "diff --git ",
    "index ",
    "--- ",
    "+++ ",
    "@@ ",
    "\\ ",
    "new file mode ",
    "deleted file mode ",
    "old mode ",
    "new mode ",
    "similarity index ",
    "rename from ",
    "rename to ",
)


@dataclass(frozen=True, slots=True)
class SweVariantManifest:
    """Content-bound manifest of an AST-alpha-renamed SWE-bench repository variant."""

    instance_id: str
    repo_name: str
    seed: str
    symbol_map: dict[str, str]
    renamed_files: tuple[str, ...]
    token_replacements: int
    git_history_squashed: bool
    scrubbed_issue_refs: int
    source_sha256: str
    mutated_sha256: str
    canonical_gold_sha256: str
    mutated_gold_sha256: str
    canonical_test_sha256: str
    mutated_test_sha256: str
    output_dir: Path

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "swe-variant-manifest-v1",
            "interpretation_label": "diagnostic",
            "instance_id": self.instance_id,
            "repo_name": self.repo_name,
            "seed": self.seed,
            "symbol_map": dict(self.symbol_map),
            "renamed_files": list(self.renamed_files),
            "token_replacements": self.token_replacements,
            "git_history_squashed": self.git_history_squashed,
            "scrubbed_issue_refs": self.scrubbed_issue_refs,
            "source_sha256": self.source_sha256,
            "mutated_sha256": self.mutated_sha256,
            "canonical_gold_sha256": self.canonical_gold_sha256,
            "mutated_gold_sha256": self.mutated_gold_sha256,
            "canonical_test_sha256": self.canonical_test_sha256,
            "mutated_test_sha256": self.mutated_test_sha256,
            "output_dir": str(self.output_dir),
        }


@dataclass(frozen=True, slots=True)
class SweOracleProof:
    """Result of the 4-check mechanical SWE-bench Oracle verification contract."""

    instance_id: str
    canonical_gold_on_canonical: bool
    unpatched_on_mutated_failed: bool
    canonical_gold_on_mutated_failed: bool
    mutated_gold_on_mutated: bool
    all_passed: bool
    details: dict[str, dict[str, object]]

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "swe-oracle-proof-v1",
            "instance_id": self.instance_id,
            "canonical_gold_on_canonical": self.canonical_gold_on_canonical,
            "unpatched_on_mutated_failed": self.unpatched_on_mutated_failed,
            "canonical_gold_on_mutated_failed": self.canonical_gold_on_mutated_failed,
            "mutated_gold_on_mutated": self.mutated_gold_on_mutated,
            "all_passed": self.all_passed,
            "details": dict(self.details),
        }


def _sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    entries: list[Path] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for name in sorted(files):
            entries.append(Path(current) / name)
    for path in entries:
        rel = path.relative_to(root).as_posix()
        digest.update(f"{rel}\n".encode())
        if path.is_symlink():
            digest.update(b"SYMLINK:" + os.readlink(path).encode("utf-8", errors="replace"))
        else:
            digest.update(path.read_bytes())
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def _compile_word_regex(symbols: Sequence[str]) -> re.Pattern[str]:
    ordered = sorted(symbols, key=len, reverse=True)
    alts = "|".join(re.escape(s) for s in ordered)
    return re.compile(rf"\b(?:{alts})\b")


def derive_alpha_symbol_map(
    symbols: Sequence[str],
    *,
    instance_id: str,
    seed: str = DEFAULT_SWE_MUTATE_SEED,
    forbidden: Sequence[str] = (),
) -> dict[str, str]:
    """Derive a collision-free bijective alpha-renaming map for Python symbols."""
    clean = tuple(symbols)
    if not clean:
        raise BenchEvalError("symbols must be non-empty")
    if len(set(clean)) != len(clean):
        raise BenchEvalError(f"duplicate symbols in alpha map: {clean!r}")

    for sym in clean:
        if not sym.isidentifier() or keyword.iskeyword(sym) or _DUNDER_RE.match(sym):
            raise BenchEvalError(
                f"invalid target symbol {sym!r}; expected non-keyword non-dunder Python identifier"
            )

    used: set[str] = set(clean) | set(forbidden)
    mapping: dict[str, str] = {}
    for sym in clean:
        if sym.startswith("__"):
            prefix = "__sym_"
        elif sym.startswith("_"):
            prefix = "_sym_"
        elif sym[0].isupper():
            prefix = "Sym_"
        else:
            prefix = "sym_"

        attempt = 0
        while True:
            payload = json.dumps(
                ["swe-alpha-v1", seed, instance_id, sym, attempt],
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
            candidate = f"{prefix}{hashlib.sha256(payload).hexdigest()[:6]}"
            if (
                candidate not in used
                and candidate.isidentifier()
                and not keyword.iskeyword(candidate)
            ):
                used.add(candidate)
                mapping[sym] = candidate
                break
            attempt += 1

    return mapping


_ALL_STRING_TOKEN_RE = re.compile(r"^([rRuU]*)('''|\"\"\"|'|\")(.*)\2$", re.DOTALL)


def _collect_static_all_strings(node: ast.expr) -> list[ast.Constant] | None:
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        collected: list[ast.Constant] = []
        for elt in node.elts:
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                collected.append(elt)
            else:
                return None
        return collected
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _collect_static_all_strings(node.left)
        right = _collect_static_all_strings(node.right)
        if left is None or right is None:
            return None
        return [*left, *right]
    return None


def _inspect_module_exports(tree: ast.Module) -> tuple[bool, list[ast.Constant]]:
    """Inspect ``__all__`` bindings; return ``(has_dynamic_all, static_string_nodes)``."""
    dynamic = False
    nodes: list[ast.Constant] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
        ) or (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "__all__"
            and node.value is not None
        ):
            static = _collect_static_all_strings(node.value)
            if static is None:
                dynamic = True
            else:
                nodes.extend(static)
        elif (
            isinstance(node, ast.AugAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "__all__"
        ):
            static = _collect_static_all_strings(node.value)
            if isinstance(node.op, ast.Add) and static is not None:
                nodes.extend(static)
            else:
                dynamic = True
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "__all__"
        ):
            dynamic = True
    return dynamic, nodes


def _replace_string_literal_preserving_quotes(raw_token: str, new_value: str) -> str:
    match = _ALL_STRING_TOKEN_RE.match(raw_token)
    if match is None:
        raise BenchEvalError(f"unsupported __all__ string token format: {raw_token!r}")
    prefix, quote, _body = match.groups()
    replaced = f"{prefix}{quote}{new_value}{quote}"
    try:
        if ast.literal_eval(replaced) != new_value:
            raise BenchEvalError(f"rewritten __all__ string did not roundtrip: {replaced!r}")
    except SyntaxError as exc:
        raise BenchEvalError(f"rewritten __all__ string invalid: {replaced!r}") from exc
    return replaced


def rename_python_source_tokens(source: str, symbol_map: Mapping[str, str]) -> tuple[str, int]:
    """Rename target ``NAME`` tokens and static ``__all__`` exports with AST check."""
    if not symbol_map:
        return source, 0
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise BenchEvalError(f"source is not valid Python before alpha-renaming: {exc}") from exc

    edits: list[tuple[int, int, int, str]] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError as exc:
        raise BenchEvalError(f"failed to tokenize Python source: {exc}") from exc

    string_tokens: dict[tuple[int, int], tokenize.TokenInfo] = {}
    for tok in tokens:
        if tok.type == tokenize.NAME and tok.string in symbol_map:
            row, start_col = tok.start
            end_row, end_col = tok.end
            if row != end_row:
                raise BenchEvalError(f"unexpected multi-line NAME token {tok.string!r}")
            edits.append((row - 1, start_col, end_col, symbol_map[tok.string]))
        elif tok.type == tokenize.STRING:
            string_tokens[tok.start] = tok

    dynamic_all, static_all_nodes = _inspect_module_exports(tree)
    if dynamic_all and edits:
        raise BenchEvalError("cannot safely alpha-rename module with dynamic __all__")

    for const in static_all_nodes:
        sym = const.value
        if not isinstance(sym, str) or sym not in symbol_map:
            continue
        tok = string_tokens.get((const.lineno, const.col_offset))
        if tok is None or ast.literal_eval(tok.string) != sym:
            raise BenchEvalError(
                f"cannot rewrite non-simple string literal {sym!r} in static __all__"
            )
        row, start_col = tok.start
        end_row, end_col = tok.end
        if row != end_row:
            raise BenchEvalError(f"unexpected multi-line __all__ string literal {sym!r}")
        edits.append(
            (
                row - 1,
                start_col,
                end_col,
                _replace_string_literal_preserving_quotes(tok.string, symbol_map[sym]),
            )
        )

    if not edits:
        return source, 0

    lines = source.splitlines(keepends=True)
    for line_idx, start_col, end_col, replacement in sorted(
        edits, key=lambda item: (item[0], item[1]), reverse=True
    ):
        line = lines[line_idx]
        lines[line_idx] = f"{line[:start_col]}{replacement}{line[end_col:]}"

    rewritten = "".join(lines)
    try:
        ast.parse(rewritten)
    except SyntaxError as exc:
        raise BenchEvalError(f"rewritten Python failed AST parse verification: {exc}") from exc
    return rewritten, len(edits)


def rewrite_unified_diff(diff_text: str, symbol_map: Mapping[str, str]) -> str:
    """Rewrite whole-word symbols on unified diff body lines, keeping headers intact."""
    if not symbol_map or not diff_text:
        return diff_text
    word_re = _compile_word_regex(tuple(symbol_map))
    out: list[str] = []
    for line in diff_text.splitlines(keepends=True):
        if line.startswith(_DIFF_HEADER_PREFIXES):
            out.append(line)
            continue
        if line and line[0] in (" ", "+", "-"):
            out.append(line[0] + word_re.sub(lambda m: symbol_map[m.group(0)], line[1:]))
            continue
        out.append(line)
    return "".join(out)


def scrub_problem_statement(
    text: str,
    symbol_map: Mapping[str, str],
    *,
    instance_id: str | None = None,
) -> tuple[str, int]:
    """Rename symbols and redact issue URLs, numeric issue refs, and explicit instance IDs."""
    scrub_count = 0
    out = text
    if symbol_map:
        word_re = _compile_word_regex(tuple(symbol_map))
        out = word_re.sub(lambda m: symbol_map[m.group(0)], out)

    def _redact(pattern: re.Pattern[str], value: str) -> str:
        nonlocal scrub_count
        value, n = pattern.subn("[REDACTED_ISSUE]", value)
        scrub_count += n
        return value

    out = _redact(_ISSUE_URL_RE, out)
    if instance_id:
        iid_re = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(instance_id)}(?![A-Za-z0-9_])")
        out = _redact(iid_re, out)
    out = _redact(_ISSUE_REF_RE, out)
    return out, scrub_count


def _git(
    repo: Path, args: Sequence[str], *, check: bool = True
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if check and proc.returncode != 0:
        raise BenchEvalError(
            f"git {' '.join(args)} failed in {repo} (rc={proc.returncode}): {proc.stderr.strip()}"
        )
    return proc


def _read_python_source(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    return raw.decode(encoding), encoding


def _init_temp_git_repo(repo: Path) -> None:
    _git(repo, ["init"])
    _git(repo, ["config", "user.name", "BenchEval"])
    _git(repo, ["config", "user.email", "bencheval@local"])
    _git(repo, ["add", "-A"])
    _git(repo, ["commit", "-m", "Initial repository snapshot"])


def _transform_python_tree(repo_root: Path, symbol_map: Mapping[str, str]) -> tuple[list[str], int]:
    word_re = _compile_word_regex(tuple(symbol_map))
    renamed_files: list[str] = []
    total_replacements = 0
    for current, dirs, files in os.walk(repo_root):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            py_path = Path(current) / name
            if py_path.is_symlink():
                continue
            src_text, encoding = _read_python_source(py_path)
            if not word_re.search(src_text):
                continue
            rewritten, count = rename_python_source_tokens(src_text, symbol_map)
            if count > 0:
                py_path.write_bytes(rewritten.encode(encoding))
                renamed_files.append(py_path.relative_to(repo_root).as_posix())
                total_replacements += count
    return renamed_files, total_replacements


def _sync_tree_contents(src: Path, dst: Path) -> None:
    for item in list(dst.iterdir()):
        if item.name == ".git":
            continue
        if item.is_symlink() or item.is_file():
            item.unlink()
        elif item.is_dir():
            shutil.rmtree(item)
    shutil.copytree(
        src,
        dst,
        symlinks=True,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".git"),
    )


def _derive_mutated_patch(
    *,
    source_root: Path,
    mutated_base_repo: Path,
    original_patch: str,
    symbol_map: Mapping[str, str],
    role: str,
) -> str:
    if not original_patch.strip():
        return original_patch
    with tempfile.TemporaryDirectory(prefix="swe-patch-derive-") as tmp:
        tmp_path = Path(tmp)
        orig_after = tmp_path / "orig_after"
        shutil.copytree(
            source_root,
            orig_after,
            symlinks=True,
            ignore=shutil.ignore_patterns(".git"),
        )
        _init_temp_git_repo(orig_after)
        patch_file = tmp_path / f"{role}.patch"
        patch_file.write_text(original_patch, encoding="utf-8")
        applied = _apply_patch_file(orig_after, patch_file)
        if applied.returncode != 0:
            raise BenchEvalError(
                f"canonical {role} patch failed to apply to source repo: {applied.stderr.strip()}"
            )
        _transform_python_tree(orig_after, symbol_map)

        diff_repo = tmp_path / "diff_repo"
        shutil.copytree(
            mutated_base_repo,
            diff_repo,
            symlinks=True,
            ignore=shutil.ignore_patterns(".git"),
        )
        _init_temp_git_repo(diff_repo)
        _sync_tree_contents(orig_after, diff_repo)
        _git(diff_repo, ["add", "-N", "-A"])
        derived = _git(diff_repo, ["diff", "HEAD", "--binary"]).stdout
        if not derived.strip():
            raise BenchEvalError(f"derived mutated {role} patch is empty")

        check_file = tmp_path / f"{role}.mutated.patch"
        check_file.write_text(derived, encoding="utf-8")
        checked = _git(
            mutated_base_repo,
            ["apply", "--check", "--whitespace=nowarn", str(check_file)],
            check=False,
        )
        if checked.returncode != 0:
            raise BenchEvalError(
                f"derived mutated {role} patch failed git apply --check: {checked.stderr.strip()}"
            )
        return derived


def _verify_combined_mutated_patches(
    *, mutated_base_repo: Path, mutated_test: str, mutated_gold: str
) -> None:
    if not mutated_test.strip() or not mutated_gold.strip():
        return
    with tempfile.TemporaryDirectory(prefix="swe-patch-combine-") as tmp:
        tmp_path = Path(tmp)
        work = tmp_path / "work"
        shutil.copytree(mutated_base_repo, work, symlinks=True)
        test_file = tmp_path / "test.patch"
        gold_file = tmp_path / "gold.patch"
        test_file.write_text(mutated_test, encoding="utf-8")
        gold_file.write_text(mutated_gold, encoding="utf-8")
        t_res = _apply_patch_file(work, test_file)
        if t_res.returncode != 0:
            raise BenchEvalError(f"mutated test patch failed to apply: {t_res.stderr.strip()}")
        g_res = _apply_patch_file(work, gold_file)
        if g_res.returncode != 0:
            raise BenchEvalError(
                f"mutated gold patch failed to apply after test patch: {g_res.stderr.strip()}"
            )


def materialize_swe_alpha_variant(
    *,
    repo_dir: Path,
    output_dir: Path,
    instance_id: str,
    repo_name: str,
    symbols: Sequence[str],
    gold_patch: str,
    test_patch: str,
    problem_statement: str,
    seed: str = DEFAULT_SWE_MUTATE_SEED,
    squash_git_history: bool = True,
) -> SweVariantManifest:
    """Create a diagnostic AST-alpha-renamed SWE-bench task directory and manifest."""
    source_root = Path(repo_dir)
    if not source_root.is_dir():
        raise BenchEvalError(f"source repo_dir does not exist: {source_root}")

    out_dir = Path(output_dir)
    if out_dir.is_symlink() or (out_dir.exists() and any(out_dir.iterdir())):
        raise BenchEvalError(f"output_dir must be empty or nonexistent: {out_dir}")
    out_fd = open_owned_dir_fd(out_dir, role="swe variant output dir")
    os.close(out_fd)

    symbol_map = derive_alpha_symbol_map(symbols, instance_id=instance_id, seed=seed)
    source_sha = _tree_sha256(source_root)

    mutated_repo = out_dir / "repo"
    shutil.copytree(source_root, mutated_repo, symlinks=True)

    renamed_files, total_replacements = _transform_python_tree(mutated_repo, symbol_map)
    if total_replacements == 0:
        raise BenchEvalError(
            f"alpha-renaming matched 0 tokens in {source_root} for symbols {list(symbols)!r}"
        )

    if squash_git_history:
        git_dir = mutated_repo / ".git"
        if git_dir.exists():
            shutil.rmtree(git_dir)
        _init_temp_git_repo(mutated_repo)
        rev_count = _git(mutated_repo, ["rev-list", "--count", "HEAD"]).stdout.strip()
        if rev_count != "1":
            raise BenchEvalError(f"expected squashed repo HEAD count == 1, got {rev_count!r}")

    mutated_gold = _derive_mutated_patch(
        source_root=source_root,
        mutated_base_repo=mutated_repo,
        original_patch=gold_patch,
        symbol_map=symbol_map,
        role="gold",
    )
    mutated_test = _derive_mutated_patch(
        source_root=source_root,
        mutated_base_repo=mutated_repo,
        original_patch=test_patch,
        symbol_map=symbol_map,
        role="test",
    )
    _verify_combined_mutated_patches(
        mutated_base_repo=mutated_repo,
        mutated_test=mutated_test,
        mutated_gold=mutated_gold,
    )
    scrubbed_prompt, scrubbed_count = scrub_problem_statement(
        problem_statement, symbol_map, instance_id=instance_id
    )
    mutated_sha = _tree_sha256(mutated_repo)

    manifest = SweVariantManifest(
        instance_id=instance_id,
        repo_name=repo_name,
        seed=seed,
        symbol_map=symbol_map,
        renamed_files=tuple(renamed_files),
        token_replacements=total_replacements,
        git_history_squashed=squash_git_history,
        scrubbed_issue_refs=scrubbed_count,
        source_sha256=source_sha,
        mutated_sha256=mutated_sha,
        canonical_gold_sha256=_sha256_text(gold_patch),
        mutated_gold_sha256=_sha256_text(mutated_gold),
        canonical_test_sha256=_sha256_text(test_patch),
        mutated_test_sha256=_sha256_text(mutated_test),
        output_dir=out_dir.resolve(),
    )

    dir_fd = open_owned_dir_fd(out_dir, role="swe variant output dir")
    try:
        write_text_at_exclusive(dir_fd, "canonical_gold.patch", gold_patch)
        write_text_at_exclusive(dir_fd, "mutated_gold.patch", mutated_gold)
        write_text_at_exclusive(dir_fd, "canonical_test.patch", test_patch)
        write_text_at_exclusive(dir_fd, "mutated_test.patch", mutated_test)
        write_text_at_exclusive(dir_fd, "problem_statement.txt", scrubbed_prompt)
        write_text_at_exclusive(
            dir_fd,
            SWE_VARIANT_MANIFEST_NAME,
            json.dumps(manifest.to_dict(), indent=2, sort_keys=True) + "\n",
        )
    finally:
        os.close(dir_fd)

    return manifest


def _run_cmd(
    cmd: Sequence[str], *, cwd: Path, timeout_sec: int
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(cmd),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout_sec,
    )


def _apply_patch_file(repo: Path, patch_path: Path) -> subprocess.CompletedProcess[str]:
    return _git(repo, ["apply", "--whitespace=nowarn", str(patch_path.resolve())], check=False)


def verify_swe_three_way_oracle_local(
    *,
    canonical_repo: Path,
    mutated_dir: Path,
    test_cmd: Sequence[str],
    timeout_sec: int = 120,
) -> SweOracleProof:
    """Verify the 4-check SWE-bench Oracle contract on clean temporary repo copies."""
    mut_root = Path(mutated_dir)
    manifest = json.loads((mut_root / SWE_VARIANT_MANIFEST_NAME).read_text(encoding="utf-8"))
    instance_id = str(manifest["instance_id"])

    canon_gold = mut_root / "canonical_gold.patch"
    mut_gold = mut_root / "mutated_gold.patch"
    canon_test = mut_root / "canonical_test.patch"
    mut_test = mut_root / "mutated_test.patch"
    mut_repo_src = mut_root / "repo"

    details: dict[str, dict[str, object]] = {}

    with tempfile.TemporaryDirectory(prefix="swe-oracle-proof-") as tmp:
        tmp_path = Path(tmp)

        # 1. canonical_gold_on_canonical -> must PASS (rc == 0)
        c1 = tmp_path / "c1"
        shutil.copytree(canonical_repo, c1, symlinks=True)
        a_ct = _apply_patch_file(c1, canon_test)
        a_cg = _apply_patch_file(c1, canon_gold)
        r1 = _run_cmd(test_cmd, cwd=c1, timeout_sec=timeout_sec)
        ok_1 = a_ct.returncode == 0 and a_cg.returncode == 0 and r1.returncode == 0
        details["canonical_gold_on_canonical"] = {
            "passed": ok_1,
            "test_apply_rc": a_ct.returncode,
            "gold_apply_rc": a_cg.returncode,
            "test_rc": r1.returncode,
            "tail": (r1.stdout + "\n" + r1.stderr)[-400:],
        }

        # 2. unpatched_on_mutated -> must FAIL (rc != 0)
        m2 = tmp_path / "m2"
        shutil.copytree(mut_repo_src, m2, symlinks=True)
        a_mt2 = _apply_patch_file(m2, mut_test)
        r2 = _run_cmd(test_cmd, cwd=m2, timeout_sec=timeout_sec)
        ok_2 = a_mt2.returncode == 0 and r2.returncode != 0
        details["unpatched_on_mutated_failed"] = {
            "passed": ok_2,
            "test_apply_rc": a_mt2.returncode,
            "test_rc": r2.returncode,
            "tail": (r2.stdout + "\n" + r2.stderr)[-400:],
        }

        # 3. canonical_gold_on_mutated -> must FAIL (apply fails or test fails)
        m3 = tmp_path / "m3"
        shutil.copytree(mut_repo_src, m3, symlinks=True)
        a_mt3 = _apply_patch_file(m3, mut_test)
        a_cg3 = _apply_patch_file(m3, canon_gold)
        r3_rc: int | None = None
        r3_tail = ""
        if a_cg3.returncode == 0:
            r3 = _run_cmd(test_cmd, cwd=m3, timeout_sec=timeout_sec)
            r3_rc = r3.returncode
            r3_tail = (r3.stdout + "\n" + r3.stderr)[-400:]
            ok_3 = a_mt3.returncode == 0 and r3.returncode != 0
        else:
            ok_3 = a_mt3.returncode == 0
        details["canonical_gold_on_mutated_failed"] = {
            "passed": ok_3,
            "test_apply_rc": a_mt3.returncode,
            "gold_apply_rc": a_cg3.returncode,
            "test_rc": r3_rc,
            "apply_err": a_cg3.stderr[-300:],
            "tail": r3_tail,
        }

        # 4. mutated_gold_on_mutated -> must PASS (rc == 0)
        m4 = tmp_path / "m4"
        shutil.copytree(mut_repo_src, m4, symlinks=True)
        a_mt4 = _apply_patch_file(m4, mut_test)
        a_mg4 = _apply_patch_file(m4, mut_gold)
        r4 = _run_cmd(test_cmd, cwd=m4, timeout_sec=timeout_sec)
        ok_4 = a_mt4.returncode == 0 and a_mg4.returncode == 0 and r4.returncode == 0
        details["mutated_gold_on_mutated"] = {
            "passed": ok_4,
            "test_apply_rc": a_mt4.returncode,
            "gold_apply_rc": a_mg4.returncode,
            "test_rc": r4.returncode,
            "tail": (r4.stdout + "\n" + r4.stderr)[-400:],
        }

    all_passed = ok_1 and ok_2 and ok_3 and ok_4
    return SweOracleProof(
        instance_id=instance_id,
        canonical_gold_on_canonical=ok_1,
        unpatched_on_mutated_failed=ok_2,
        canonical_gold_on_mutated_failed=ok_3,
        mutated_gold_on_mutated=ok_4,
        all_passed=all_passed,
        details=details,
    )


__all__ = [
    "DEFAULT_SWE_MUTATE_SEED",
    "SWE_VARIANT_MANIFEST_NAME",
    "SweOracleProof",
    "SweVariantManifest",
    "derive_alpha_symbol_map",
    "materialize_swe_alpha_variant",
    "rename_python_source_tokens",
    "rewrite_unified_diff",
    "scrub_problem_statement",
    "verify_swe_three_way_oracle_local",
]
