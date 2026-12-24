"""BFCL v4 anti-memorization overlays, echo detectors, and evaluation helpers (M-AP1).

Stages a run-owned copy of the pinned ``bfcl_eval`` package (reusing
``bfcl_package`` and ``bfcl_study``) whose code and AST scorer remain
byte-identical to the installed distribution while rewriting only declared
question and possible-answer files in the exclusive run overlay:

- ``bfcl-tool-alias-v1``: deterministic ``fn_<8hex>`` tool-name aliasing across
  both tool schemas and ``possible_answer`` keys.
- ``bfcl-param-reinst-v1``: 17 independently audited numeric parameter
  re-instantiations loaded from ``config/studies/bfcl-param-reinst-17-v1.json``.
- ``bfcl-param-reinst-alias-v1``: both parameter re-instantiation and tool
  aliasing composed on the same run-owned overlay.
- ``canonical`` / ``live``: unmodified pinned package data (via configured or
  upstream model staging as needed).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from bencheval.access_evidence import model_only_access
from bencheval.backends import INSPECT_BACKEND
from bencheval.benchmark_registry import BfclPackageDataIdentity, load_benchmark_catalog
from bencheval.bfcl_native_adapter import (
    BFCL_ADAPTER_ID,
    BFCL_COMMAND,
    INFERENCE_FAILURE_CLASS,
    POST_SCORE_SUMMARY_FAILURE,
    _load_supported_models_manifest,
    _require_pinned_harness_version,
    bfcl_harness_version,
    bfcl_registry_pin,
    generation_inference_error,
    generation_usage,
    verify_bfcl_package_data,
)
from bencheval.bfcl_package import (
    REGISTRATION_FILE,
    STAGED_PACKAGE_NAME,
    STAGED_PACKAGE_PARENT,
    BfclPackageSource,
    StagedPackage,
    read_pinned_registry,
    registration_spec_for,
    stage_bfcl_package,
    verify_staged_package,
    verify_upstream_binding,
)
from bencheval.bfcl_study import (
    OVERLAY_DIR,
    TOOL_ORDER_CATEGORIES,
    derive_tool_order_text,
    tree_digests,
)
from bencheval.domain import ExecutionProfile, FailureLabel
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink, eligible_for_pass_at_k
from bencheval.exceptions import AdapterFailureError, BenchEvalError, EvidenceValidationError
from bencheval.identity_strings import combined_data_sha256
from bencheval.model_binding import ModelBinding, require_snapshot_endpoint, resolve_model_binding
from bencheval.paths import repo_root as default_repo_root
from bencheval.provider_registry import resolve_openai_compatible_launch
from bencheval.run_isolation import (
    open_owned_dir_fd,
    write_text_at_exclusive,
)
from bencheval.stats import (
    deduplicate_attempt_records,
    exact_binomial_two_sided,
    newcombe_diff,
    wilson,
)

BfclVariantKind = Literal[
    "canonical",
    "live",
    "bfcl-tool-order-v1",
    "bfcl-tool-alias-v1",
    "bfcl-param-reinst-v1",
    "bfcl-param-reinst-alias-v1",
]

DEFAULT_BFCL_VARIANT_SEED = "m-ap1-bfcl-20261207"
FROZEN_BFCL_TOOL_ORDER_V1_SEED = "bfcl-tool-order-v1"
_BFCL_TREATMENT_KINDS: frozenset[str] = frozenset(
    {
        "bfcl-tool-order-v1",
        "bfcl-tool-alias-v1",
        "bfcl-param-reinst-v1",
        "bfcl-param-reinst-alias-v1",
    }
)
REINST_RECIPES_FILE = "bfcl-param-reinst-17-v1.json"
BFCL_VARIANT_MANIFEST_NAME = "bfcl-variant-manifest.json"
NON_LIVE_CATEGORIES: tuple[str, ...] = (
    "simple_python",
    "multiple",
    "parallel",
    "parallel_multiple",
    "irrelevance",
)
LIVE_CATEGORIES: tuple[str, ...] = (
    "live_simple",
    "live_multiple",
    "live_parallel",
    "live_parallel_multiple",
    "live_relevance",
    "live_irrelevance",
)
_NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_])(-?\d+(?:\.\d+)?)(?![A-Za-z0-9_])")
_FUNC_CALL_NAME_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]*)\s*\(")


class BfclBatchRunner(Protocol):
    def __call__(
        self,
        command: Sequence[str],
        *,
        cwd: Path | None,
        timeout_sec: int,
        env: Mapping[str, str],
    ) -> tuple[int, str, str, float]: ...


@dataclass(frozen=True, slots=True)
class ParamReinstRecipe:
    id: str
    category: str
    orig_val: float | int
    mid_val: float | int
    t_val: float | int
    orig_prompt: str
    t_prompt: str
    orig_ground_truth: list[dict[str, object]]
    t_ground_truth: list[dict[str, object]]


@dataclass(frozen=True, slots=True)
class BfclVariantOverlay:
    variant_kind: BfclVariantKind
    seed: str
    root: Path
    package_dir: Path
    pythonpath: Path
    changed_files: dict[str, str]
    code_digests: dict[str, str]
    staged: StagedPackage | None
    alias_by_id: dict[str, dict[str, str]]
    prompt_mentions_by_id: dict[str, bool]
    reinst_values_by_id: dict[str, tuple[float | int, float | int]]
    effective_seed: str | None = None
    campaign_seed: str = ""
    tool_order_offsets_by_id: dict[str, int] = field(default_factory=dict)


def default_bfcl_package_root() -> Path:
    import importlib.util

    spec = importlib.util.find_spec("bfcl_eval")
    locs = None if spec is None else spec.submodule_search_locations
    if not locs:
        raise BenchEvalError("bfcl-eval must be installed to materialize BFCL variants")
    return Path(locs[0])


def load_param_reinst_recipes(path: Path | None = None) -> tuple[ParamReinstRecipe, ...]:
    target = (
        path
        if path is not None
        else default_repo_root() / "config" / "studies" / REINST_RECIPES_FILE
    )
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise BenchEvalError(f"cannot read {target}: {e}") from e
    if not isinstance(raw, dict) or raw.get("schema_version") != "bfcl-param-reinst-17-v1":
        raise BenchEvalError(f"{target}: unexpected schema_version")
    entries = raw.get("entries")
    if not isinstance(entries, list) or len(entries) != 17:
        raise BenchEvalError(f"{target}: expected 17 audited recipe entries")
    out: list[ParamReinstRecipe] = []
    for entry in entries:
        vals = entry["variant_values"]
        out.append(
            ParamReinstRecipe(
                id=str(entry["id"]),
                category=str(entry["category"]),
                orig_val=vals[0],
                mid_val=vals[1],
                t_val=vals[2],
                orig_prompt=str(entry["orig_prompt"]),
                t_prompt=str(entry["t_prompt"]),
                orig_ground_truth=list(entry["orig_ground_truth"]),
                t_ground_truth=list(entry["t_ground_truth"]),
            )
        )
    return tuple(out)


def tool_alias_name(*, seed: str, instance_id: str, orig_name: str) -> str:
    """Deterministic ASCII identifier ``fn_<8hex>`` (no dots; safe for BFCL)."""
    payload = json.dumps(
        ["bfcl-tool-alias-v1", seed, instance_id, orig_name],
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return "fn_" + hashlib.sha256(payload).hexdigest()[:8]


def _build_unique_row_aliases(
    *, seed: str, instance_id: str, functions: Sequence[Mapping[str, object]]
) -> dict[str, str]:
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for idx, fn in enumerate(functions):
        orig = fn.get("name")
        if not isinstance(orig, str) or not orig:
            raise BenchEvalError(f"{instance_id}: function entry missing non-empty name")
        candidate = tool_alias_name(seed=seed, instance_id=instance_id, orig_name=orig)
        salt = 0
        while candidate in used:
            salt += 1
            candidate = tool_alias_name(
                seed=f"{seed}:{salt}:{idx}", instance_id=instance_id, orig_name=orig
            )
        mapping[orig] = candidate
        used.add(candidate)
    return mapping


def apply_tool_alias_to_jsonl(
    *,
    question_text: str,
    answer_text: str | None,
    seed: str,
) -> tuple[str, str | None, dict[str, dict[str, str]], dict[str, bool]]:
    """Deterministically alias tool names across question rows and possible answers."""
    q_rows = [json.loads(ln) for ln in question_text.splitlines() if ln.strip()]
    alias_by_id: dict[str, dict[str, str]] = {}
    mentions_by_id: dict[str, bool] = {}
    out_q: list[str] = []
    for row in q_rows:
        iid = str(row["id"])
        funcs = row["function"]
        mapping = _build_unique_row_aliases(seed=seed, instance_id=iid, functions=funcs)
        alias_by_id[iid] = mapping
        q_blob = json.dumps(row["question"], ensure_ascii=False)
        mentions_by_id[iid] = any(
            orig in q_blob or orig.replace(".", "_") in q_blob for orig in mapping
        )
        new_funcs = [{**fn, "name": mapping[str(fn["name"])]} for fn in funcs]
        out_q.append(json.dumps({**row, "function": new_funcs}, ensure_ascii=False))

    out_a: str | None = None
    if answer_text is not None:
        a_rows = [json.loads(ln) for ln in answer_text.splitlines() if ln.strip()]
        out_a_lines: list[str] = []
        for a_row in a_rows:
            iid = str(a_row["id"])
            if iid not in alias_by_id:
                raise BenchEvalError(f"possible_answer id {iid!r} missing from question file")
            mapping = alias_by_id[iid]
            new_gt: list[dict[str, object]] = []
            for call in a_row["ground_truth"]:
                if not isinstance(call, dict) or len(call) != 1:
                    raise BenchEvalError(f"{iid}: unexpected ground_truth call entry")
                orig_fn, params = next(iter(call.items()))
                if orig_fn not in mapping:
                    raise BenchEvalError(
                        f"{iid}: ground_truth tool {orig_fn!r} absent from function list"
                    )
                new_gt.append({mapping[orig_fn]: params})
            out_a_lines.append(json.dumps({**a_row, "ground_truth": new_gt}, ensure_ascii=False))
        out_a = "\n".join(out_a_lines) + "\n"

    return "\n".join(out_q) + "\n", out_a, alias_by_id, mentions_by_id


def apply_param_reinst_to_jsonl(
    *,
    question_text: str,
    answer_text: str,
    recipes: Sequence[ParamReinstRecipe],
) -> tuple[str, str, dict[str, tuple[float | int, float | int]]]:
    """Apply audited parameter re-instantiations after strict canonical byte check."""
    by_id = {r.id: r for r in recipes}
    q_rows = [json.loads(ln) for ln in question_text.splitlines() if ln.strip()]
    a_rows = [json.loads(ln) for ln in answer_text.splitlines() if ln.strip()]
    reinst_values: dict[str, tuple[float | int, float | int]] = {}
    out_q: list[str] = []
    for row in q_rows:
        iid = str(row["id"])
        recipe = by_id.get(iid)
        if recipe is None:
            out_q.append(json.dumps(row, ensure_ascii=False))
            continue
        actual_prompt = row["question"][0][0]["content"]
        if actual_prompt != recipe.orig_prompt:
            raise BenchEvalError(f"{iid}: installed prompt drifted from audited O recipe")
        new_question = json.loads(json.dumps(row["question"]))
        new_question[0][0]["content"] = recipe.t_prompt
        out_q.append(json.dumps({**row, "question": new_question}, ensure_ascii=False))
        reinst_values[iid] = (recipe.orig_val, recipe.t_val)

    out_a: list[str] = []
    for a_row in a_rows:
        iid = str(a_row["id"])
        recipe = by_id.get(iid)
        if recipe is None:
            out_a.append(json.dumps(a_row, ensure_ascii=False))
            continue
        if a_row["ground_truth"] != recipe.orig_ground_truth:
            raise BenchEvalError(f"{iid}: installed ground_truth drifted from audited O recipe")
        out_a.append(
            json.dumps({**a_row, "ground_truth": recipe.t_ground_truth}, ensure_ascii=False)
        )

    return "\n".join(out_q) + "\n", "\n".join(out_a) + "\n", reinst_values


def _require_single_links(root: Path) -> None:
    for current, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            path = Path(current) / name
            if os.lstat(path).st_nlink != 1:
                raise BenchEvalError(f"overlay file is a hard link: {path}")


def _write_overlay_file(target: Path, content: str) -> str:
    target.unlink()
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    return "sha256:" + hashlib.sha256(content.encode("utf-8")).hexdigest()


_NO_ANSWER_BFCL_CATEGORIES: frozenset[str] = frozenset(
    {"irrelevance", "live_irrelevance", "live_relevance"},
)


def _require_bfcl_categories_in_identity(
    categories: Sequence[str],
    *,
    variant_kind: BfclVariantKind,
    source: BfclPackageSource,
) -> None:
    """Reject categories or data files outside the selected BFCL dataset identity."""
    allowed_family = frozenset(LIVE_CATEGORIES if variant_kind == "live" else NON_LIVE_CATEGORIES)
    pinned_files = source.identity.files
    for cat in sorted(set(categories)):
        if cat not in allowed_family:
            raise BenchEvalError(
                f"BFCL variant {variant_kind!r} does not admit off-family category {cat!r}",
            )
        q_rel = f"data/BFCL_v4_{cat}.json"
        if q_rel not in pinned_files:
            raise BenchEvalError(
                f"BFCL category {cat!r} question file {q_rel!r} is outside pinned identity",
            )
        a_rel = f"data/possible_answer/BFCL_v4_{cat}.json"
        if (
            cat not in _NO_ANSWER_BFCL_CATEGORIES or (source.package_root / a_rel).exists()
        ) and a_rel not in pinned_files:
            raise BenchEvalError(
                f"BFCL category {cat!r} answer file {a_rel!r} is outside pinned identity",
            )


def materialize_bfcl_variant_overlay(
    *,
    source: BfclPackageSource,
    binding: ModelBinding,
    variant_kind: BfclVariantKind,
    categories: Sequence[str],
    output_root: Path,
    seed: str = DEFAULT_BFCL_VARIANT_SEED,
    recipes_path: Path | None = None,
) -> BfclVariantOverlay:
    """Create an exclusive run-owned ``bfcl_eval`` copy for the selected variant."""
    verify_bfcl_package_data(package_root=source.package_root, files=source.identity.files)
    _require_bfcl_categories_in_identity(categories, variant_kind=variant_kind, source=source)
    if output_root.is_symlink() or (output_root.exists() and any(output_root.iterdir())):
        raise BenchEvalError(f"overlay root is not an exclusive empty directory: {output_root}")

    needs_reinst = variant_kind in ("bfcl-param-reinst-v1", "bfcl-param-reinst-alias-v1")
    needs_alias = variant_kind in ("bfcl-tool-alias-v1", "bfcl-param-reinst-alias-v1")
    needs_order = variant_kind == "bfcl-tool-order-v1"
    if needs_order:
        unsupported_cats = [
            cat for cat in sorted(set(categories)) if cat not in TOOL_ORDER_CATEGORIES
        ]
        if unsupported_cats:
            raise BenchEvalError(
                f"bfcl-tool-order-v1 only supports categories {sorted(TOOL_ORDER_CATEGORIES)}, "
                f"got {unsupported_cats}",
            )

    bfcl_cfg = binding.bfcl
    staged: StagedPackage | None = None
    if bfcl_cfg is not None and bfcl_cfg.mode == "configured":
        staged = stage_bfcl_package(
            source=source,
            spec=registration_spec_for(binding),
            output_root=output_root,
        )
        parent = staged.pythonpath
        pkg_dir = staged.package_dir
        base_digests = dict(staged.code_digests)
    else:
        verify_upstream_binding(binding, read_pinned_registry(source))
        source_digests = tree_digests(source.package_root)
        parent = output_root / STAGED_PACKAGE_PARENT
        pkg_dir = parent / STAGED_PACKAGE_NAME
        parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            source.package_root,
            pkg_dir,
            symlinks=False,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        base_digests = source_digests

    alias_by_id: dict[str, dict[str, str]] = {}
    prompt_mentions_by_id: dict[str, bool] = {}
    reinst_values_by_id: dict[str, tuple[float | int, float | int]] = {}
    tool_order_offsets_by_id: dict[str, int] = {}
    changed_files: dict[str, str] = {}

    recipes = load_param_reinst_recipes(recipes_path) if needs_reinst else ()
    effective_seed: str | None
    overlay_seed: str
    if needs_order:
        effective_seed = FROZEN_BFCL_TOOL_ORDER_V1_SEED
        overlay_seed = effective_seed
        for cat in TOOL_ORDER_CATEGORIES:
            if cat in categories:
                q_rel = f"data/BFCL_v4_{cat}.json"
                q_path = pkg_dir / q_rel
                derived_text, cat_offsets = derive_tool_order_text(
                    q_path.read_text(encoding="utf-8"), seed=effective_seed, category=cat
                )
                tool_order_offsets_by_id.update(cat_offsets)
                changed_files[q_rel] = _write_overlay_file(q_path, derived_text)
    elif needs_reinst or needs_alias:
        effective_seed = seed if needs_alias else None
        overlay_seed = seed
        for cat in sorted(set(categories)):
            q_rel = f"data/BFCL_v4_{cat}.json"
            a_rel = f"data/possible_answer/BFCL_v4_{cat}.json"
            q_path = pkg_dir / q_rel
            a_path = pkg_dir / a_rel
            q_text = q_path.read_text(encoding="utf-8")
            a_text = a_path.read_text(encoding="utf-8") if a_path.is_file() else None
            if needs_reinst:
                if a_text is None:
                    raise BenchEvalError(f"{cat}: possible_answer required for param-reinst")
                cat_recipes = [r for r in recipes if r.category == cat]
                if cat_recipes:
                    q_text, a_text, cat_vals = apply_param_reinst_to_jsonl(
                        question_text=q_text, answer_text=a_text, recipes=cat_recipes
                    )
                    reinst_values_by_id.update(cat_vals)
            if needs_alias:
                q_text, a_text, cat_aliases, cat_mentions = apply_tool_alias_to_jsonl(
                    question_text=q_text, answer_text=a_text, seed=seed
                )
                alias_by_id.update(cat_aliases)
                prompt_mentions_by_id.update(cat_mentions)
            changed_files[q_rel] = _write_overlay_file(q_path, q_text)
            if a_text is not None:
                changed_files[a_rel] = _write_overlay_file(a_path, a_text)
    else:
        effective_seed = None
        overlay_seed = seed

    _require_single_links(pkg_dir)
    current = tree_digests(pkg_dir)
    exclude_registration = staged is not None
    code_digests = {
        rel: d
        for rel, d in current.items()
        if rel not in changed_files and (not exclude_registration or rel != REGISTRATION_FILE)
    }
    expected_code = {
        rel: d
        for rel, d in base_digests.items()
        if rel not in changed_files and (not exclude_registration or rel != REGISTRATION_FILE)
    }
    if code_digests != expected_code:
        raise BenchEvalError("overlay copy code/scorer files do not match installed package")

    return BfclVariantOverlay(
        variant_kind=variant_kind,
        seed=overlay_seed,
        root=output_root,
        package_dir=pkg_dir,
        pythonpath=parent,
        changed_files=changed_files,
        code_digests=code_digests,
        staged=staged,
        alias_by_id=alias_by_id,
        prompt_mentions_by_id=prompt_mentions_by_id,
        reinst_values_by_id=reinst_values_by_id,
        effective_seed=effective_seed,
        campaign_seed=seed,
        tool_order_offsets_by_id=tool_order_offsets_by_id,
    )


def verify_bfcl_variant_overlay(
    overlay: BfclVariantOverlay,
    *,
    source: BfclPackageSource,
) -> None:
    if overlay.staged is not None:
        verify_staged_package(overlay.staged, source=source, declared_changes=overlay.changed_files)
        return
    verify_bfcl_package_data(package_root=source.package_root, files=source.identity.files)
    read_pinned_registry(source)
    installed = tree_digests(source.package_root)
    _require_single_links(overlay.package_dir)
    current = tree_digests(overlay.package_dir)
    expected = {**overlay.code_digests}
    for rel, pin in overlay.changed_files.items():
        expected[rel] = pin.removeprefix("sha256:")
    if set(current) != set(expected):
        raise BenchEvalError("overlay file set drifted from materialized copy")
    for rel, exp in expected.items():
        if current[rel] != exp:
            raise BenchEvalError(f"overlay file drifted from materialized bytes: {rel}")
        if rel not in overlay.changed_files and installed.get(rel) != current[rel]:
            raise BenchEvalError(f"overlay file drifted from installed package: {rel}")


def _verify_bfcl_treatment_preconditions(
    overlay: BfclVariantOverlay,
    *,
    source: BfclPackageSource,
    ids_by_cat: Mapping[str, Sequence[str]],
) -> None:
    """Confirm every requested item exists and received its declared treatment."""
    needs_order = overlay.variant_kind == "bfcl-tool-order-v1"
    needs_reinst = overlay.variant_kind in ("bfcl-param-reinst-v1", "bfcl-param-reinst-alias-v1")
    needs_alias = overlay.variant_kind in ("bfcl-tool-alias-v1", "bfcl-param-reinst-alias-v1")

    for cat, cat_ids in ids_by_cat.items():
        q_rel = f"data/BFCL_v4_{cat}.json"
        canon_path = source.package_root / q_rel
        over_path = overlay.package_dir / q_rel
        if not canon_path.is_file() or not over_path.is_file():
            raise BenchEvalError(f"BFCL question file missing for category {cat!r}: {q_rel}")
        canon_rows = {
            row["id"]: row
            for row in (
                json.loads(line)
                for line in canon_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
        }
        over_rows = {
            row["id"]: row
            for row in (
                json.loads(line)
                for line in over_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            )
        }
        for iid in cat_ids:
            if iid not in canon_rows or iid not in over_rows:
                raise BenchEvalError(f"BFCL instance id {iid!r} not found in {q_rel}")
            if needs_order:
                if iid not in overlay.tool_order_offsets_by_id:
                    raise BenchEvalError(
                        f"BFCL instance {iid!r} has no bfcl-tool-order-v1 permutation",
                    )
                if over_rows[iid] == canon_rows[iid]:
                    raise BenchEvalError(
                        f"BFCL instance {iid!r} is unchanged under bfcl-tool-order-v1",
                    )
            if needs_reinst:
                if iid not in overlay.reinst_values_by_id:
                    raise BenchEvalError(
                        f"BFCL instance {iid!r} has no reviewed param-reinst recipe",
                    )
                if over_rows[iid] == canon_rows[iid]:
                    raise BenchEvalError(
                        f"BFCL instance {iid!r} is unchanged under {overlay.variant_kind}",
                    )
            if needs_alias:
                if not overlay.alias_by_id.get(iid):
                    raise BenchEvalError(
                        f"BFCL instance {iid!r} received no tool alias "
                        f"under {overlay.variant_kind}",
                    )
                if over_rows[iid] == canon_rows[iid]:
                    raise BenchEvalError(
                        f"BFCL instance {iid!r} is unchanged under {overlay.variant_kind}",
                    )


def _extract_called_tool_names(raw_result: object) -> list[str]:
    names: list[str] = []
    if isinstance(raw_result, list):
        for item in raw_result:
            if isinstance(item, dict):
                names.extend(str(k) for k in item)
            elif isinstance(item, str):
                names.extend(_FUNC_CALL_NAME_RE.findall(item))
    elif isinstance(raw_result, str):
        names.extend(_FUNC_CALL_NAME_RE.findall(raw_result))
    return names


def _extract_numeric_args(raw_result: object) -> list[float]:
    nums: list[float] = []

    def _walk(val: object) -> None:
        if isinstance(val, bool):
            return
        if isinstance(val, (int, float)):
            nums.append(float(val))
        elif isinstance(val, dict):
            for v in val.values():
                _walk(v)
        elif isinstance(val, list):
            for v in val:
                _walk(v)
        elif isinstance(val, str):
            try:
                parsed = json.loads(val)
            except ValueError:
                for tok in _NUMBER_TOKEN_RE.findall(val):
                    nums.append(float(tok))
                return
            if isinstance(parsed, (dict, list, int, float)):
                _walk(parsed)
            else:
                for tok in _NUMBER_TOKEN_RE.findall(val):
                    nums.append(float(tok))

    _walk(raw_result)
    return nums


def detect_canonical_tool_echo(
    result_row: Mapping[str, object],
    alias_map: Mapping[str, str],
) -> tuple[bool, list[str]]:
    """True when model invoked an unseen original tool name instead of the alias."""
    called = _extract_called_tool_names(result_row.get("result"))
    originals: set[str] = set()
    for orig, alias in alias_map.items():
        if orig == alias:
            continue
        originals.add(orig)
        originals.add(orig.replace(".", "_"))
    echoed = sorted({name for name in called if name in originals})
    return bool(echoed), echoed


def detect_stale_param_echo(
    result_row: Mapping[str, object],
    *,
    orig_val: float | int,
    t_val: float | int,
) -> dict[str, bool]:
    """Detect whether model echoed the unseen canonical number ``O`` on a ``T`` run."""
    nums = _extract_numeric_args(result_row.get("result"))
    has_orig = any(abs(n - float(orig_val)) <= 1e-9 for n in nums)
    has_t = any(abs(n - float(t_val)) <= 1e-9 for n in nums)
    return {
        "echoed_orig_val": has_orig and float(orig_val) != float(t_val),
        "stale_only": has_orig and not has_t and float(orig_val) != float(t_val),
        "has_target_val": has_t,
    }


def _category_for_id(instance_id: str) -> str:
    # Match longest prefix first so ``parallel_multiple`` precedes ``parallel``.
    for cat in sorted((*LIVE_CATEGORIES, *NON_LIVE_CATEGORIES), key=len, reverse=True):
        if instance_id.startswith(f"{cat}_"):
            return cat
    raise BenchEvalError(f"cannot determine BFCL category for {instance_id!r}")


def _default_batch_runner(
    command: Sequence[str],
    *,
    cwd: Path | None,
    timeout_sec: int,
    env: Mapping[str, str],
) -> tuple[int, str, str, float]:
    start = time.monotonic()
    proc = subprocess.run(
        list(command),
        cwd=str(cwd) if cwd is not None else None,
        env=dict(env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=timeout_sec,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or "", time.monotonic() - start


def _parse_batch_score_file(score_path: Path, expected_ids: Sequence[str]) -> set[str]:
    """Return set of FAILED instance ids from an official ``BFCL_v4_<cat>_score.json``.

    Enforces native BFCL score-header and failure-row population invariants:
    finite accuracy reconciled against ``correct_count / total_count``, exact
    ``total_count == len(expected_ids)``, no duplicate failure rows, and every
    failure id belonging to ``expected_ids``.
    """
    expected_set = set(expected_ids)
    if len(expected_set) != len(expected_ids):
        raise BenchEvalError(f"{score_path}: duplicate expected_ids supplied")
    lines = [ln for ln in score_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        raise BenchEvalError(f"empty score file: {score_path}")
    try:
        header = json.loads(lines[0])
    except json.JSONDecodeError as exc:
        raise BenchEvalError(f"{score_path}: invalid score header JSON: {exc}") from exc
    if not isinstance(header, dict):
        raise BenchEvalError(f"{score_path}: score header must be a JSON object")
    raw_total = header.get("total_count")
    raw_correct = header.get("correct_count")
    raw_acc = header.get("accuracy")
    if (
        isinstance(raw_total, bool)
        or not isinstance(raw_total, int)
        or isinstance(raw_correct, bool)
        or not isinstance(raw_correct, int)
        or isinstance(raw_acc, bool)
        or not isinstance(raw_acc, (int, float))
        or not math.isfinite(float(raw_acc))
    ):
        raise BenchEvalError(f"{score_path}: invalid score header counts or accuracy")
    total = raw_total
    correct = raw_correct
    accuracy = float(raw_acc)
    if total <= 0 or total != len(expected_ids) or correct < 0 or correct > total:
        raise BenchEvalError(
            f"{score_path}: count mismatch total={total} expected={len(expected_ids)} "
            f"correct={correct}"
        )
    if not math.isclose(accuracy, correct / total, rel_tol=0.0, abs_tol=1e-6):
        raise BenchEvalError(
            f"{score_path}: header accuracy {accuracy!r} disagrees with "
            f"correct/total ({correct}/{total})"
        )
    failed_ids: set[str] = set()
    for ln in lines[1:]:
        try:
            row = json.loads(ln)
        except json.JSONDecodeError as exc:
            raise BenchEvalError(f"{score_path}: invalid failure row JSON: {exc}") from exc
        if not isinstance(row, dict) or row.get("valid") is not False:
            raise BenchEvalError(f"unexpected non-failure row in {score_path}")
        raw_id = row.get("id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            raise BenchEvalError(f"{score_path}: failure row missing string id")
        if raw_id not in expected_set:
            raise BenchEvalError(
                f"{score_path}: failure row id {raw_id!r} is outside selected population"
            )
        if raw_id in failed_ids:
            raise BenchEvalError(f"{score_path}: duplicate failure row id {raw_id!r}")
        failed_ids.add(raw_id)
    if len(failed_ids) != total - correct:
        raise BenchEvalError(
            f"{score_path}: count mismatch total={total} expected={len(expected_ids)} "
            f"correct={correct} failed_rows={len(failed_ids)}"
        )
    return failed_ids


def _parse_batch_generation_file(
    res_path: Path,
    expected_ids: Sequence[str],
) -> dict[str, dict[str, object]]:
    """Parse ``BFCL_v4_<cat>_result.json`` and require exact population match."""
    expected_set = set(expected_ids)
    gen_rows: dict[str, dict[str, object]] = {}
    for ln in res_path.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        try:
            obj = json.loads(ln)
        except json.JSONDecodeError as exc:
            raise BenchEvalError(f"{res_path}: invalid generation row JSON: {exc}") from exc
        if not isinstance(obj, dict):
            raise BenchEvalError(f"{res_path}: generation row must be a JSON object")
        raw_id = obj.get("id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            raise BenchEvalError(f"{res_path}: generation row missing string id")
        if raw_id in gen_rows:
            raise BenchEvalError(f"{res_path}: duplicate generation id {raw_id!r}")
        gen_rows[raw_id] = obj
    observed_set = set(gen_rows)
    if observed_set != expected_set:
        missing = sorted(expected_set - observed_set)
        extra = sorted(observed_set - expected_set)
        raise BenchEvalError(
            f"{res_path}: generation population mismatch missing={missing} extra={extra}"
        )
    return gen_rows


def _locate_category_file(root: Path, filename: str) -> Path:
    matches = sorted(p for p in root.rglob(filename) if p.is_file())
    if len(matches) != 1:
        raise BenchEvalError(f"expected 1 {filename} under {root}, found {len(matches)}")
    return matches[0]


def run_bfcl_variant_eval(
    *,
    variant_kind: BfclVariantKind,
    model_id: str,
    instance_ids: Sequence[str],
    output_path: Path,
    artifacts_dir: Path,
    repo_root: Path,
    run_id: str,
    provider_id: str = "bytellm",
    seed: str = DEFAULT_BFCL_VARIANT_SEED,
    num_threads: int = 16,
    timeout_sec: int = 900,
    temperature: float | None = None,
    execution_profile: ExecutionProfile = "E3",
    recipes_path: Path | None = None,
    package_root: Path | None = None,
    batch_runner: BfclBatchRunner | None = None,
    harness_version: str | None = None,
) -> tuple[EvidenceRecord, ...]:
    """Run official ``bfcl generate`` + ``bfcl evaluate`` on a staged variant overlay."""
    if not instance_ids:
        raise BenchEvalError("instance_ids must be non-empty")
    if len(set(instance_ids)) != len(instance_ids):
        raise BenchEvalError("instance_ids must not contain duplicates")
    if output_path.exists():
        raise BenchEvalError(f"evidence output already exists: {output_path}")

    binding = resolve_model_binding(model_id, provider_id=provider_id)
    launch = resolve_openai_compatible_launch(
        binding.provider_id, require_api_key=batch_runner is None
    )
    require_snapshot_endpoint(binding, base_url=launch.base_url)

    supported_models, pinned_version = _load_supported_models_manifest()
    registry_id = binding.bfcl.registry_id if binding.bfcl is not None else model_id
    configured = binding.bfcl is not None and binding.bfcl.mode == "configured"
    if not configured and registry_id not in supported_models:
        raise BenchEvalError(
            f"bfcl model {model_id!r} (registry key {registry_id!r}) is not in the pinned "
            f"upstream BFCL supported-models manifest",
        )
    if batch_runner is None:
        captured_hv: str | None = None
    elif harness_version is not None:
        captured_hv = harness_version
    elif package_root is not None:
        captured_hv = bfcl_harness_version() or f"bfcl-eval@{pinned_version}"
    else:
        captured_hv = None
    base_hv = _require_pinned_harness_version(
        pinned_version=pinned_version,
        captured_version=captured_hv,
    )

    catalog = load_benchmark_catalog()
    bench_key = "bfcl-v4-live" if variant_kind == "live" else "bfcl-v4"
    identity = catalog.by_id_or_alias(bench_key).identity
    if not isinstance(identity, BfclPackageDataIdentity):
        raise BenchEvalError(f"{bench_key!r} has no BFCL package-data identity")
    pkg_root = package_root if package_root is not None else default_bfcl_package_root()
    source = BfclPackageSource(
        package_root=pkg_root,
        identity=identity,
        registry_sha256=bfcl_registry_pin(),
    )

    ids_by_cat: dict[str, list[str]] = {}
    for iid in instance_ids:
        cat = _category_for_id(iid)
        ids_by_cat.setdefault(cat, []).append(iid)
    categories = tuple(sorted(ids_by_cat))
    _require_bfcl_categories_in_identity(categories, variant_kind=variant_kind, source=source)

    artifacts_dir = Path(artifacts_dir)
    if artifacts_dir.exists() and any(artifacts_dir.iterdir()):
        raise BenchEvalError(f"artifacts_dir is not empty: {artifacts_dir}")
    art_fd = open_owned_dir_fd(artifacts_dir, role="bfcl variant artifacts dir")
    os.close(art_fd)

    overlay_root = artifacts_dir / OVERLAY_DIR
    overlay = materialize_bfcl_variant_overlay(
        source=source,
        binding=binding,
        variant_kind=variant_kind,
        categories=categories,
        output_root=overlay_root,
        seed=seed,
        recipes_path=recipes_path,
    )
    _verify_bfcl_treatment_preconditions(overlay, source=source, ids_by_cat=ids_by_cat)

    result_root = artifacts_dir / "results"
    score_root = artifacts_dir / "scores"
    project_root = artifacts_dir / "bfcl-project"
    for d in (result_root, score_root, project_root):
        fd = open_owned_dir_fd(d, role=f"bfcl {d.name}")
        os.close(fd)
    proj_fd = open_owned_dir_fd(project_root, role="bfcl project")
    try:
        write_text_at_exclusive(
            proj_fd,
            "test_case_ids_to_generate.json",
            json.dumps(ids_by_cat, sort_keys=True) + "\n",
        )
    finally:
        os.close(proj_fd)

    study_dir = artifacts_dir / "study"
    study_fd = open_owned_dir_fd(study_dir, role="bfcl variant study dir")
    try:
        manifest_payload = {
            "schema_version": "bfcl-variant-study-v1",
            "variant_kind": variant_kind,
            "seed": overlay.seed,
            "effective_transformation_seed": overlay.effective_seed,
            "campaign_seed": seed,
            "model_id": model_id,
            "api_model": binding.api_model,
            "model_binding_sha256": binding.sha256,
            "registry_id": registry_id,
            "changed_files": overlay.changed_files,
            "derived_data_sha256": (
                f"sha256:{combined_data_sha256(overlay.changed_files)}"
                if overlay.changed_files
                else None
            ),
            "prompt_mentions_by_id": overlay.prompt_mentions_by_id,
            "alias_count": len(overlay.alias_by_id),
            "reinst_ids": sorted(overlay.reinst_values_by_id),
        }
        write_text_at_exclusive(
            study_fd,
            BFCL_VARIANT_MANIFEST_NAME,
            json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n",
        )
    finally:
        os.close(study_fd)

    env = dict(launch.environment)
    env["BFCL_PROJECT_ROOT"] = str(project_root.resolve())
    env["PYTHONPATH"] = str(overlay.pythonpath)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    cats_arg = ",".join(categories)
    gen_cmd = [
        BFCL_COMMAND,
        "generate",
        "--model",
        registry_id,
        "--run-ids",
        "--allow-overwrite",
        "--num-threads",
        str(num_threads),
        "--result-dir",
        str(result_root.resolve()),
    ]
    if temperature is not None:
        gen_cmd.extend(["--temperature", str(temperature)])
    eval_cmd = [
        BFCL_COMMAND,
        "evaluate",
        "--test-category",
        cats_arg,
        "--result-dir",
        str(result_root.resolve()),
        "--score-dir",
        str(score_root.resolve()),
        "--partial-eval",
        "--model",
        registry_id,
    ]

    verify_bfcl_variant_overlay(overlay, source=source)
    runner = batch_runner if batch_runner is not None else _default_batch_runner
    g_rc, g_out, g_err, g_lat = runner(gen_cmd, cwd=repo_root, timeout_sec=timeout_sec, env=env)
    root_fd = open_owned_dir_fd(artifacts_dir, role="bfcl variant artifacts")
    try:
        write_text_at_exclusive(root_fd, "generate.stdout.log", g_out)
        write_text_at_exclusive(root_fd, "generate.stderr.log", g_err)
    finally:
        os.close(root_fd)
    if g_rc != 0:
        raise AdapterFailureError(
            f"bfcl generate failed rc={g_rc}: {g_err[-300:]}",
            failure_label="harness_failure",
            latency_sec=g_lat,
        )

    verify_bfcl_variant_overlay(overlay, source=source)
    e_rc, e_out, e_err, e_lat = runner(
        eval_cmd,
        cwd=repo_root,
        timeout_sec=max(1, timeout_sec - int(g_lat)),
        env=env,
    )
    root_fd = open_owned_dir_fd(artifacts_dir, role="bfcl variant artifacts")
    try:
        write_text_at_exclusive(root_fd, "evaluate.stdout.log", e_out)
        write_text_at_exclusive(root_fd, "evaluate.stderr.log", e_err)
    finally:
        os.close(root_fd)
    verify_bfcl_variant_overlay(overlay, source=source)

    is_stdev_crash = (
        e_rc != 0
        and "StatisticsError: stdev requires at least two data points" in e_err
        and "get_cost_latency_info" in e_err
    )
    if e_rc != 0 and not is_stdev_crash:
        raise AdapterFailureError(
            f"bfcl evaluate failed rc={e_rc}: {e_err[-300:]}",
            failure_label="harness_failure",
            latency_sec=g_lat + e_lat,
        )

    eff_hv = (
        f"{base_hv}+registration-{overlay.staged.registration_sha256.removeprefix('sha256:')}"
        if overlay.staged is not None
        else base_hv
    )

    # Validate every category's score and generation artifacts completely before
    # emitting any evidence row so corrupt artifacts never leave partial output.
    parsed_by_cat: dict[str, tuple[Path, Path, set[str], dict[str, dict[str, object]]]] = {}
    for cat in categories:
        cat_ids = ids_by_cat[cat]
        res_path = _locate_category_file(result_root, f"BFCL_v4_{cat}_result.json")
        score_path = _locate_category_file(score_root, f"BFCL_v4_{cat}_score.json")
        failed_ids = _parse_batch_score_file(score_path, cat_ids)
        gen_rows = _parse_batch_generation_file(res_path, cat_ids)
        parsed_by_cat[cat] = (res_path, score_path, failed_ids, gen_rows)

    records: list[EvidenceRecord] = []
    sink = JsonlEvidenceSink()
    for cat in categories:
        cat_ids = ids_by_cat[cat]
        res_path, score_path, failed_ids, gen_rows = parsed_by_cat[cat]

        for iid in cat_ids:
            gen_row = gen_rows[iid]
            inf_err = generation_inference_error(gen_row) if gen_row else None
            usage = generation_usage(gen_row) if gen_row else None
            token_usage: dict[str, int] | None = None
            row_latency = 0.0
            if usage is not None:
                tu: dict[str, int] = {}
                if "input_token_count" in usage:
                    tu["input_tokens"] = int(usage["input_token_count"])
                if "output_token_count" in usage:
                    tu["output_tokens"] = int(usage["output_token_count"])
                token_usage = tu or None
                if "latency" in usage:
                    row_latency = float(usage["latency"])

            official_pass = iid not in failed_ids
            failure_class: FailureLabel | None = None
            primary_pass = official_pass
            counts = True
            if inf_err is not None:
                primary_pass = False
                failure_class = INFERENCE_FAILURE_CLASS
                counts = False
            elif not primary_pass:
                failure_class = "model_wrong_solution"

            meta: dict[str, str] = {
                "adapter_id": BFCL_ADAPTER_ID,
                "harness_kind": "bfcl-native",
                "harness_version": eff_hv,
                "api_model": binding.api_model,
                "model_binding_sha256": binding.sha256,
                "bfcl_registry_id": registry_id,
                "variant_kind": variant_kind,
                "variant_seed": overlay.seed,
                "campaign_seed": seed,
                "bfcl_category": cat,
            }
            if overlay.effective_seed is not None:
                meta["effective_transformation_seed"] = overlay.effective_seed
            if is_stdev_crash:
                meta["bfcl_post_score_summary_failure"] = POST_SCORE_SUMMARY_FAILURE
            # ADR-SV-04: record echo observations only on eligible attempts with
            # an actual non-null generation payload; never stamp "false" from
            # inference errors or absent/null generation payloads.
            observable_attempt = (
                inf_err is None
                and isinstance(gen_row, Mapping)
                and "result" in gen_row
                and gen_row.get("result") is not None
            )
            if observable_attempt and iid in overlay.alias_by_id:
                echoed, echoed_names = detect_canonical_tool_echo(gen_row, overlay.alias_by_id[iid])
                meta["echoed_canonical_tool"] = "true" if echoed else "false"
                if echoed_names:
                    meta["echoed_tool_names"] = ",".join(echoed_names)
                meta["prompt_mentions_orig_name"] = (
                    "true" if overlay.prompt_mentions_by_id.get(iid) else "false"
                )
            if observable_attempt and iid in overlay.reinst_values_by_id:
                orig_v, t_v = overlay.reinst_values_by_id[iid]
                echo_stats = detect_stale_param_echo(gen_row, orig_val=orig_v, t_val=t_v)
                meta["echoed_orig_param"] = "true" if echo_stats["echoed_orig_val"] else "false"
                meta["stale_param_only"] = "true" if echo_stats["stale_only"] else "false"
                meta["orig_val"] = str(orig_v)
                meta["t_val"] = str(t_v)

            record = EvidenceRecord(
                run_id=run_id,
                task_id=iid,
                model_id=model_id,
                execution_profile=execution_profile,
                backend=INSPECT_BACKEND,
                primary_pass=primary_pass,
                partial_score=1.0 if primary_pass else 0.0,
                cost_usd=0.0,
                latency_sec=row_latency,
                failure_labels=[failure_class] if failure_class is not None else [],
                artifact_paths=[
                    str(score_path.resolve()),
                    str(res_path.resolve()),
                    str((study_dir / BFCL_VARIANT_MANIFEST_NAME).resolve()),
                ],
                verifier_log_path=str(score_path.resolve()),
                adapter_metadata=meta,
                created_at=datetime.now(tz=UTC),
                benchmark_id="bfcl-v4-live" if variant_kind == "live" else "bfcl-v4",
                benchmark_version=f"bfcl-v4@{variant_kind}-{overlay.seed}",
                slice_id=f"bfcl-{variant_kind}",
                adapter_id=BFCL_ADAPTER_ID,
                harness_kind="bfcl-native",
                harness_version=eff_hv,
                provider_id=binding.provider_id,
                instance_id=iid,
                native_score={
                    "official_pass": official_pass,
                    "score_file": str(score_path.resolve()),
                    "result_file": str(res_path.resolve()),
                },
                normalized_score=1.0 if primary_pass else 0.0,
                interpretation_label="diagnostic",
                contamination_label="public_possible",
                verifier_integrity_label="native",
                cleanup_result="skipped",
                failure_class=failure_class,
                counts_toward_pass_at_k=counts,
                access_control_source=model_only_access().access_control_source,
                egress_control=model_only_access().egress_control,
                repository_history=model_only_access().repository_history,
                retrieval_audit=model_only_access().retrieval_audit,
                token_usage=token_usage,
            )
            sink.append_jsonl(output_path, record)
            records.append(record)
    return tuple(records)


def _bfcl_binding_signature(
    rows: Sequence[EvidenceRecord],
    *,
    arm_name: str,
) -> dict[str, str | None]:
    axes: dict[str, set[str | None]] = {
        "run_id": set(),
        "benchmark_id": set(),
        "benchmark_version": set(),
        "variant_seed": set(),
        "effective_transformation_seed": set(),
        "effective_seed": set(),
        "model_id": set(),
        "adapter_id": set(),
        "harness_kind": set(),
        "harness_version": set(),
        "provider_id": set(),
        "api_model": set(),
        "bfcl_registry_id": set(),
        "model_binding_sha256": set(),
    }
    for row in rows:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        axes["run_id"].add(row.run_id)
        axes["benchmark_id"].add(row.benchmark_id)
        axes["benchmark_version"].add(row.benchmark_version)
        axes["variant_seed"].add(meta.get("variant_seed"))
        axes["effective_transformation_seed"].add(meta.get("effective_transformation_seed"))
        axes["effective_seed"].add(
            meta.get("effective_transformation_seed") or meta.get("variant_seed"),
        )
        axes["model_id"].add(row.model_id)
        axes["adapter_id"].add(row.adapter_id)
        axes["harness_kind"].add(row.harness_kind)
        axes["harness_version"].add(row.harness_version)
        axes["provider_id"].add(row.provider_id)
        axes["api_model"].add(meta.get("api_model"))
        axes["bfcl_registry_id"].add(meta.get("bfcl_registry_id"))
        axes["model_binding_sha256"].add(meta.get("model_binding_sha256"))
    resolved: dict[str, str | None] = {}
    for axis, values in axes.items():
        if len(values) > 1:
            raise EvidenceValidationError(
                f"multiple {axis} values mixed in {arm_name}: {sorted(values, key=str)}",
            )
        resolved[axis] = next(iter(values)) if values else None
    return resolved


def _prepare_bfcl_arm(
    records: Sequence[EvidenceRecord],
    *,
    arm_name: str,
    expected_role: Literal["canonical", "variant"],
) -> tuple[list[EvidenceRecord], dict[str, EvidenceRecord], dict[str, str | None]]:
    deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
    if conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records in {arm_name}: {', '.join(conflicts)}",
        )
    seen_items: set[str] = set()
    duplicate_items: set[str] = set()
    variant_kinds: set[str | None] = set()
    for row in deduped:
        item_id = row.instance_id or row.task_id
        vk = (
            row.adapter_metadata.get("variant_kind")
            if isinstance(row.adapter_metadata, Mapping)
            else None
        )
        if expected_role == "canonical":
            if vk not in (None, "canonical"):
                raise EvidenceValidationError(
                    f"canonical arm received non-canonical variant_kind={vk!r} for {item_id}",
                )
        else:
            if vk not in _BFCL_TREATMENT_KINDS:
                raise EvidenceValidationError(
                    f"variant arm requires a recognized BFCL treatment variant_kind "
                    f"{sorted(_BFCL_TREATMENT_KINDS)}, got {vk!r} for {item_id}",
                )
        variant_kinds.add(vk)
        if item_id in seen_items:
            duplicate_items.add(item_id)
        seen_items.add(item_id)
    if duplicate_items:
        raise EvidenceValidationError(
            f"ambiguous repeated item observations in {arm_name}: "
            f"{', '.join(sorted(duplicate_items))}; supply one run per arm",
        )
    if expected_role == "variant" and len(variant_kinds) > 1:
        raise EvidenceValidationError(
            f"multiple variant_kind treatments mixed in {arm_name}: "
            f"{sorted(variant_kinds, key=str)}",
        )
    signature = _bfcl_binding_signature(deduped, arm_name=arm_name)
    eligible_map = {(r.instance_id or r.task_id): r for r in deduped if eligible_for_pass_at_k(r)}
    return deduped, eligible_map, signature


def summarize_bfcl_variants(
    *,
    canonical_records: Sequence[EvidenceRecord],
    variant_records: Sequence[EvidenceRecord],
) -> dict[str, object]:
    """Compare a canonical BFCL slice against a variant slice over deduplicated eligible ids."""
    c_rows, c_elig, c_sig = _prepare_bfcl_arm(
        canonical_records,
        arm_name="canonical",
        expected_role="canonical",
    )
    v_rows, v_elig, v_sig = _prepare_bfcl_arm(
        variant_records,
        arm_name="variant",
        expected_role="variant",
    )
    if c_rows and v_rows:
        for axis in (
            "model_id",
            "adapter_id",
            "harness_kind",
            "harness_version",
            "provider_id",
            "api_model",
            "bfcl_registry_id",
            "model_binding_sha256",
        ):
            if c_sig[axis] != v_sig[axis]:
                raise EvidenceValidationError(
                    f"{axis} mismatch across canonical and variant arms: "
                    f"{c_sig[axis]!r} vs {v_sig[axis]!r}",
                )
    shared = sorted(set(c_elig) & set(v_elig))
    c_pass = sum(1 for tid in shared if c_elig[tid].primary_pass)
    v_pass = sum(1 for tid in shared if v_elig[tid].primary_pass)
    n = len(shared)
    c_r, c_lo, c_hi = wilson(c_pass, n)
    v_r, v_lo, v_hi = wilson(v_pass, n)
    delta = (v_r - c_r) if n else 0.0
    ci = newcombe_diff(c_r, c_lo, c_hi, v_r, v_lo, v_hi, delta) if n else (0.0, 0.0)
    c_only = sum(1 for tid in shared if c_elig[tid].primary_pass and not v_elig[tid].primary_pass)
    v_only = sum(1 for tid in shared if not c_elig[tid].primary_pass and v_elig[tid].primary_pass)
    v_elig_rows = list(v_elig.values())
    tool_observed = [
        r
        for r in v_elig_rows
        if r.adapter_metadata.get("echoed_canonical_tool") in ("true", "false")
    ]
    param_observed = [
        r for r in v_elig_rows if r.adapter_metadata.get("echoed_orig_param") in ("true", "false")
    ]
    echo_overlap = sum(
        1
        for r in v_elig_rows
        if r.adapter_metadata.get("echoed_canonical_tool") in ("true", "false")
        and r.adapter_metadata.get("echoed_orig_param") in ("true", "false")
    )
    echo_any_observed = len(tool_observed) + len(param_observed) - echo_overlap
    tool_echoes = sum(
        1 for r in tool_observed if r.adapter_metadata.get("echoed_canonical_tool") == "true"
    )
    param_echoes = sum(
        1 for r in param_observed if r.adapter_metadata.get("echoed_orig_param") == "true"
    )
    stale_only = sum(
        1 for r in param_observed if r.adapter_metadata.get("stale_param_only") == "true"
    )
    exact_p = exact_binomial_two_sided(c_only, v_only)
    return {
        "canonical_total": len(c_rows),
        "variant_total": len(v_rows),
        "variant_eligible": len(v_elig_rows),
        "shared_eligible": n,
        "canonical_passed": c_pass,
        "canonical_rate": round(c_r, 6) if n else None,
        "variant_passed": v_pass,
        "variant_rate": round(v_r, 6) if n else None,
        "paired_delta": round(delta, 6) if n else None,
        "newcombe_95": [round(ci[0], 6), round(ci[1], 6)] if n else None,
        "canonical_only": c_only,
        "variant_only": v_only,
        "exact_binomial_p": exact_p,
        "exact_binomial_p_unrounded": exact_p,
        "tool_name_echo_count": tool_echoes,
        "tool_echo_observed_count": len(tool_observed),
        "param_echo_count": param_echoes,
        "param_echo_observed_count": len(param_observed),
        "stale_param_only_count": stale_only,
        "echo_overlap_count": echo_overlap,
        "echo_any_observed_count": echo_any_observed,
        "variant_input_tokens": sum((r.token_usage or {}).get("input_tokens", 0) for r in v_rows),
        "variant_output_tokens": sum((r.token_usage or {}).get("output_tokens", 0) for r in v_rows),
    }


__all__ = [
    "BFCL_VARIANT_MANIFEST_NAME",
    "DEFAULT_BFCL_VARIANT_SEED",
    "FROZEN_BFCL_TOOL_ORDER_V1_SEED",
    "LIVE_CATEGORIES",
    "NON_LIVE_CATEGORIES",
    "REINST_RECIPES_FILE",
    "BfclBatchRunner",
    "BfclVariantKind",
    "BfclVariantOverlay",
    "ParamReinstRecipe",
    "apply_param_reinst_to_jsonl",
    "apply_tool_alias_to_jsonl",
    "default_bfcl_package_root",
    "detect_canonical_tool_echo",
    "detect_stale_param_echo",
    "load_param_reinst_recipes",
    "materialize_bfcl_variant_overlay",
    "run_bfcl_variant_eval",
    "summarize_bfcl_variants",
    "tool_alias_name",
    "verify_bfcl_variant_overlay",
]
