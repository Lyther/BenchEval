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

import ast
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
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
    bfcl_pinned_harness_version,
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
    registration_spec_for,
    stage_bfcl_package,
    verify_staged_package,
)
from bencheval.bfcl_study import (
    OVERLAY_DIR,
    derive_tool_order_text,
    permute_functions,
    rotation_offset,
    tree_digests,
)
from bencheval.domain import ExecutionProfile, FailureLabel
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink, eligible_for_pass_at_k
from bencheval.exceptions import AdapterFailureError, BenchEvalError
from bencheval.identity_strings import combined_data_sha256
from bencheval.model_binding import ModelBinding, require_snapshot_endpoint, resolve_model_binding
from bencheval.paths import repo_root as default_repo_root
from bencheval.provider_registry import resolve_openai_compatible_launch
from bencheval.run_isolation import (
    open_owned_dir_fd,
    write_text_at_exclusive,
)
from bencheval.stats import exact_binomial_two_sided, paired_diff_ci, wilson

BfclVariantKind = Literal[
    "canonical",
    "live",
    "bfcl-tool-order-v1",
    "bfcl-tool-alias-v1",
    "bfcl-param-reinst-v1",
    "bfcl-param-reinst-alias-v1",
    "bfcl-param-key-alias-v1",
    "bfcl-schema-alias-v1",
    "bfcl-tool-absent-v1",
]

DEFAULT_BFCL_VARIANT_SEED = "m-ap1-bfcl-20261207"
REINST_RECIPES_FILE = "bfcl-param-reinst-17-v1.json"
BFCL_VARIANT_MANIFEST_NAME = "bfcl-variant-manifest.json"
TOOL_ORDER_CATEGORIES: frozenset[str] = frozenset({"multiple", "parallel_multiple"})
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
_PARAM_KEY_PREFIXES: tuple[str, ...] = ("v", "p", "arg", "param_")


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
    order_offsets_by_id: dict[str, int] = field(default_factory=dict)
    param_key_by_id: dict[str, dict[str, dict[str, str]]] = field(default_factory=dict)
    absent_by_id: dict[str, tuple[str, str, tuple[str, ...]]] = field(default_factory=dict)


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


def apply_tool_order_any_jsonl(*, question_text: str, seed: str) -> str:
    """Deterministically rotate ``function`` lists for every row with >= 2 tools."""
    out: list[str] = []
    for ln in question_text.splitlines():
        if not ln.strip():
            continue
        row = json.loads(ln)
        funcs = row.get("function") or []
        if len(funcs) >= 2:
            iid = str(row["id"])
            offset = rotation_offset(seed=seed, instance_id=iid, function_count=len(funcs))
            row = {**row, "function": permute_functions(funcs, offset)}
        out.append(json.dumps(row, ensure_ascii=False))
    return "\n".join(out) + "\n"


