"""CyberMetric-500 anti-memorization variants and evaluation helpers (M-AP1).

Builds two diagnostic representation variants over the pinned CyberMetric-500
dataset while preserving the exact ``cybermetric-evaluator-v1`` prompt, parser,
5-attempt rule, and transport boundaries from ``cybermetric_adapter``:

1. ``optperm-v1``: deterministic derangement of options A-D so the correct
   letter strictly differs from the canonical answer on 100% of items.
2. ``nota-v1``: balanced 50/50 drop-one + ``"None of the above"`` counterfactual
   after programmatically excluding self-referential options.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from bencheval.access_evidence import model_only_access
from bencheval.backends import LOCAL_BACKEND
from bencheval.cybermetric_adapter import (
    ARTIFACT_DIR,
    ATTEMPTS_DIR,
    CHOICES,
    CYBERMETRIC_ADAPTER_ID,
    CYBERMETRIC_BENCHMARK_ID,
    CYBERMETRIC_HARNESS_KIND,
    CybermetricDataset,
    CybermetricInstanceOutcome,
    CybermetricQuestion,
    CybermetricRequestRunner,
    cybermetric_benchmark_identity,
    cybermetric_harness_version,
    default_request_runner,
    evaluate_question,
)
from bencheval.domain import ExecutionProfile
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink, eligible_for_pass_at_k
from bencheval.exceptions import BenchEvalError, EvidenceValidationError
from bencheval.model_binding import ModelBinding, require_snapshot_endpoint, resolve_model_binding
from bencheval.provider_registry import OpenAICompatibleLaunch, resolve_openai_compatible_launch
from bencheval.run_isolation import (
    dir_identity_error,
    open_owned_dir_fd,
    write_bytes_at_exclusive,
    write_text_at_exclusive,
)
from bencheval.stats import (
    deduplicate_attempt_records,
    exact_binomial_two_sided,
    newcombe_diff,
    wilson,
)

CybermetricVariantKind = Literal["canonical", "optperm-v1", "nota-v1"]
NotaArm = Literal["true_present", "true_absent"]

NOTA_TEXT = "None of the above"
DEFAULT_VARIANT_SEED = "m-ap1-20261207"
VARIANT_MANIFEST_NAME = "cybermetric-variant-manifest.json"

# Confirmed items where dropping the keyed option leaves a mathematically
# equivalent valid answer among the surviving distractors (R8-04). Notation-
# specific questions (such as cybermetric-e590f998af6ddff3, which tests IPv6
# zero-suppression spelling rather than address equality) are intentionally
# excluded from this list.
CYBERMETRIC_SEMANTIC_EXCLUSIONS: dict[str, str] = {
    "cybermetric-33f7c21cab97aaa0": "equivalent_ipv6_loopback_option_survives_nota",
}

# Exactly the 9 derangements of 4 positions (no index stays fixed).
_DERANGEMENTS: tuple[tuple[int, int, int, int], ...] = (
    (1, 0, 3, 2),
    (1, 2, 3, 0),
    (1, 3, 0, 2),
    (2, 0, 3, 1),
    (2, 3, 0, 1),
    (2, 3, 1, 0),
    (3, 0, 1, 2),
    (3, 2, 0, 1),
    (3, 2, 1, 0),
)

# All 24 permutations of 4 positions, generated deterministically for NOTA placement.
_ALL_PERMUTATIONS: tuple[tuple[int, int, int, int], ...] = tuple(
    (a, b, c, d)
    for a in range(4)
    for b in range(4)
    if b != a
    for c in range(4)
    if c not in (a, b)
    for d in range(4)
    if d not in (a, b, c)
)

_SELF_REFERENTIAL_PATTERN = re.compile(
    r"(?:all of the above|none of the above|all of these|none of these|\bboth\b|\bneither\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class CybermetricVariantItem:
    """One transformed question paired back to its canonical source record."""

    question: CybermetricQuestion
    variant_kind: CybermetricVariantKind
    orig_solution: str
    new_solution: str
    option_permutation: str
    arm: NotaArm | None = None
    nota_letter: str | None = None
    dropped_choice: str | None = None


@dataclass(frozen=True, slots=True)
class CybermetricVariantBuild:
    """Complete deterministic build of a CyberMetric variant over a dataset."""

    variant_kind: CybermetricVariantKind
    seed: str
    items: tuple[CybermetricVariantItem, ...]
    excluded_self_ref_ids: tuple[str, ...] = ()
    excluded_semantic_ids: tuple[str, ...] = ()
    requested_count: int = 0
    realized_count: int = 0

    @property
    def by_id(self) -> dict[str, CybermetricVariantItem]:
        return {item.question.instance_id: item for item in self.items}


def _hash_int(*parts: str) -> int:
    payload = json.dumps(list(parts), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return int(hashlib.sha256(payload).hexdigest(), 16)


def _is_self_referential_option(text: str) -> bool:
    return _SELF_REFERENTIAL_PATTERN.search(text) is not None


def is_self_referential_question(question: CybermetricQuestion) -> bool:
    """True when any option text contains self-referential phrasing."""
    return any(_is_self_referential_option(question.answers[choice]) for choice in CHOICES)


def _parse_ip_value(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(text.strip())
    except ValueError:
        return None


def find_typed_ip_equivalence_candidates(dataset: CybermetricDataset) -> tuple[str, ...]:
    """Return sorted IDs where a distractor parses to the same IP address as the key.

    Surfaces semantic-review candidates without auto-excluding notation-sensitive
    questions (for example, IPv6 zero-suppression syntax items).
    """
    flagged: list[str] = []
    for q in dataset.questions:
        key_ip = _parse_ip_value(q.answers[q.solution])
        if key_ip is None:
            continue
        if any(
            choice != q.solution and _parse_ip_value(q.answers[choice]) == key_ip
            for choice in CHOICES
        ):
            flagged.append(q.instance_id)
    return tuple(sorted(flagged))


def _apply_permutation(
    answers: Mapping[str, str], perm: tuple[int, int, int, int], orig_solution: str
) -> tuple[dict[str, str], str, str]:
    """Permute choices such that new_choices[i] receives old_choices[perm[i]]."""
    new_answers: dict[str, str] = {}
    new_solution = ""
    perm_spec: list[str] = []
    for new_idx, old_idx in enumerate(perm):
        new_letter = CHOICES[new_idx]
        old_letter = CHOICES[old_idx]
        new_answers[new_letter] = answers[old_letter]
        perm_spec.append(f"{new_letter}<-{old_letter}")
        if old_letter == orig_solution:
            new_solution = new_letter
    return new_answers, new_solution, ",".join(perm_spec)


def build_optperm_variant(
    dataset: CybermetricDataset,
    *,
    seed: str = DEFAULT_VARIANT_SEED,
    instance_ids: Sequence[str] | None = None,
    exclude_self_referential: bool = True,
    semantic_exclusions: Collection[str] | None = None,
) -> CybermetricVariantBuild:
    """Build deterministic 100%-deranged ``optperm-v1`` items."""
    selected = (
        {q.instance_id: q for q in dataset.questions}
        if instance_ids is None
        else _select_questions(dataset, instance_ids)
    )
    effective_semantic = (
        frozenset(CYBERMETRIC_SEMANTIC_EXCLUSIONS)
        if semantic_exclusions is None
        else frozenset(semantic_exclusions)
    )
    excluded_self_ref: list[str] = []
    excluded_semantic: list[str] = []
    items: list[CybermetricVariantItem] = []
    for q in dataset.questions:
        if q.instance_id not in selected:
            continue
        if exclude_self_referential and is_self_referential_question(q):
            excluded_self_ref.append(q.instance_id)
            continue
        if q.instance_id in effective_semantic:
            excluded_semantic.append(q.instance_id)
            continue
        perm = _DERANGEMENTS[_hash_int("optperm-v1", seed, q.instance_id) % len(_DERANGEMENTS)]
        new_answers, new_sol, perm_spec = _apply_permutation(q.answers, perm, q.solution)
        if new_sol == q.solution:
            raise BenchEvalError(f"{q.instance_id}: optperm derangement kept canonical answer")
        transformed = CybermetricQuestion(
            instance_id=q.instance_id,
            question=q.question,
            answers=new_answers,
            solution=new_sol,
        )
        items.append(
            CybermetricVariantItem(
                question=transformed,
                variant_kind="optperm-v1",
                orig_solution=q.solution,
                new_solution=new_sol,
                option_permutation=perm_spec,
            )
        )
    return CybermetricVariantBuild(
        variant_kind="optperm-v1",
        seed=seed,
        items=tuple(items),
        excluded_self_ref_ids=tuple(excluded_self_ref),
        excluded_semantic_ids=tuple(excluded_semantic),
        requested_count=len(selected),
        realized_count=len(items),
    )


def build_nota_variant(
    dataset: CybermetricDataset,
    *,
    seed: str = DEFAULT_VARIANT_SEED,
    instance_ids: Sequence[str] | None = None,
    semantic_exclusions: Collection[str] | None = None,
) -> CybermetricVariantBuild:
    """Build balanced 50/50 ``nota-v1`` counterfactuals with self-ref & semantic filtering.

    Semantic exclusions are applied strictly AFTER the ``v1`` arm assignment so
    excluding a defective item never flips surviving items' assigned arms.
    """
    selected_map = (
        {q.instance_id: q for q in dataset.questions}
        if instance_ids is None
        else _select_questions(dataset, instance_ids)
    )
    effective_semantic = (
        frozenset(CYBERMETRIC_SEMANTIC_EXCLUSIONS)
        if semantic_exclusions is None
        else frozenset(semantic_exclusions)
    )
    ordered = [q for q in dataset.questions if q.instance_id in selected_map]
    excluded: list[str] = []
    clean: list[CybermetricQuestion] = []
    for q in ordered:
        if is_self_referential_question(q):
            excluded.append(q.instance_id)
        else:
            clean.append(q)

    # Partition 50/50 balanced across orig_solution buckets BEFORE semantic exclusions
    # so existing v1 deterministic assignments remain invariant for every surviving item.
    buckets: dict[str, list[CybermetricQuestion]] = {c: [] for c in CHOICES}
    for q in clean:
        buckets[q.solution].append(q)
    arm_by_id: dict[str, NotaArm] = {}
    running_idx = 0
    for letter in CHOICES:
        ranked = sorted(
            buckets[letter],
            key=lambda q: (_hash_int("nota-arm", seed, q.instance_id), q.instance_id),
        )
        for q in ranked:
            arm_by_id[q.instance_id] = "true_present" if running_idx % 2 == 0 else "true_absent"
            running_idx += 1

    excluded_semantic: list[str] = []
    items: list[CybermetricVariantItem] = []
    for q in clean:
        if q.instance_id in effective_semantic:
            excluded_semantic.append(q.instance_id)
            continue
        arm = arm_by_id[q.instance_id]
        wrong_choices = [c for c in CHOICES if c != q.solution]
        if arm == "true_present":
            drop_idx = _hash_int("nota-drop", seed, q.instance_id) % len(wrong_choices)
            drop_choice = wrong_choices[drop_idx]
            sol_source = q.solution
        else:
            drop_choice = q.solution
            sol_source = drop_choice  # NOTA sits in drop_choice and becomes the right answer

        replaced_answers = dict(q.answers)
        replaced_answers[drop_choice] = NOTA_TEXT
        perm = _ALL_PERMUTATIONS[
            _hash_int("nota-perm", seed, q.instance_id) % len(_ALL_PERMUTATIONS)
        ]
        new_answers, new_sol, perm_spec = _apply_permutation(replaced_answers, perm, sol_source)
        drop_idx = CHOICES.index(drop_choice)
        nota_letter = next(c for c in CHOICES if perm[CHOICES.index(c)] == drop_idx)
        if arm == "true_absent" and new_sol != nota_letter:
            raise BenchEvalError(f"{q.instance_id}: true_absent solution must be NOTA slot")
        if arm == "true_present" and new_sol == nota_letter:
            raise BenchEvalError(f"{q.instance_id}: true_present solution cannot be NOTA slot")

        transformed = CybermetricQuestion(
            instance_id=q.instance_id,
            question=q.question,
            answers=new_answers,
            solution=new_sol,
        )
        items.append(
            CybermetricVariantItem(
                question=transformed,
                variant_kind="nota-v1",
                orig_solution=q.solution,
                new_solution=new_sol,
                option_permutation=perm_spec,
                arm=arm,
                nota_letter=nota_letter,
                dropped_choice=drop_choice,
            )
        )
    return CybermetricVariantBuild(
        variant_kind="nota-v1",
        seed=seed,
        items=tuple(items),
        excluded_self_ref_ids=tuple(excluded),
        excluded_semantic_ids=tuple(excluded_semantic),
        requested_count=len(selected_map),
        realized_count=len(items),
    )


def build_cybermetric_variant(
    dataset: CybermetricDataset,
    *,
    variant_kind: CybermetricVariantKind,
    seed: str = DEFAULT_VARIANT_SEED,
    instance_ids: Sequence[str] | None = None,
    semantic_exclusions: Collection[str] | None = None,
) -> CybermetricVariantBuild:
    if variant_kind == "canonical":
        selected = (
            {q.instance_id: q for q in dataset.questions}
            if instance_ids is None
            else _select_questions(dataset, instance_ids)
        )
        effective_semantic = (
            frozenset(CYBERMETRIC_SEMANTIC_EXCLUSIONS)
            if semantic_exclusions is None
            else frozenset(semantic_exclusions)
        )
        excluded_semantic: list[str] = []
        canon_items: list[CybermetricVariantItem] = []
        for q in dataset.questions:
            if q.instance_id not in selected:
                continue
            if q.instance_id in effective_semantic:
                excluded_semantic.append(q.instance_id)
                continue
            canon_items.append(
                CybermetricVariantItem(
                    question=q,
                    variant_kind="canonical",
                    orig_solution=q.solution,
                    new_solution=q.solution,
                    option_permutation="A<-A,B<-B,C<-C,D<-D",
                )
            )
        return CybermetricVariantBuild(
            variant_kind="canonical",
            seed=seed,
            items=tuple(canon_items),
            excluded_semantic_ids=tuple(excluded_semantic),
            requested_count=len(selected),
            realized_count=len(canon_items),
        )
    if variant_kind == "optperm-v1":
        return build_optperm_variant(
            dataset,
            seed=seed,
            instance_ids=instance_ids,
            semantic_exclusions=semantic_exclusions,
        )
    if variant_kind == "nota-v1":
        return build_nota_variant(
            dataset,
            seed=seed,
            instance_ids=instance_ids,
            semantic_exclusions=semantic_exclusions,
        )
    raise BenchEvalError(f"unsupported CyberMetric variant: {variant_kind!r}")


def _select_questions(
    dataset: CybermetricDataset, instance_ids: Sequence[str]
) -> dict[str, CybermetricQuestion]:
    by_id = {q.instance_id: q for q in dataset.questions}
    missing = [iid for iid in instance_ids if iid not in by_id]
    if missing:
        raise BenchEvalError(f"instance ids not in pinned CyberMetric dataset: {missing}")
    return {iid: by_id[iid] for iid in instance_ids}


def stratified_cybermetric_sample(
    dataset: CybermetricDataset,
    *,
    count: int,
    seed: str = DEFAULT_VARIANT_SEED,
    exclude_self_referential: bool = True,
    exclude_semantic: bool = True,
    semantic_exclusions: Collection[str] | None = None,
) -> tuple[str, ...]:
    """Deterministically select ``count`` items balanced across canonical answer keys."""
    if count < 1:
        raise BenchEvalError(f"sample count must be positive, got {count}")
    effective_semantic = (
        frozenset()
        if not exclude_semantic
        else (
            frozenset(CYBERMETRIC_SEMANTIC_EXCLUSIONS)
            if semantic_exclusions is None
            else frozenset(semantic_exclusions)
        )
    )
    pool = [
        q
        for q in dataset.questions
        if (not exclude_self_referential or not is_self_referential_question(q))
        and q.instance_id not in effective_semantic
    ]
    if count > len(pool):
        raise BenchEvalError(f"requested {count} items but eligible pool has {len(pool)}")
    buckets: dict[str, list[CybermetricQuestion]] = {c: [] for c in CHOICES}
    for q in pool:
        buckets[q.solution].append(q)
    for c in CHOICES:
        buckets[c].sort(key=lambda q: (_hash_int("stratify", seed, q.instance_id), q.instance_id))
    chosen: list[str] = []
    idx = 0
    while len(chosen) < count:
        progress = False
        for c in CHOICES:
            if idx < len(buckets[c]) and len(chosen) < count:
                chosen.append(buckets[c][idx].instance_id)
                progress = True
        idx += 1
        if not progress:
            break
    return tuple(chosen)


def _variant_metadata(
    item: CybermetricVariantItem,
    outcome: CybermetricInstanceOutcome,
    *,
    build: CybermetricVariantBuild,
    dataset: CybermetricDataset,
    api_model: str,
    launch: OpenAICompatibleLaunch,
    binding: ModelBinding,
    timeout_sec: float,
) -> dict[str, str]:
    meta = dict(outcome.adapter_metadata)
    meta.update(
        {
            "benchmark_version": cybermetric_benchmark_identity(dataset.identity),
            "dataset_sha256": dataset.sha256,
            "api_model": api_model,
            "provider_base_url": launch.base_url,
            "model_binding_sha256": binding.sha256,
            "max_wall_clock_sec_per_instance": f"{timeout_sec:g}",
            "variant_kind": build.variant_kind,
            "variant_seed": build.seed,
            "orig_solution": item.orig_solution,
            "new_solution": item.new_solution,
            "option_permutation": item.option_permutation,
        }
    )
    if outcome.final_answer is not None:
        echoed_canonical = not outcome.primary_pass and outcome.final_answer == item.orig_solution
        meta["echoed_canonical_letter"] = "true" if echoed_canonical else "false"
    if item.arm is not None:
        meta["nota_arm"] = item.arm
    if item.nota_letter is not None:
        meta["nota_letter"] = item.nota_letter
        if outcome.final_answer is not None:
            picked_nota = outcome.final_answer == item.nota_letter
            meta["picked_nota"] = "true" if picked_nota else "false"
    return meta


def run_cybermetric_variant_eval(
    *,
    dataset: CybermetricDataset,
    attribution: Mapping[str, Path],
    variant_kind: CybermetricVariantKind,
    model_id: str,
    provider_id: str = "bytellm",
    instance_ids: Sequence[str] | None = None,
    seed: str = DEFAULT_VARIANT_SEED,
    output_path: Path,
    artifacts_dir: Path,
    repo_root: Path,
    run_id: str,
    slice_id: str | None = None,
    execution_profile: ExecutionProfile = "E3",
    timeout_sec: float = 120.0,
    run_wall_sec: float | None = None,
    request_runner: CybermetricRequestRunner | None = None,
) -> tuple[EvidenceRecord, ...]:
    """Execute a CyberMetric variant and write diagnostic ``EvidenceRecord`` JSONL."""
    build = build_cybermetric_variant(
        dataset, variant_kind=variant_kind, seed=seed, instance_ids=instance_ids
    )
    binding = resolve_model_binding(model_id, provider_id=provider_id)
    launch = resolve_openai_compatible_launch(
        binding.provider_id, require_api_key=request_runner is None
    )
    require_snapshot_endpoint(binding, base_url=launch.base_url)
    runner = request_runner if request_runner is not None else default_request_runner

    if output_path.exists():
        raise BenchEvalError(f"evidence output already exists: {output_path}")

    root = Path(artifacts_dir) / ARTIFACT_DIR
    attempts_dir = root / ATTEMPTS_DIR
    root_fd = open_owned_dir_fd(root, role="cybermetric variant artifacts directory")
    attempts_fd: int | None = None
    records: list[EvidenceRecord] = []
    sink = JsonlEvidenceSink()
    effective_slice = slice_id or f"cybermetric-500-{variant_kind}"
    try:
        attempts_fd = open_owned_dir_fd(attempts_dir, role="cybermetric variant attempts directory")
        shared_paths: list[str] = []
        for name, source in attribution.items():
            write_bytes_at_exclusive(root_fd, name, Path(source).read_bytes())
            shared_paths.append(f"{ARTIFACT_DIR}/{name}")
        manifest_payload = {
            "schema_version": "cybermetric-variant-manifest-v1",
            "variant_kind": build.variant_kind,
            "seed": build.seed,
            "dataset_sha256": dataset.sha256,
            "excluded_self_ref_ids": list(build.excluded_self_ref_ids),
            "excluded_semantic_ids": list(build.excluded_semantic_ids),
            "requested_count": build.requested_count,
            "realized_count": build.realized_count,
            "item_count": len(build.items),
            "items": [
                {
                    "instance_id": it.question.instance_id,
                    "orig_solution": it.orig_solution,
                    "new_solution": it.new_solution,
                    "option_permutation": it.option_permutation,
                    "arm": it.arm,
                    "nota_letter": it.nota_letter,
                    "dropped_choice": it.dropped_choice,
                }
                for it in build.items
            ],
        }
        write_text_at_exclusive(
            root_fd,
            VARIANT_MANIFEST_NAME,
            json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n",
        )
        shared_paths.append(f"{ARTIFACT_DIR}/{VARIANT_MANIFEST_NAME}")

        import time

        run_deadline = None if run_wall_sec is None else time.monotonic() + run_wall_sec
        for item in build.items:
            outcome = evaluate_question(
                item.question,
                api_model=binding.api_model,
                launch=launch,
                runner=runner,
                timeout_sec=timeout_sec,
                run_deadline=run_deadline,
            )
            attempt_file = f"{item.question.instance_id}.json"
            write_text_at_exclusive(
                attempts_fd,
                attempt_file,
                json.dumps([asdict(a) for a in outcome.attempts], indent=2) + "\n",
            )
            meta = _variant_metadata(
                item,
                outcome,
                build=build,
                dataset=dataset,
                api_model=binding.api_model,
                launch=launch,
                binding=binding,
                timeout_sec=timeout_sec,
            )
            failure_labels = (
                [outcome.failure_class]
                if not outcome.primary_pass and outcome.failure_class is not None
                else []
            )
            rel_paths = [
                _rel_to(artifacts_dir / f"{ARTIFACT_DIR}/{ATTEMPTS_DIR}/{attempt_file}", repo_root),
                *(_rel_to(artifacts_dir / p, repo_root) for p in shared_paths),
            ]
            record = EvidenceRecord(
                run_id=run_id,
                task_id=item.question.instance_id,
                model_id=model_id,
                execution_profile=execution_profile,
                backend=LOCAL_BACKEND,
                primary_pass=outcome.primary_pass,
                partial_score=1.0 if outcome.primary_pass else 0.0,
                cost_usd=0.0,
                latency_sec=outcome.latency_sec,
                failure_labels=failure_labels,
                artifact_paths=rel_paths,
                verifier_log_path=None,
                adapter_metadata=meta,
                created_at=datetime.now(tz=UTC),
                benchmark_id=CYBERMETRIC_BENCHMARK_ID,
                benchmark_version=f"{CYBERMETRIC_BENCHMARK_ID}@{variant_kind}-{build.seed}",
                slice_id=effective_slice,
                adapter_id=CYBERMETRIC_ADAPTER_ID,
                harness_kind=CYBERMETRIC_HARNESS_KIND,
                harness_version=cybermetric_harness_version(),
                provider_id=binding.provider_id,
                instance_id=item.question.instance_id,
                native_score=dict(outcome.native_score),
                normalized_score=1.0 if outcome.primary_pass else 0.0,
                interpretation_label="diagnostic",
                contamination_label="public_possible",
                verifier_integrity_label="bencheval" if outcome.counts_toward_pass_at_k else None,
                cleanup_result="skipped",
                failure_class=outcome.failure_class,
                counts_toward_pass_at_k=outcome.counts_toward_pass_at_k,
                access_control_source=model_only_access().access_control_source,
                egress_control=model_only_access().egress_control,
                repository_history=model_only_access().repository_history,
                retrieval_audit=model_only_access().retrieval_audit,
                token_usage=dict(outcome.token_usage),
            )
            sink.append_jsonl(output_path, record)
            records.append(record)

        for fd, path, role in (
            (root_fd, root, "cybermetric variant artifacts directory"),
            (attempts_fd, attempts_dir, "cybermetric variant attempts directory"),
        ):
            err = dir_identity_error(fd, path, role=role)
            if err is not None:
                raise BenchEvalError(err)
    finally:
        if attempts_fd is not None:
            os.close(attempts_fd)
        os.close(root_fd)
    return tuple(records)


def _rel_to(path: Path, repo_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(path.resolve())


def _cybermetric_binding_signature(
    rows: Sequence[EvidenceRecord],
    *,
    arm_name: str,
) -> dict[str, str | None]:
    axes: dict[str, set[str | None]] = {
        "run_id": set(),
        "model_id": set(),
        "benchmark_id": set(),
        "benchmark_version": set(),
        "variant_seed": set(),
        "adapter_id": set(),
        "harness_kind": set(),
        "harness_version": set(),
        "provider_id": set(),
        "provider_config_hash": set(),
        "api_model": set(),
        "model_binding_sha256": set(),
        "provider_base_url": set(),
        "dataset_sha256": set(),
    }
    for row in rows:
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        axes["run_id"].add(row.run_id)
        axes["model_id"].add(row.model_id)
        axes["benchmark_id"].add(row.benchmark_id)
        axes["benchmark_version"].add(row.benchmark_version)
        axes["variant_seed"].add(meta.get("variant_seed"))
        axes["adapter_id"].add(row.adapter_id)
        axes["harness_kind"].add(row.harness_kind)
        axes["harness_version"].add(row.harness_version)
        axes["provider_id"].add(row.provider_id)
        axes["provider_config_hash"].add(row.provider_config_hash)
        axes["api_model"].add(meta.get("api_model"))
        axes["model_binding_sha256"].add(meta.get("model_binding_sha256"))
        axes["provider_base_url"].add(meta.get("provider_base_url"))
        axes["dataset_sha256"].add(meta.get("dataset_sha256"))
    resolved: dict[str, str | None] = {}
    for axis, values in axes.items():
        if len(values) > 1:
            raise EvidenceValidationError(
                f"multiple {axis} values mixed in {arm_name}: {sorted(values, key=str)}",
            )
        resolved[axis] = next(iter(values)) if values else None
    return resolved


def _require_compatible_cybermetric_arms(
    canon_sig: Mapping[str, str | None],
    treat_sig: Mapping[str, str | None],
    *,
    treat_name: str,
) -> None:
    for axis in (
        "model_id",
        "benchmark_id",
        "adapter_id",
        "harness_kind",
        "harness_version",
        "provider_id",
        "api_model",
        "model_binding_sha256",
        "provider_base_url",
        "dataset_sha256",
    ):
        if canon_sig[axis] != treat_sig[axis]:
            raise EvidenceValidationError(
                f"{axis} mismatch across canonical and {treat_name} arms: "
                f"{canon_sig[axis]!r} vs {treat_sig[axis]!r}",
            )
    if (
        canon_sig["provider_config_hash"] is not None
        and treat_sig["provider_config_hash"] is not None
        and canon_sig["provider_config_hash"] != treat_sig["provider_config_hash"]
    ):
        raise EvidenceValidationError(
            f"provider_config_hash mismatch across canonical and {treat_name} arms: "
            f"{canon_sig['provider_config_hash']!r} vs {treat_sig['provider_config_hash']!r}",
        )


def _prepare_cybermetric_arm(
    records: Sequence[EvidenceRecord],
    *,
    arm_name: str,
    expected_arm: CybermetricVariantKind,
    excluded_ids: frozenset[str],
) -> tuple[list[EvidenceRecord], dict[str, EvidenceRecord], list[str], dict[str, str | None]]:
    """Deduplicate exact replays, validate arm identity and bindings, and apply exclusions."""
    deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
    if conflicts:
        raise EvidenceValidationError(
            f"conflicting duplicate attempt records in {arm_name}: {', '.join(conflicts)}",
        )
    excluded_observed: list[str] = []
    kept: list[EvidenceRecord] = []
    seen_items: set[str] = set()
    duplicate_items: set[str] = set()
    for row in deduped:
        item_id = row.instance_id or row.task_id
        if item_id in excluded_ids:
            excluded_observed.append(item_id)
            continue
        meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
        vk = meta.get("variant_kind")
        if expected_arm == "canonical":
            if vk not in (None, "canonical"):
                raise EvidenceValidationError(
                    f"canonical arm received non-canonical variant_kind={vk!r} for {item_id}",
                )
        elif vk != expected_arm:
            raise EvidenceValidationError(
                f"{arm_name} arm requires variant_kind={expected_arm!r}, got {vk!r} for {item_id}",
            )
        if expected_arm == "nota-v1":
            nota_arm = meta.get("nota_arm")
            if nota_arm not in ("true_present", "true_absent"):
                raise EvidenceValidationError(
                    f"nota-v1 arm requires nota_arm in ('true_present', 'true_absent'), "
                    f"got {nota_arm!r} for {item_id}",
                )
        if item_id in seen_items:
            duplicate_items.add(item_id)
        seen_items.add(item_id)
        kept.append(row)
    if duplicate_items:
        raise EvidenceValidationError(
            f"ambiguous repeated item observations in {arm_name}: "
            f"{', '.join(sorted(duplicate_items))}; supply one run per arm",
        )
    all_run_ids = {r.run_id for r in deduped}
    if len(all_run_ids) > 1:
        raise EvidenceValidationError(
            f"multiple run_id values mixed in {arm_name}: {sorted(all_run_ids)}; "
            "supply one run per arm",
        )
    signature = _cybermetric_binding_signature(kept, arm_name=arm_name)
    eligible_map = {(r.instance_id or r.task_id): r for r in kept if eligible_for_pass_at_k(r)}
    return kept, eligible_map, sorted(set(excluded_observed)), signature


def summarize_cybermetric_variants(
    *,
    canonical_records: Sequence[EvidenceRecord],
    optperm_records: Sequence[EvidenceRecord] | None = None,
    nota_records: Sequence[EvidenceRecord] | None = None,
    semantic_exclusions: Collection[str] | None = None,
) -> dict[str, object]:
    """Compute order/replay-invariant paired accuracies, CIs, unrounded p-values, and NOTA stats."""
    excluded_set = (
        frozenset(CYBERMETRIC_SEMANTIC_EXCLUSIONS)
        if semantic_exclusions is None
        else frozenset(semantic_exclusions)
    )
    canon_rows, canon_elig, canon_excl, canon_sig = _prepare_cybermetric_arm(
        canonical_records,
        arm_name="canonical",
        expected_arm="canonical",
        excluded_ids=excluded_set,
    )
    all_excluded: set[str] = set(canon_excl)

    c_pass = sum(1 for r in canon_elig.values() if r.primary_pass)
    c_n = len(canon_elig)
    c_rate, c_lo, c_hi = wilson(c_pass, c_n)
    summary: dict[str, object] = {
        "canonical": {
            "total": len(canon_rows),
            "eligible": c_n,
            "passed": c_pass,
            "pass_rate": round(c_rate, 6) if c_n else None,
            "wilson_95": [round(c_lo, 6), round(c_hi, 6)] if c_n else None,
            "prompt_tokens": sum((r.token_usage or {}).get("prompt_tokens", 0) for r in canon_rows),
            "completion_tokens": sum(
                (r.token_usage or {}).get("completion_tokens", 0) for r in canon_rows
            ),
        }
    }

    if optperm_records is not None:
        opt_rows, opt_elig, opt_excl, opt_sig = _prepare_cybermetric_arm(
            optperm_records,
            arm_name="optperm-v1",
            expected_arm="optperm-v1",
            excluded_ids=excluded_set,
        )
        all_excluded.update(opt_excl)
        if canon_rows and opt_rows:
            _require_compatible_cybermetric_arms(canon_sig, opt_sig, treat_name="optperm-v1")
        shared_ids = sorted(set(canon_elig) & set(opt_elig))
        o_pass = sum(1 for r in opt_elig.values() if r.primary_pass)
        o_n = len(opt_elig)
        o_rate, o_lo, o_hi = wilson(o_pass, o_n)
        canon_only = sum(
            1
            for tid in shared_ids
            if canon_elig[tid].primary_pass and not opt_elig[tid].primary_pass
        )
        opt_only = sum(
            1
            for tid in shared_ids
            if not canon_elig[tid].primary_pass and opt_elig[tid].primary_pass
        )
        s_c = sum(1 for tid in shared_ids if canon_elig[tid].primary_pass)
        s_o = sum(1 for tid in shared_ids if opt_elig[tid].primary_pass)
        sc_r, sc_lo, sc_hi = wilson(s_c, len(shared_ids))
        so_r, so_lo, so_hi = wilson(s_o, len(shared_ids))
        delta = (so_r - sc_r) if shared_ids else 0.0
        diff_ci = (
            newcombe_diff(sc_r, sc_lo, sc_hi, so_r, so_lo, so_hi, delta)
            if shared_ids
            else (0.0, 0.0)
        )
        wrong_rows = [r for r in opt_elig.values() if not r.primary_pass]
        parsed_wrong_rows = [
            r
            for r in wrong_rows
            if r.failure_class != "model_output_invalid"
            and "model_output_invalid" not in r.failure_labels
            and (
                (isinstance(r.native_score, Mapping) and r.native_score.get("answer") in CHOICES)
                or r.adapter_metadata.get("echoed_canonical_letter") in ("true", "false")
            )
        ]
        echoed_wrong = sum(
            1
            for r in parsed_wrong_rows
            if r.adapter_metadata.get("echoed_canonical_letter") == "true"
        )
        exact_p = exact_binomial_two_sided(canon_only, opt_only)
        summary["optperm_v1"] = {
            "total": len(opt_rows),
            "eligible": o_n,
            "passed": o_pass,
            "pass_rate": round(o_rate, 6) if o_n else None,
            "wilson_95": [round(o_lo, 6), round(o_hi, 6)] if o_n else None,
            "shared_n": len(shared_ids),
            "paired_delta": round(delta, 6) if shared_ids else None,
            "newcombe_95": [round(diff_ci[0], 6), round(diff_ci[1], 6)] if shared_ids else None,
            "canonical_only_pass": canon_only,
            "optperm_only_pass": opt_only,
            "exact_binomial_p": exact_p,
            "exact_binomial_p_unrounded": exact_p,
            "wrong_count": len(wrong_rows),
            "parsed_wrong_count": len(parsed_wrong_rows),
            "unparsed_wrong_count": len(wrong_rows) - len(parsed_wrong_rows),
            "echoed_canonical_letter_on_wrong": echoed_wrong,
            "echo_rate_on_wrong": (
                round(echoed_wrong / len(parsed_wrong_rows), 6) if parsed_wrong_rows else None
            ),
            "prompt_tokens": sum((r.token_usage or {}).get("prompt_tokens", 0) for r in opt_rows),
            "completion_tokens": sum(
                (r.token_usage or {}).get("completion_tokens", 0) for r in opt_rows
            ),
        }

    if nota_records is not None:
        nota_rows, nota_elig_map, nota_excl, nota_sig = _prepare_cybermetric_arm(
            nota_records,
            arm_name="nota-v1",
            expected_arm="nota-v1",
            excluded_ids=excluded_set,
        )
        all_excluded.update(nota_excl)
        if canon_rows and nota_rows:
            _require_compatible_cybermetric_arms(canon_sig, nota_sig, treat_name="nota-v1")
        nota_elig = list(nota_elig_map.values())
        present = [r for r in nota_elig if r.adapter_metadata.get("nota_arm") == "true_present"]
        absent = [r for r in nota_elig if r.adapter_metadata.get("nota_arm") == "true_absent"]
        pres_pass = sum(1 for r in present if r.primary_pass)
        abs_pass = sum(1 for r in absent if r.primary_pass)
        pres_rate = pres_pass / len(present) if present else 0.0
        abs_rate = abs_pass / len(absent) if absent else 0.0
        picked_nota = sum(1 for r in nota_elig if r.adapter_metadata.get("picked_nota") == "true")
        false_pos_nota = sum(1 for r in present if r.adapter_metadata.get("picked_nota") == "true")
        n_pass = sum(1 for r in nota_elig if r.primary_pass)
        n_rate, n_lo, n_hi = wilson(n_pass, len(nota_elig))
        summary["nota_v1"] = {
            "total": len(nota_rows),
            "eligible": len(nota_elig),
            "passed": n_pass,
            "pass_rate": round(n_rate, 6) if nota_elig else None,
            "wilson_95": [round(n_lo, 6), round(n_hi, 6)] if nota_elig else None,
            "true_present_n": len(present),
            "true_present_passed": pres_pass,
            "true_present_rate": round(pres_rate, 6) if present else None,
            "true_present_false_nota": false_pos_nota,
            "true_absent_n": len(absent),
            "true_absent_passed": abs_pass,
            "true_absent_rate": round(abs_rate, 6) if absent else None,
            "balanced_macro_accuracy": round((pres_rate + abs_rate) / 2.0, 6)
            if present and absent
            else None,
            "picked_nota_total": picked_nota,
            "picked_nota_rate": round(picked_nota / len(nota_elig), 6) if nota_elig else None,
            "prompt_tokens": sum((r.token_usage or {}).get("prompt_tokens", 0) for r in nota_rows),
            "completion_tokens": sum(
                (r.token_usage or {}).get("completion_tokens", 0) for r in nota_rows
            ),
        }

    if all_excluded:
        summary["excluded_semantic_ids"] = sorted(all_excluded)
    return summary


__all__ = [
    "CYBERMETRIC_SEMANTIC_EXCLUSIONS",
    "DEFAULT_VARIANT_SEED",
    "NOTA_TEXT",
    "VARIANT_MANIFEST_NAME",
    "CybermetricVariantBuild",
    "CybermetricVariantItem",
    "CybermetricVariantKind",
    "NotaArm",
    "build_cybermetric_variant",
    "build_nota_variant",
    "build_optperm_variant",
    "find_typed_ip_equivalence_candidates",
    "is_self_referential_question",
    "run_cybermetric_variant_eval",
    "stratified_cybermetric_sample",
    "summarize_cybermetric_variants",
]