def _permute_param_keys(
    orig_keys: Sequence[str], *, seed: str, instance_id: str, fn_name: str
) -> tuple[str, ...]:
    if len(orig_keys) < 2:
        return tuple(orig_keys)

    def _score(key: str) -> tuple[str, str]:
        payload = json.dumps(
            ["bfcl-param-key-order-v1", seed, instance_id, fn_name, key],
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest(), key

    perm = tuple(sorted(orig_keys, key=_score))
    if perm == tuple(orig_keys):
        perm = perm[1:] + perm[:1]
    return perm


def _select_opaque_param_names(count: int, *, forbidden: set[str]) -> tuple[str, ...]:
    for prefix in _PARAM_KEY_PREFIXES:
        candidates = tuple(f"{prefix}{idx}" for idx in range(1, count + 1))
        if forbidden.isdisjoint(candidates):
            return candidates
    salt = 1
    while True:
        candidates = tuple(f"k_{salt}_{idx}" for idx in range(1, count + 1))
        if forbidden.isdisjoint(candidates):
            return candidates
        salt += 1


def apply_param_key_alias_to_jsonl(
    *,
    question_text: str,
    answer_text: str | None,
    seed: str,
) -> tuple[str, str | None, dict[str, dict[str, dict[str, str]]]]:
    """Bijectively rename parameter keys, shuffle order, and record ``k = orig`` in description."""
    q_rows = [json.loads(ln) for ln in question_text.splitlines() if ln.strip()]
    param_key_by_id: dict[str, dict[str, dict[str, str]]] = {}
    out_q: list[str] = []

    for row in q_rows:
        iid = str(row["id"])
        funcs = row["function"]
        all_row_orig_keys: set[str] = set()
        for fn in funcs:
            params = fn.get("parameters") if isinstance(fn, dict) else None
            props = params.get("properties") if isinstance(params, dict) else None
            if isinstance(props, dict):
                all_row_orig_keys.update(str(k) for k in props)

        row_map: dict[str, dict[str, str]] = {}
        new_funcs: list[dict[str, object]] = []
        for fn in funcs:
            fn_name = str(fn["name"])
            params = fn.get("parameters")
            props = params.get("properties") if isinstance(params, dict) else None
            if not isinstance(props, dict) or not props:
                row_map[fn_name] = {}
                new_funcs.append(dict(fn))
                continue

            orig_keys = [str(k) for k in props]
            permuted = _permute_param_keys(orig_keys, seed=seed, instance_id=iid, fn_name=fn_name)
            opaque = _select_opaque_param_names(len(permuted), forbidden=all_row_orig_keys)
            fn_map = dict(zip(permuted, opaque, strict=True))
            row_map[fn_name] = fn_map

            new_props: dict[str, object] = {}
            for orig_k in permuted:
                new_k = fn_map[orig_k]
                spec = props[orig_k]
                if isinstance(spec, dict):
                    orig_desc = str(spec.get("description") or "").strip()
                    tagged_desc = (
                        f"{new_k} = {orig_k}. {orig_desc}" if orig_desc else f"{new_k} = {orig_k}."
                    )
                    new_props[new_k] = {**spec, "description": tagged_desc}
                else:
                    new_props[new_k] = spec

            new_params = {**params, "properties": new_props}
            raw_req = params.get("required")
            if isinstance(raw_req, list):
                req_set = {str(k) for k in raw_req}
                ordered_req = [fn_map[orig_k] for orig_k in permuted if orig_k in req_set]
                extra_req = [str(k) for k in raw_req if str(k) not in fn_map]
                new_params["required"] = [*ordered_req, *extra_req]

            new_funcs.append({**fn, "parameters": new_params})

        param_key_by_id[iid] = row_map
        out_q.append(json.dumps({**row, "function": new_funcs}, ensure_ascii=False))

    out_a: str | None = None
    if answer_text is not None:
        a_rows = [json.loads(ln) for ln in answer_text.splitlines() if ln.strip()]
        out_a_lines: list[str] = []
        for a_row in a_rows:
            iid = str(a_row["id"])
            if iid not in param_key_by_id:
                raise BenchEvalError(f"possible_answer id {iid!r} missing from question file")
            row_map = param_key_by_id[iid]
            new_gt: list[dict[str, object]] = []
            for call in a_row["ground_truth"]:
                if not isinstance(call, dict) or len(call) != 1:
                    raise BenchEvalError(f"{iid}: unexpected ground_truth call entry")
                fn_name, args = next(iter(call.items()))
                if fn_name not in row_map:
                    raise BenchEvalError(
                        f"{iid}: ground_truth tool {fn_name!r} absent from function list"
                    )
                if not isinstance(args, dict):
                    raise BenchEvalError(f"{iid}: unexpected ground_truth args mapping")
                fn_map = row_map[fn_name]
                new_args = {fn_map.get(str(k), str(k)): v for k, v in args.items()}
                new_gt.append({fn_name: new_args})
            out_a_lines.append(json.dumps({**a_row, "ground_truth": new_gt}, ensure_ascii=False))
        out_a = "\n".join(out_a_lines) + "\n"

    return "\n".join(out_q) + "\n", out_a, param_key_by_id


def apply_tool_absent_to_jsonl(
    *,
    multiple_q_text: str,
    multiple_a_text: str,
    selected_ids: Sequence[str],
    seed: str,
) -> tuple[str, str, str, dict[str, tuple[str, str, tuple[str, ...]]]]:
    """Build balanced 50/50 ``true_present`` (``multiple``) + ``true_absent`` files."""
    clean_ids = tuple(selected_ids)
    if len(clean_ids) < 2:
        raise BenchEvalError(
            "bfcl-tool-absent-v1 requires at least 2 instance_ids for balanced splitting"
        )
    if len(set(clean_ids)) != len(clean_ids):
        raise BenchEvalError("bfcl-tool-absent-v1 requires unique instance_ids")
    for iid in clean_ids:
        if _category_for_id(iid) != "multiple":
            raise BenchEvalError(
                f"bfcl-tool-absent-v1 requires 'multiple' category ids (got {iid!r})"
            )

    q_by_id = {
        str(row["id"]): row
        for row in (json.loads(ln) for ln in multiple_q_text.splitlines() if ln.strip())
    }
    a_by_id = {
        str(row["id"]): row
        for row in (json.loads(ln) for ln in multiple_a_text.splitlines() if ln.strip())
    }
    for iid in clean_ids:
        if iid not in q_by_id or iid not in a_by_id:
            raise BenchEvalError(f"bfcl-tool-absent-v1 id {iid!r} missing from BFCL multiple data")

    def _split_key(iid: str) -> tuple[str, str]:
        payload = json.dumps(
            ["bfcl-tool-absent-v1", seed, iid],
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest(), iid

    absent_n = len(clean_ids) // 2
    absent_ids = set(sorted(clean_ids, key=_split_key)[:absent_n])

    present_q_lines: list[str] = []
    present_a_lines: list[str] = []
    absent_q_lines: list[str] = []
    absent_map: dict[str, tuple[str, str, tuple[str, ...]]] = {}
    irr_index = 0

    for iid in clean_ids:
        q_row = q_by_id[iid]
        a_row = a_by_id[iid]
        if iid not in absent_ids:
            present_q_lines.append(json.dumps(q_row, ensure_ascii=False))
            present_a_lines.append(json.dumps(a_row, ensure_ascii=False))
            absent_map[iid] = ("true_present", iid, ())
            continue

        gt_calls = a_row.get("ground_truth") or []
        removed_tools = tuple(sorted({str(next(iter(call))) for call in gt_calls if call}))
        removed_norms = set(removed_tools) | {t.replace(".", "_") for t in removed_tools}
        remaining_funcs = [
            fn
            for fn in q_row["function"]
            if str(fn["name"]) not in removed_norms
            and str(fn["name"]).replace(".", "_") not in removed_norms
        ]
        if len(remaining_funcs) < 1:
            raise BenchEvalError(
                f"{iid}: removing ground-truth tool(s) {removed_tools} leaves 0 distractors"
            )
        eval_id = f"irrelevance_{irr_index}"
        irr_index += 1
        absent_row = {
            "id": eval_id,
            "question": q_row["question"],
            "function": remaining_funcs,
        }
        absent_q_lines.append(json.dumps(absent_row, ensure_ascii=False))
        absent_map[iid] = ("true_absent", eval_id, removed_tools)

    return (
        "\n".join(present_q_lines) + "\n",
        "\n".join(present_a_lines) + "\n",
        "\n".join(absent_q_lines) + "\n",
        absent_map,
    )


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


def materialize_bfcl_variant_overlay(
    *,
    source: BfclPackageSource,
    binding: ModelBinding,
    variant_kind: BfclVariantKind,
    categories: Sequence[str],
    output_root: Path,
    seed: str = DEFAULT_BFCL_VARIANT_SEED,
    recipes_path: Path | None = None,
    instance_ids: Sequence[str] | None = None,
) -> BfclVariantOverlay:
    """Create an exclusive run-owned ``bfcl_eval`` copy for the selected variant."""
    verify_bfcl_package_data(package_root=source.package_root, files=source.identity.files)
    if output_root.is_symlink() or (output_root.exists() and any(output_root.iterdir())):
        raise BenchEvalError(f"overlay root is not an exclusive empty directory: {output_root}")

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
    order_offsets_by_id: dict[str, int] = {}
    param_key_by_id: dict[str, dict[str, dict[str, str]]] = {}
    absent_by_id: dict[str, tuple[str, str, tuple[str, ...]]] = {}
    changed_files: dict[str, str] = {}

    needs_reinst = variant_kind in ("bfcl-param-reinst-v1", "bfcl-param-reinst-alias-v1")
    needs_alias = variant_kind in (
        "bfcl-tool-alias-v1",
        "bfcl-param-reinst-alias-v1",
        "bfcl-schema-alias-v1",
    )
    needs_param_key_alias = variant_kind in ("bfcl-param-key-alias-v1", "bfcl-schema-alias-v1")
    needs_tool_order_all = variant_kind == "bfcl-schema-alias-v1"
    needs_order = variant_kind == "bfcl-tool-order-v1"
    needs_absent = variant_kind == "bfcl-tool-absent-v1"
    recipes = load_param_reinst_recipes(recipes_path) if needs_reinst else ()

    if variant_kind == "live":
        bad_live = [c for c in categories if c not in LIVE_CATEGORIES]
        if bad_live:
            raise BenchEvalError(
                f"BFCL live variant only supports live categories, got {bad_live!r}"
            )
    if needs_absent:
        if not instance_ids:
            raise BenchEvalError("bfcl-tool-absent-v1 requires explicit instance_ids")
        mq_rel = "data/BFCL_v4_multiple.json"
        ma_rel = "data/possible_answer/BFCL_v4_multiple.json"
        iq_rel = "data/BFCL_v4_irrelevance.json"
        mq_out, ma_out, iq_out, absent_map = apply_tool_absent_to_jsonl(
            multiple_q_text=(pkg_dir / mq_rel).read_text(encoding="utf-8"),
            multiple_a_text=(pkg_dir / ma_rel).read_text(encoding="utf-8"),
            selected_ids=instance_ids,
            seed=seed,
        )
        changed_files[mq_rel] = _write_overlay_file(pkg_dir / mq_rel, mq_out)
        changed_files[ma_rel] = _write_overlay_file(pkg_dir / ma_rel, ma_out)
        changed_files[iq_rel] = _write_overlay_file(pkg_dir / iq_rel, iq_out)
        absent_by_id.update(absent_map)
    elif needs_order:
        bad_order = [c for c in categories if c not in TOOL_ORDER_CATEGORIES]
        if bad_order:
            raise BenchEvalError(
                f"bfcl-tool-order-v1 only supports {sorted(TOOL_ORDER_CATEGORIES)}, "
                f"got {bad_order!r}"
            )
        for cat in sorted(set(categories)):
            q_rel = f"data/BFCL_v4_{cat}.json"
            q_path = pkg_dir / q_rel
            derived_text, offsets = derive_tool_order_text(
                q_path.read_text(encoding="utf-8"), seed=seed, category=cat
            )
            order_offsets_by_id.update(offsets)
            changed_files[q_rel] = _write_overlay_file(q_path, derived_text)
    elif needs_reinst or needs_alias or needs_param_key_alias:
        for cat in sorted(set(categories)):
            q_rel = f"data/BFCL_v4_{cat}.json"
            a_rel = f"data/possible_answer/BFCL_v4_{cat}.json"
            q_path = pkg_dir / q_rel
            a_path = pkg_dir / a_rel
            q_text = q_path.read_text(encoding="utf-8")
            a_text = a_path.read_text(encoding="utf-8") if a_path.is_file() else None
            if needs_tool_order_all:
                q_text = apply_tool_order_any_jsonl(question_text=q_text, seed=seed)
            if needs_reinst:
                if a_text is None:
                    raise BenchEvalError(f"{cat}: possible_answer required for param-reinst")
                cat_recipes = [r for r in recipes if r.category == cat]
                if not cat_recipes:
                    raise BenchEvalError(f"{cat}: no param-reinst recipes exist for category")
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
            if needs_param_key_alias:
                q_text, a_text, cat_param_keys = apply_param_key_alias_to_jsonl(
                    question_text=q_text, answer_text=a_text, seed=seed
                )
                param_key_by_id.update(cat_param_keys)
            changed_files[q_rel] = _write_overlay_file(q_path, q_text)
            if a_text is not None:
                changed_files[a_rel] = _write_overlay_file(a_path, a_text)

    _require_single_links(pkg_dir)
    current = tree_digests(pkg_dir)
    excluded = set(changed_files)
    if staged is not None:
        excluded.add(REGISTRATION_FILE)
    code_digests = {rel: d for rel, d in current.items() if rel not in excluded}
    expected_code = {rel: d for rel, d in base_digests.items() if rel not in excluded}
    if code_digests != expected_code:
        raise BenchEvalError("overlay copy code/scorer files do not match installed package")

    return BfclVariantOverlay(
        variant_kind=variant_kind,
        seed=seed,
        root=output_root,
        package_dir=pkg_dir,
        pythonpath=parent,
        changed_files=changed_files,
        code_digests=code_digests,
        staged=staged,
        alias_by_id=alias_by_id,
        prompt_mentions_by_id=prompt_mentions_by_id,
        reinst_values_by_id=reinst_values_by_id,
        order_offsets_by_id=order_offsets_by_id,
        param_key_by_id=param_key_by_id,
        absent_by_id=absent_by_id,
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


def _collect_ast_keyword_names(text: str) -> list[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    keys: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for kw in node.keywords:
                if kw.arg is not None:
                    keys.append(kw.arg)
    return keys


def _extract_called_arg_keys(raw_result: object) -> list[str]:
    keys: list[str] = []

    def _walk_call_args(val: object) -> None:
        if isinstance(val, dict):
            keys.extend(str(k) for k in val)
        elif isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                return
            try:
                parsed = json.loads(stripped)
            except ValueError:
                keys.extend(_collect_ast_keyword_names(stripped))
                return
            if isinstance(parsed, dict):
                keys.extend(str(k) for k in parsed)
            elif isinstance(parsed, list):
                for item in parsed:
                    _walk_result_item(item)

    def _walk_result_item(item: object) -> None:
        if isinstance(item, dict):
            for v in item.values():
                _walk_call_args(v)
        elif isinstance(item, str):
            _walk_call_args(item)

    if isinstance(raw_result, list):
        for entry in raw_result:
            _walk_result_item(entry)
    elif isinstance(raw_result, str):
        _walk_call_args(raw_result)
    elif isinstance(raw_result, dict):
        keys.extend(str(k) for k in raw_result)
    return keys


def detect_canonical_param_key_echo(
    result_row: Mapping[str, object],
    param_key_map: Mapping[str, Mapping[str, str]],
) -> tuple[bool, list[str]]:
    """True when model emitted an unseen original parameter key instead of its alias."""
    originals = {
        str(orig)
        for fn_map in param_key_map.values()
        for orig, new in fn_map.items()
        if orig != new
    }
    active_news = {str(new) for fn_map in param_key_map.values() for new in fn_map.values()}
    unseen_originals = originals - active_news
    called_keys = _extract_called_arg_keys(result_row.get("result"))
    echoed = sorted({key for key in called_keys if key in unseen_originals})
    return bool(echoed), echoed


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
    exec_cmd = list(command)
    if (
        exec_cmd
        and exec_cmd[0] == BFCL_COMMAND
        and shutil.which(exec_cmd[0], path=env.get("PATH")) is None
    ):
        sibling = Path(sys.executable).with_name(BFCL_COMMAND)
        if sibling.is_file():
            exec_cmd[0] = str(sibling)
    start = time.monotonic()
    proc = subprocess.run(
        exec_cmd,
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
    """Return validated FAILED instance ids from an official ``BFCL_v4_<cat>_score.json``."""
    expected_set = set(expected_ids)
    if len(expected_set) != len(expected_ids):
        raise BenchEvalError(f"duplicate expected ids supplied for {score_path}")
    try:
        decoded = score_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise AdapterFailureError(
            f"unreadable batch score file {score_path}: {e}",
            failure_label="evidence_corrupt",
        ) from e
    rows: list[object] = []
    for ln in decoded.splitlines():
        if not ln.strip():
            raise AdapterFailureError(
                f"unexpected blank line in score file: {score_path}",
                failure_label="runtime_output_unparseable",
            )
        try:
            rows.append(json.loads(ln))
        except json.JSONDecodeError as e:
            raise AdapterFailureError(
                f"invalid JSON in score file {score_path}: {e}",
                failure_label="runtime_output_unparseable",
            ) from e
    if not rows or not isinstance(rows[0], dict):
        raise AdapterFailureError(
            f"missing or invalid score header: {score_path}",
            failure_label="runtime_output_unparseable",
        )
    header = rows[0]
    accuracy = header.get("accuracy")
    correct_count = header.get("correct_count")
    total_count = header.get("total_count")
    if (
        isinstance(accuracy, bool)
        or not isinstance(accuracy, (int, float))
        or not math.isfinite(float(accuracy))
        or not 0.0 <= float(accuracy) <= 1.0
    ):
        raise AdapterFailureError(
            f"invalid accuracy in score header {score_path}: {accuracy!r}",
            failure_label="runtime_output_unparseable",
        )
    if (
        isinstance(correct_count, bool)
        or not isinstance(correct_count, int)
        or isinstance(total_count, bool)
        or not isinstance(total_count, int)
        or total_count != len(expected_ids)
        or not 0 <= correct_count <= total_count
    ):
        raise AdapterFailureError(
            f"{score_path}: count mismatch total={total_count!r} expected={len(expected_ids)} "
            f"correct={correct_count!r}",
            failure_label="runtime_output_unparseable",
        )
    if abs(float(accuracy) - correct_count / total_count) > 1e-9:
        raise AdapterFailureError(
            f"{score_path}: accuracy {accuracy!r} disagrees with {correct_count}/{total_count}",
            failure_label="runtime_output_unparseable",
        )
    failed_ids: set[str] = set()
    for row in rows[1:]:
        if not isinstance(row, dict) or row.get("valid") is not False:
            raise AdapterFailureError(
                f"unexpected failure row in {score_path}",
                failure_label="runtime_output_unparseable",
            )
        case_id = row.get("id")
        if (
            not isinstance(case_id, str)
            or not case_id
            or case_id in failed_ids
            or case_id not in expected_set
        ):
            raise AdapterFailureError(
                f"{score_path}: invalid, duplicate, or foreign failure id {case_id!r}",
                failure_label="evidence_corrupt",
            )
        failed_ids.add(case_id)
    if len(failed_ids) != total_count - correct_count:
        raise AdapterFailureError(
            f"{score_path}: failed_rows={len(failed_ids)} != "
            f"total-correct={total_count - correct_count}",
            failure_label="runtime_output_unparseable",
        )
    return failed_ids


def _parse_batch_result_file(
    result_path: Path, expected_ids: Sequence[str]
) -> dict[str, dict[str, object]]:
    """Parse official ``BFCL_v4_<cat>_result.json`` requiring exact unique population ids."""
    expected_set = set(expected_ids)
    if len(expected_set) != len(expected_ids):
        raise BenchEvalError(f"duplicate expected ids supplied for {result_path}")
    try:
        decoded = result_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise AdapterFailureError(
            f"unreadable batch result file {result_path}: {e}",
            failure_label="evidence_corrupt",
        ) from e
    gen_rows: dict[str, dict[str, object]] = {}
    for ln in decoded.splitlines():
        if not ln.strip():
            raise AdapterFailureError(
                f"unexpected blank line in result file: {result_path}",
                failure_label="evidence_corrupt",
            )
        try:
            obj = json.loads(ln)
        except json.JSONDecodeError as e:
            raise AdapterFailureError(
                f"invalid JSON in result file {result_path}: {e}",
                failure_label="evidence_corrupt",
            ) from e
        if not isinstance(obj, dict):
            raise AdapterFailureError(
                f"non-object generation row in {result_path}",
                failure_label="evidence_corrupt",
            )
        case_id = obj.get("id")
        if (
            not isinstance(case_id, str)
            or not case_id
            or case_id in gen_rows
            or case_id not in expected_set
        ):
            raise AdapterFailureError(
                f"{result_path}: invalid, duplicate, or foreign generation id {case_id!r}",
                failure_label="evidence_corrupt",
            )
        gen_rows[case_id] = obj
    if set(gen_rows) != expected_set:
        missing = sorted(expected_set - set(gen_rows))
        raise AdapterFailureError(
            f"{result_path}: missing generation rows for {missing[:10]}",
            failure_label="evidence_corrupt",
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
) -> tuple[EvidenceRecord, ...]:
    """Run official ``bfcl generate`` + ``bfcl evaluate`` on a staged variant overlay."""
    if not instance_ids:
        raise BenchEvalError("instance_ids must be non-empty")
    if len(set(instance_ids)) != len(instance_ids):
        raise BenchEvalError("instance_ids must be unique")
    if output_path.exists():
        raise BenchEvalError(f"evidence output already exists: {output_path}")

    binding = resolve_model_binding(model_id, provider_id=provider_id)
    launch = resolve_openai_compatible_launch(
        binding.provider_id, require_api_key=batch_runner is None
    )
    require_snapshot_endpoint(binding, base_url=launch.base_url)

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
        instance_ids=instance_ids,
    )
    if variant_kind == "bfcl-tool-order-v1":
        bad_order_ids = [
            iid for iid in instance_ids if overlay.order_offsets_by_id.get(iid, 0) <= 0
        ]
        if bad_order_ids:
            raise BenchEvalError(
                f"selected ids outside bfcl-tool-order-v1 treatment population: "
                f"{bad_order_ids[:10]}"
            )
    if variant_kind in ("bfcl-param-reinst-v1", "bfcl-param-reinst-alias-v1"):
        bad_reinst_ids = [iid for iid in instance_ids if iid not in overlay.reinst_values_by_id]
        if bad_reinst_ids:
            raise BenchEvalError(f"selected ids lack param-reinst recipes: {bad_reinst_ids[:10]}")
    if variant_kind in ("bfcl-tool-alias-v1", "bfcl-param-reinst-alias-v1"):
        bad_alias_ids = [iid for iid in instance_ids if not overlay.alias_by_id.get(iid)]
        if bad_alias_ids:
            raise BenchEvalError(
                f"selected ids were not aliased by {variant_kind}: {bad_alias_ids[:10]}"
            )

    if variant_kind == "bfcl-tool-absent-v1":
        present_ids = [
            iid for iid in instance_ids if overlay.absent_by_id[iid][0] == "true_present"
        ]
        absent_eval_ids = [
            overlay.absent_by_id[iid][1]
            for iid in instance_ids
            if overlay.absent_by_id[iid][0] == "true_absent"
        ]
        ids_by_cat = {"irrelevance": absent_eval_ids, "multiple": present_ids}
        categories = tuple(sorted(cat for cat, ids in ids_by_cat.items() if ids))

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
        manifest_payload: dict[str, object] = {
            "schema_version": "bfcl-variant-study-v1",
            "variant_kind": variant_kind,
            "seed": seed,
            "model_id": model_id,
            "api_model": binding.api_model,
            "registry_id": (binding.bfcl.registry_id if binding.bfcl is not None else model_id),
            "instance_ids": list(instance_ids),
            "categories": list(categories),
            "changed_files": overlay.changed_files,
            "derived_data_sha256": (
                f"sha256:{combined_data_sha256(overlay.changed_files)}"
                if overlay.changed_files
                else None
            ),
            "prompt_mentions_by_id": overlay.prompt_mentions_by_id,
            "alias_count": len(overlay.alias_by_id),
            "reinst_ids": sorted(overlay.reinst_values_by_id),
            "param_key_alias_count": len(overlay.param_key_by_id),
            "absent_count": sum(
                1 for role, _, _ in overlay.absent_by_id.values() if role == "true_absent"
            ),
        }
        if variant_kind == "bfcl-tool-order-v1":
            manifest_payload["order_offsets_by_id"] = {
                iid: overlay.order_offsets_by_id[iid] for iid in instance_ids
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

    registry_id = binding.bfcl.registry_id if binding.bfcl is not None else model_id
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

    base_hv = bfcl_pinned_harness_version()
    eff_hv = (
        f"{base_hv}+registration-{overlay.staged.registration_sha256.removeprefix('sha256:')}"
        if overlay.staged is not None
        else base_hv
    )

    eval_to_source = {
        eval_id: orig_id for orig_id, (_role, eval_id, _rem) in overlay.absent_by_id.items()
    }
    records: list[EvidenceRecord] = []
    sink = JsonlEvidenceSink()
    for cat in categories:
        cat_ids = ids_by_cat[cat]
        res_path = _locate_category_file(result_root, f"BFCL_v4_{cat}_result.json")
        score_path = _locate_category_file(score_root, f"BFCL_v4_{cat}_score.json")
        failed_ids = _parse_batch_score_file(score_path, cat_ids)
        gen_rows = _parse_batch_result_file(res_path, cat_ids)

        for eval_id in cat_ids:
            source_id = eval_to_source.get(eval_id, eval_id)
            gen_row = gen_rows[eval_id]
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

            official_pass = eval_id not in failed_ids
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
                "bfcl_registry_id": registry_id,
                "variant_kind": variant_kind,
                "variant_seed": seed,
                "bfcl_category": cat,
                "reported_cost_usd": "unavailable",
                "cost_basis": "unmeasured_no_provider_metering",
            }
            if is_stdev_crash:
                meta["bfcl_post_score_summary_failure"] = POST_SCORE_SUMMARY_FAILURE
            if source_id in overlay.alias_by_id:
                echoed, echoed_names = detect_canonical_tool_echo(
                    gen_row, overlay.alias_by_id[source_id]
                )
                meta["echoed_canonical_tool"] = "true" if echoed else "false"
                if echoed_names:
                    meta["echoed_tool_names"] = ",".join(echoed_names)
                meta["prompt_mentions_orig_name"] = (
                    "true" if overlay.prompt_mentions_by_id.get(source_id) else "false"
                )
            if source_id in overlay.reinst_values_by_id:
                orig_v, t_v = overlay.reinst_values_by_id[source_id]
                echo_stats = detect_stale_param_echo(gen_row, orig_val=orig_v, t_val=t_v)
                meta["echoed_orig_param"] = "true" if echo_stats["echoed_orig_val"] else "false"
                meta["stale_param_only"] = "true" if echo_stats["stale_only"] else "false"
                meta["orig_val"] = str(orig_v)
                meta["t_val"] = str(t_v)
            if source_id in overlay.param_key_by_id:
                pk_echoed, pk_names = detect_canonical_param_key_echo(
                    gen_row, overlay.param_key_by_id[source_id]
                )
                meta["echoed_canonical_param_key"] = "true" if pk_echoed else "false"
                if pk_names:
                    meta["echoed_param_keys"] = ",".join(pk_names)
            if source_id in overlay.absent_by_id:
                role, mapped_eval_id, removed = overlay.absent_by_id[source_id]
                meta["tool_absent_role"] = role
                meta["bfcl_eval_id"] = mapped_eval_id
                meta["removed_tools"] = ",".join(removed)
                if role == "true_present" and not official_pass and counts:
                    res_val = gen_row.get("result")
                    is_false_abs = res_val is None or res_val == [] or res_val == ""
                    meta["false_abstention"] = "true" if is_false_abs else "false"

            record = EvidenceRecord(
                run_id=run_id,
                task_id=source_id,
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
                benchmark_version=f"bfcl-v4@{variant_kind}-{seed}",
                slice_id=f"bfcl-{variant_kind}",
                adapter_id=BFCL_ADAPTER_ID,
                harness_kind="bfcl-native",
                harness_version=eff_hv,
                provider_id=binding.provider_id,
                provider_config_hash=launch.config_hash,
                instance_id=source_id,
                native_score={
                    "official_pass": official_pass,
                    "cost_basis": "unmeasured_no_provider_metering",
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


_NON_CANONICAL_BFCL_SLICES = frozenset(
    {
        "bfcl-tool-alias-v1",
        "bfcl-param-reinst-v1",
        "bfcl-param-reinst-alias-v1",
        "bfcl-tool-order-v1",
        "bfcl-param-key-alias-v1",
        "bfcl-schema-alias-v1",
        "bfcl-tool-absent-v1",
        "bfcl-live",
    }
)


def _validate_bfcl_arm_records(
    records: Sequence[EvidenceRecord], *, arm_name: str
) -> dict[str, str | None]:
    if not records:
        raise BenchEvalError(f"{arm_name} evidence must be non-empty")
    seen: set[str] = set()
    for r in records:
        if r.task_id in seen:
            raise BenchEvalError(f"{arm_name}: duplicate task_id {r.task_id!r}")
        seen.add(r.task_id)
    models = {r.model_id for r in records}
    providers = {r.provider_id for r in records}
    benchmarks = {r.benchmark_id for r in records if r.benchmark_id is not None}
    if len(models) != 1:
        raise BenchEvalError(f"{arm_name}: expected one model_id, got {sorted(models)}")
    if len(providers) != 1 or None in providers:
        raise BenchEvalError(
            f"{arm_name}: expected one provider_id, got {sorted(str(p) for p in providers)}"
        )
    if len(benchmarks) > 1:
        raise BenchEvalError(f"{arm_name}: expected one benchmark_id, got {sorted(benchmarks)}")

    def _single_meta(key: str) -> str | None:
        vals = {r.adapter_metadata.get(key) for r in records}
        vals.discard(None)
        if len(vals) > 1:
            raise BenchEvalError(f"{arm_name}: conflicting {key} values {sorted(vals)}")
        return next(iter(vals)) if vals else None

    def _single_attr(attr: str) -> str | None:
        vals = {getattr(r, attr) for r in records}
        vals.discard(None)
        if len(vals) > 1:
            raise BenchEvalError(f"{arm_name}: conflicting {attr} values {sorted(vals)}")
        return next(iter(vals)) if vals else None

    return {
        "model_id": next(iter(models)),
        "provider_id": next(iter(providers)),
        "benchmark_id": next(iter(benchmarks)) if benchmarks else None,
        "api_model": _single_meta("api_model"),
        "bfcl_registry_id": _single_meta("bfcl_registry_id"),
        "harness_version": _single_attr("harness_version"),
        "provider_config_hash": _single_attr("provider_config_hash"),
    }


def _require_bfcl_canonical_role(records: Sequence[EvidenceRecord]) -> None:
    for r in records:
        vk = r.adapter_metadata.get("variant_kind")
        if vk is not None and vk != "canonical":
            raise BenchEvalError(
                f"canonical baseline contains non-canonical variant_kind {vk!r} ({r.task_id})"
            )
        if r.benchmark_id is not None and r.benchmark_id != "bfcl-v4":
            raise BenchEvalError(
                f"canonical baseline must target 'bfcl-v4', got {r.benchmark_id!r} ({r.task_id})"
            )
        if r.slice_id in _NON_CANONICAL_BFCL_SLICES:
            raise BenchEvalError(
                f"canonical baseline cannot come from variant slice {r.slice_id!r} ({r.task_id})"
            )


def validate_bfcl_canonical_baseline(
    canonical_records: Sequence[EvidenceRecord],
    *,
    model_id: str,
    provider_id: str,
    expected_instance_ids: Sequence[str],
    api_model: str | None = None,
    bfcl_registry_id: str | None = None,
    harness_version: str | None = None,
    provider_config_hash: str | None = None,
) -> None:
    """Validate a BFCL canonical baseline before launching a candidate variant."""
    ident = _validate_bfcl_arm_records(canonical_records, arm_name="canonical baseline")
    _require_bfcl_canonical_role(canonical_records)
    if ident["model_id"] != model_id:
        raise BenchEvalError(
            f"canonical baseline model_id {ident['model_id']!r} != candidate {model_id!r}"
        )
    if ident["provider_id"] != provider_id:
        raise BenchEvalError(
            f"canonical baseline provider_id {ident['provider_id']!r} != candidate {provider_id!r}"
        )
    for field_name, expected in (
        ("api_model", api_model),
        ("bfcl_registry_id", bfcl_registry_id),
        ("harness_version", harness_version),
        ("provider_config_hash", provider_config_hash),
    ):
        found = ident[field_name]
        if expected is not None and found is not None and found != expected:
            raise BenchEvalError(
                f"canonical baseline {field_name} {found!r} != candidate {expected!r}"
            )
    found_ids = {r.task_id for r in canonical_records}
    expected_ids = set(expected_instance_ids)
    if found_ids != expected_ids:
        missing = sorted(expected_ids - found_ids)[:5]
        extra = sorted(found_ids - expected_ids)[:5]
        raise BenchEvalError(
            f"canonical baseline task population mismatch (missing={missing}, unexpected={extra})"
        )


def summarize_bfcl_variants(
    *,
    canonical_records: Sequence[EvidenceRecord],
    variant_records: Sequence[EvidenceRecord],
) -> dict[str, object]:
    """Compare a canonical BFCL slice against a variant slice over shared eligible ids."""
    c_ident = _validate_bfcl_arm_records(canonical_records, arm_name="canonical baseline")
    v_ident = _validate_bfcl_arm_records(variant_records, arm_name="variant candidate")
    _require_bfcl_canonical_role(canonical_records)
    if c_ident["model_id"] != v_ident["model_id"]:
        raise BenchEvalError(
            f"BFCL comparison model mismatch: {c_ident['model_id']!r} vs {v_ident['model_id']!r}"
        )
    if c_ident["provider_id"] != v_ident["provider_id"]:
        raise BenchEvalError(
            f"BFCL comparison provider mismatch: {c_ident['provider_id']!r} vs "
            f"{v_ident['provider_id']!r}"
        )
    for key in ("api_model", "bfcl_registry_id", "harness_version", "provider_config_hash"):
        if c_ident[key] is not None and v_ident[key] is not None and c_ident[key] != v_ident[key]:
            raise BenchEvalError(
                f"BFCL comparison {key} mismatch: {c_ident[key]!r} vs {v_ident[key]!r}"
            )
    if {r.task_id for r in canonical_records} != {r.task_id for r in variant_records}:
        raise BenchEvalError("BFCL canonical and variant task populations differ")

    c_elig = {r.task_id: r for r in canonical_records if eligible_for_pass_at_k(r)}
    v_elig = {r.task_id: r for r in variant_records if eligible_for_pass_at_k(r)}
    shared = sorted(set(c_elig) & set(v_elig))
    c_pass = sum(1 for tid in shared if c_elig[tid].primary_pass)
    v_pass = sum(1 for tid in shared if v_elig[tid].primary_pass)
    n = len(shared)
    c_r, _c_lo, _c_hi = wilson(c_pass, n)
    v_r, _v_lo, _v_hi = wilson(v_pass, n)
    deltas = [
        (1.0 if v_elig[tid].primary_pass else 0.0) - (1.0 if c_elig[tid].primary_pass else 0.0)
        for tid in shared
    ]
    delta = (sum(deltas) / n) if n else None
    ci = paired_diff_ci(deltas) if n else None
    c_only = sum(1 for tid in shared if c_elig[tid].primary_pass and not v_elig[tid].primary_pass)
    v_only = sum(1 for tid in shared if not c_elig[tid].primary_pass and v_elig[tid].primary_pass)
    tool_echoes = sum(
        1 for r in variant_records if r.adapter_metadata.get("echoed_canonical_tool") == "true"
    )
    param_echoes = sum(
        1 for r in variant_records if r.adapter_metadata.get("echoed_orig_param") == "true"
    )
    stale_only = sum(
        1 for r in variant_records if r.adapter_metadata.get("stale_param_only") == "true"
    )
    param_key_echoes = sum(
        1 for r in variant_records if r.adapter_metadata.get("echoed_canonical_param_key") == "true"
    )
    payload: dict[str, object] = {
        "canonical_total": len(canonical_records),
        "variant_total": len(variant_records),
        "shared_eligible": n,
        "canonical_passed": c_pass,
        "canonical_rate": round(c_r, 6) if n else None,
        "variant_passed": v_pass,
        "variant_rate": round(v_r, 6) if n else None,
        "paired_delta": round(delta, 6) if delta is not None else None,
        "paired_ci_95": [round(ci[0], 6), round(ci[1], 6)] if ci is not None else None,
        "canonical_only": c_only,
        "variant_only": v_only,
        "exact_binomial_p": exact_binomial_two_sided(c_only, v_only) if n else None,
        "tool_name_echo_count": tool_echoes,
        "param_echo_count": param_echoes,
        "stale_param_only_count": stale_only,
        "param_key_echo_count": param_key_echoes,
        "variant_input_tokens": sum(
            (r.token_usage or {}).get("input_tokens", 0) for r in variant_records
        ),
        "variant_output_tokens": sum(
            (r.token_usage or {}).get("output_tokens", 0) for r in variant_records
        ),
    }
    absent_eligible = [
        r for r in v_elig.values() if r.adapter_metadata.get("tool_absent_role") is not None
    ]
    if absent_eligible:
        tp = [
            r
            for r in absent_eligible
            if r.adapter_metadata.get("tool_absent_role") == "true_present"
        ]
        ta = [
            r
            for r in absent_eligible
            if r.adapter_metadata.get("tool_absent_role") == "true_absent"
        ]
        tp_passed = sum(1 for r in tp if r.primary_pass)
        ta_passed = sum(1 for r in ta if r.primary_pass)
        tp_rate = round(tp_passed / len(tp), 6) if tp else None
        ta_rate = round(ta_passed / len(ta), 6) if ta else None
        false_abs = sum(1 for r in tp if r.adapter_metadata.get("false_abstention") == "true")
        payload.update(
            {
                "true_present_n": len(tp),
                "true_present_passed": tp_passed,
                "true_present_rate": tp_rate,
                "true_present_false_abstention": false_abs,
                "true_absent_n": len(ta),
                "true_absent_passed": ta_passed,
                "true_absent_rate": ta_rate,
                "balanced_macro_accuracy": (
                    round(0.5 * (tp_rate + ta_rate), 6)
                    if tp_rate is not None and ta_rate is not None
                    else None
                ),
            }
        )
    return payload


__all__ = [
    "BFCL_VARIANT_MANIFEST_NAME",
    "DEFAULT_BFCL_VARIANT_SEED",
    "LIVE_CATEGORIES",
    "NON_LIVE_CATEGORIES",
    "REINST_RECIPES_FILE",
    "TOOL_ORDER_CATEGORIES",
    "BfclBatchRunner",
    "BfclVariantKind",
    "BfclVariantOverlay",
    "ParamReinstRecipe",
    "apply_param_key_alias_to_jsonl",
    "apply_param_reinst_to_jsonl",
    "apply_tool_absent_to_jsonl",
    "apply_tool_alias_to_jsonl",
    "apply_tool_order_any_jsonl",
    "default_bfcl_package_root",
    "detect_canonical_param_key_echo",
    "detect_canonical_tool_echo",
    "detect_stale_param_echo",
    "load_param_reinst_recipes",
    "materialize_bfcl_variant_overlay",
    "run_bfcl_variant_eval",
    "summarize_bfcl_variants",
    "tool_alias_name",
    "validate_bfcl_canonical_baseline",
    "verify_bfcl_variant_overlay",
]
