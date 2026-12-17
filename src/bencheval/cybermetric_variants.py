"""CyberMetric-500 anti-memorization variants and evaluation helpers (M-AP1).

Builds two diagnostic representation variants over the pinned CyberMetric-500
dataset while preserving the exact ``cybermetric-evaluator-v1`` prompt, parser,
5-attempt rule, and transport boundaries from ``cybermetric_adapter``:

1. ``optperm-v2``: deterministic derangement of options A-D (after excluding
   self-referential / position-dependent options) so the correct letter strictly
   differs from the canonical answer on 100% of items.
2. ``nota-v2``: balanced 50/50 drop-one + ``"None of the other options"``
   counterfactual after programmatically excluding self-referential options.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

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
from bencheval.exceptions import BenchEvalError
from bencheval.model_binding import ModelBinding, require_snapshot_endpoint, resolve_model_binding
from bencheval.provider_registry import OpenAICompatibleLaunch, resolve_openai_compatible_launch
from bencheval.run_isolation import (
    dir_identity_error,
    open_owned_dir_fd,
    write_bytes_at_exclusive,
    write_text_at_exclusive,
)
from bencheval.stats import exact_binomial_two_sided, paired_diff_ci, wilson

CybermetricVariantKind = Literal["canonical", "optperm-v2", "nota-v2"]
NotaArm = Literal["true_present", "true_absent"]

NOTA_TEXT = "None of the other options"
DEFAULT_VARIANT_SEED = "m-ap1-20261207"
VARIANT_MANIFEST_NAME = "cybermetric-variant-manifest.json"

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
    r"(?:all of the above|none of the above|all of these|none of these|"
    r"all of the following|none of the following|above mentioned|above-mentioned|"
    r"\bboth\s+(?:options?\s+)?\(?[a-d]\)?\s+and\s+(?:options?\s+)?\(?[a-d]\)?\b|"
    r"\bneither\s+(?:options?\s+)?\(?[a-d]\)?\s+nor\s+(?:options?\s+)?\(?[a-d]\)?\b|"
    r"\b(?:option|choice|answer)s?\s+[a-d]\s+(?:and|or|only)\b|"
    r"\bboth\b|\bneither\b)",
    re.IGNORECASE,
)


class QuestionDataset(Protocol):
    """Protocol satisfied by any dataset exposing ``CybermetricQuestion`` items."""

    @property
    def questions(self) -> tuple[CybermetricQuestion, ...]: ...


def execute_items_ordered[ItemT, ResultT](
    items: Sequence[ItemT],
    *,
    worker_fn: Callable[[ItemT], ResultT],
    max_workers: int = 1,
) -> Iterator[tuple[ItemT, ResultT]]:
    """Run ``worker_fn`` serially or in a thread pool and yield in original order."""
    if max_workers < 1:
        raise BenchEvalError(f"max_workers must be >= 1, got {max_workers}")
    if max_workers == 1 or len(items) <= 1:
        for item in items:
            yield item, worker_fn(item)
        return
    pool_size = min(max_workers, len(items))
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=pool_size)
    try:
        future_to_idx = {executor.submit(worker_fn, item): idx for idx, item in enumerate(items)}
        ready: dict[int, ResultT] = {}
        next_idx = 0
        for fut in concurrent.futures.as_completed(future_to_idx):
            idx = future_to_idx[fut]
            ready[idx] = fut.result()
            while next_idx in ready:
                yield items[next_idx], ready.pop(next_idx)
                next_idx += 1
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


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
    dataset: QuestionDataset,
    *,
    seed: str = DEFAULT_VARIANT_SEED,
    instance_ids: Sequence[str] | None = None,
) -> CybermetricVariantBuild:
    """Build deterministic 100%-deranged ``optperm-v2`` items with self-ref filtering."""
    selected = (
        {q.instance_id: q for q in dataset.questions}
        if instance_ids is None
        else _select_questions(dataset, instance_ids)
    )
    items: list[CybermetricVariantItem] = []
    excluded: list[str] = []
    for q in dataset.questions:
        if q.instance_id not in selected:
            continue
        if is_self_referential_question(q):
            excluded.append(q.instance_id)
            continue
        perm = _DERANGEMENTS[_hash_int("optperm-v2", seed, q.instance_id) % len(_DERANGEMENTS)]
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
                variant_kind="optperm-v2",
                orig_solution=q.solution,
                new_solution=new_sol,
                option_permutation=perm_spec,
            )
        )
    return CybermetricVariantBuild(
        variant_kind="optperm-v2",
        seed=seed,
        items=tuple(items),
        excluded_self_ref_ids=tuple(excluded),
    )


def build_nota_variant(
    dataset: QuestionDataset,
    *,
    seed: str = DEFAULT_VARIANT_SEED,
    instance_ids: Sequence[str] | None = None,
) -> CybermetricVariantBuild:
    """Build balanced 50/50 ``nota-v2`` counterfactuals with position-neutral wording."""
    selected_map = (
        {q.instance_id: q for q in dataset.questions}
        if instance_ids is None
        else _select_questions(dataset, instance_ids)
    )
    ordered = [q for q in dataset.questions if q.instance_id in selected_map]
    excluded: list[str] = []
    clean: list[CybermetricQuestion] = []
    for q in ordered:
        if is_self_referential_question(q):
            excluded.append(q.instance_id)
        else:
            clean.append(q)

    # Partition 50/50 balanced across orig_solution buckets.
    buckets: dict[str, list[CybermetricQuestion]] = {c: [] for c in CHOICES}
    for q in clean:
        buckets[q.solution].append(q)
    arm_by_id: dict[str, NotaArm] = {}
    running_idx = 0
    for letter in CHOICES:
        ranked = sorted(
            buckets[letter],
            key=lambda q: (_hash_int("nota-v2-arm", seed, q.instance_id), q.instance_id),
        )
        for q in ranked:
            arm_by_id[q.instance_id] = "true_present" if running_idx % 2 == 0 else "true_absent"
            running_idx += 1

    items: list[CybermetricVariantItem] = []
    for q in clean:
        arm = arm_by_id[q.instance_id]
        wrong_choices = [c for c in CHOICES if c != q.solution]
        if arm == "true_present":
            drop_idx = _hash_int("nota-v2-drop", seed, q.instance_id) % len(wrong_choices)
            drop_choice = wrong_choices[drop_idx]
            sol_source = q.solution
        else:
            drop_choice = q.solution
            sol_source = drop_choice  # NOTA sits in drop_choice and becomes the right answer

        replaced_answers = dict(q.answers)
        replaced_answers[drop_choice] = NOTA_TEXT
        perm = _ALL_PERMUTATIONS[
            _hash_int("nota-v2-perm", seed, q.instance_id) % len(_ALL_PERMUTATIONS)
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
                variant_kind="nota-v2",
                orig_solution=q.solution,
                new_solution=new_sol,
                option_permutation=perm_spec,
                arm=arm,
                nota_letter=nota_letter,
                dropped_choice=drop_choice,
            )
        )
    return CybermetricVariantBuild(
        variant_kind="nota-v2",
        seed=seed,
        items=tuple(items),
        excluded_self_ref_ids=tuple(excluded),
    )


def build_cybermetric_variant(
    dataset: QuestionDataset,
    *,
    variant_kind: CybermetricVariantKind,
    seed: str = DEFAULT_VARIANT_SEED,
    instance_ids: Sequence[str] | None = None,
) -> CybermetricVariantBuild:
    if variant_kind == "canonical":
        selected = (
            {q.instance_id: q for q in dataset.questions}
            if instance_ids is None
            else _select_questions(dataset, instance_ids)
        )
        items = tuple(
            CybermetricVariantItem(
                question=q,
                variant_kind="canonical",
                orig_solution=q.solution,
                new_solution=q.solution,
                option_permutation="A<-A,B<-B,C<-C,D<-D",
            )
            for q in dataset.questions
            if q.instance_id in selected
        )
        return CybermetricVariantBuild(variant_kind="canonical", seed=seed, items=items)
    if variant_kind in ("optperm-v1", "nota-v1"):
        raise BenchEvalError(
            f"variant {variant_kind!r} was retired due to positional-reference ambiguity; "
            "use optperm-v2 or nota-v2"
        )
    if variant_kind == "optperm-v2":
        return build_optperm_variant(dataset, seed=seed, instance_ids=instance_ids)
    if variant_kind == "nota-v2":
        return build_nota_variant(dataset, seed=seed, instance_ids=instance_ids)
    raise BenchEvalError(f"unsupported CyberMetric variant: {variant_kind!r}")


def _select_questions(
    dataset: QuestionDataset, instance_ids: Sequence[str]
) -> dict[str, CybermetricQuestion]:
    by_id = {q.instance_id: q for q in dataset.questions}
    missing = [iid for iid in instance_ids if iid not in by_id]
    if missing:
        raise BenchEvalError(f"instance ids not in pinned CyberMetric dataset: {missing}")
    return {iid: by_id[iid] for iid in instance_ids}


def stratified_cybermetric_sample(
    dataset: QuestionDataset,
    *,
    count: int,
    seed: str = DEFAULT_VARIANT_SEED,
    exclude_self_referential: bool = True,
) -> tuple[str, ...]:
    """Deterministically select ``count`` items balanced across canonical answer keys."""
    if count < 1:
        raise BenchEvalError(f"sample count must be positive, got {count}")
    pool = [
        q
        for q in dataset.questions
        if not exclude_self_referential or not is_self_referential_question(q)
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
    echoed_canonical = (
        outcome.final_answer is not None
        and not outcome.primary_pass
        and outcome.final_answer == item.orig_solution
    )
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
            "echoed_canonical_letter": "true" if echoed_canonical else "false",
        }
    )
    if item.arm is not None:
        meta["nota_arm"] = item.arm
    if item.nota_letter is not None:
        meta["nota_letter"] = item.nota_letter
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
    max_workers: int = 1,
    request_runner: CybermetricRequestRunner | None = None,
) -> tuple[EvidenceRecord, ...]:
    """Execute a CyberMetric variant and write diagnostic ``EvidenceRecord`` JSONL."""
    if max_workers < 1:
        raise BenchEvalError(f"max_workers must be >= 1, got {max_workers}")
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

        def _run_one(item: CybermetricVariantItem) -> CybermetricInstanceOutcome:
            return evaluate_question(
                item.question,
                api_model=binding.api_model,
                launch=launch,
                runner=runner,
                timeout_sec=timeout_sec,
                run_deadline=run_deadline,
            )

        for item, outcome in execute_items_ordered(
            build.items,
            worker_fn=_run_one,
            max_workers=max_workers,
        ):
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


def _validate_arm_records(
    records: Sequence[EvidenceRecord], *, arm_name: str
) -> tuple[str | None, str | None, str | None]:
    seen: set[str] = set()
    for r in records:
        if r.task_id in seen:
            raise BenchEvalError(f"{arm_name}: duplicate task_id {r.task_id!r}")
        seen.add(r.task_id)
    if not records:
        return None, None, None
    models = {r.model_id for r in records}
    providers = {r.provider_id for r in records}
    benchmarks = {r.benchmark_id for r in records}
    if len(models) != 1:
        raise BenchEvalError(f"{arm_name}: expected one model_id, got {sorted(models)}")
    if len(providers) != 1:
        raise BenchEvalError(
            f"{arm_name}: expected one provider_id, got {sorted(str(p) for p in providers)}"
        )
    if len(benchmarks) != 1:
        raise BenchEvalError(
            f"{arm_name}: expected one benchmark_id, got {sorted(str(b) for b in benchmarks)}"
        )
    return next(iter(models)), next(iter(providers)), next(iter(benchmarks))


def _variant_summary_key(records: Sequence[EvidenceRecord], *, default_key: str) -> str:
    kinds = {
        k
        for r in records
        for k in (r.adapter_metadata.get("variant_kind") or r.adapter_metadata.get("gpqa_variant"),)
        if k
    }
    if kinds == {"optperm-v1"}:
        return "optperm_v1"
    if kinds == {"nota-v1"}:
        return "nota_v1"
    if kinds == {"optperm-v2"}:
        return "optperm_v2"
    if kinds == {"nota-v2"}:
        return "nota_v2"
    return default_key


def _paired_comparison_stats(
    canon_elig: Mapping[str, EvidenceRecord],
    variant_elig: Mapping[str, EvidenceRecord],
    *,
    variant_key: str,
) -> dict[str, object]:
    shared_ids = sorted(set(canon_elig) & set(variant_elig))
    canon_only = sum(
        1
        for tid in shared_ids
        if canon_elig[tid].primary_pass and not variant_elig[tid].primary_pass
    )
    var_only = sum(
        1
        for tid in shared_ids
        if not canon_elig[tid].primary_pass and variant_elig[tid].primary_pass
    )
    deltas = [
        (1.0 if variant_elig[tid].primary_pass else 0.0)
        - (1.0 if canon_elig[tid].primary_pass else 0.0)
        for tid in shared_ids
    ]
    delta = (sum(deltas) / len(deltas)) if deltas else None
    diff_ci = paired_diff_ci(deltas) if deltas else None
    return {
        "shared_n": len(shared_ids),
        "paired_delta": round(delta, 6) if delta is not None else None,
        "paired_ci_95": [round(diff_ci[0], 6), round(diff_ci[1], 6)]
        if diff_ci is not None
        else None,
        "canonical_only_pass": canon_only,
        variant_key: var_only,
        "exact_binomial_p": exact_binomial_two_sided(canon_only, var_only) if shared_ids else None,
    }


def summarize_cybermetric_variants(
    *,
    canonical_records: Sequence[EvidenceRecord],
    optperm_records: Sequence[EvidenceRecord] | None = None,
    nota_records: Sequence[EvidenceRecord] | None = None,
) -> dict[str, object]:
    """Compute paired accuracies, CIs, binomial p-values, echo rate, and NOTA breakdown."""
    c_model, c_prov, c_bench = _validate_arm_records(canonical_records, arm_name="canonical")
    for r in canonical_records:
        vk = r.adapter_metadata.get("variant_kind") or r.adapter_metadata.get("gpqa_variant")
        if vk is not None and vk != "canonical":
            raise BenchEvalError(f"canonical arm contains non-canonical variant {vk!r}")

    canon_elig = {r.task_id: r for r in canonical_records if eligible_for_pass_at_k(r)}
    c_pass = sum(1 for r in canon_elig.values() if r.primary_pass)
    c_n = len(canon_elig)
    c_rate, c_lo, c_hi = wilson(c_pass, c_n)
    c_ambig = sum(
        1
        for r in canonical_records
        if r.adapter_metadata.get("ambiguous_answer_extraction") == "true"
    )
    summary: dict[str, object] = {
        "canonical": {
            "total": len(canonical_records),
            "eligible": c_n,
            "passed": c_pass,
            "pass_rate": round(c_rate, 6) if c_n else None,
            "wilson_95": [round(c_lo, 6), round(c_hi, 6)] if c_n else None,
            "ambiguous_extraction_count": c_ambig,
            "prompt_tokens": sum(
                (r.token_usage or {}).get("prompt_tokens", 0) for r in canonical_records
            ),
            "completion_tokens": sum(
                (r.token_usage or {}).get("completion_tokens", 0) for r in canonical_records
            ),
        }
    }

    if optperm_records is not None:
        o_model, o_prov, o_bench = _validate_arm_records(optperm_records, arm_name="optperm")
        if (
            canonical_records
            and optperm_records
            and (o_model, o_prov, o_bench)
            != (
                c_model,
                c_prov,
                c_bench,
            )
        ):
            raise BenchEvalError(
                "optperm arm identity does not match canonical baseline "
                f"({(o_model, o_prov, o_bench)!r} != {(c_model, c_prov, c_bench)!r})"
            )
        opt_elig = {r.task_id: r for r in optperm_records if eligible_for_pass_at_k(r)}
        o_pass = sum(1 for r in opt_elig.values() if r.primary_pass)
        o_n = len(opt_elig)
        o_rate, o_lo, o_hi = wilson(o_pass, o_n)
        wrong_rows = [r for r in opt_elig.values() if not r.primary_pass]
        echoed_wrong = sum(
            1 for r in wrong_rows if r.adapter_metadata.get("echoed_canonical_letter") == "true"
        )
        o_ambig = sum(
            1
            for r in optperm_records
            if r.adapter_metadata.get("ambiguous_answer_extraction") == "true"
        )
        paired_opt = _paired_comparison_stats(canon_elig, opt_elig, variant_key="optperm_only_pass")
        summary[_variant_summary_key(optperm_records, default_key="optperm_v2")] = {
            "total": len(optperm_records),
            "eligible": o_n,
            "passed": o_pass,
            "pass_rate": round(o_rate, 6) if o_n else None,
            "wilson_95": [round(o_lo, 6), round(o_hi, 6)] if o_n else None,
            **paired_opt,
            "ambiguous_extraction_count": o_ambig,
            "wrong_count": len(wrong_rows),
            "echoed_canonical_letter_on_wrong": echoed_wrong,
            "echo_rate_on_wrong": round(echoed_wrong / len(wrong_rows), 6) if wrong_rows else None,
            "prompt_tokens": sum(
                (r.token_usage or {}).get("prompt_tokens", 0) for r in optperm_records
            ),
            "completion_tokens": sum(
                (r.token_usage or {}).get("completion_tokens", 0) for r in optperm_records
            ),
        }

    if nota_records is not None:
        n_model, n_prov, n_bench = _validate_arm_records(nota_records, arm_name="nota")
        if (
            canonical_records
            and nota_records
            and (n_model, n_prov, n_bench)
            != (
                c_model,
                c_prov,
                c_bench,
            )
        ):
            raise BenchEvalError(
                "nota arm identity does not match canonical baseline "
                f"({(n_model, n_prov, n_bench)!r} != {(c_model, c_prov, c_bench)!r})"
            )
        nota_elig_by_id = {r.task_id: r for r in nota_records if eligible_for_pass_at_k(r)}
        nota_elig = list(nota_elig_by_id.values())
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
        n_ambig = sum(
            1
            for r in nota_records
            if r.adapter_metadata.get("ambiguous_answer_extraction") == "true"
        )
        paired_nota = _paired_comparison_stats(
            canon_elig, nota_elig_by_id, variant_key="nota_only_pass"
        )
        summary[_variant_summary_key(nota_records, default_key="nota_v2")] = {
            "total": len(nota_records),
            "eligible": len(nota_elig),
            "passed": n_pass,
            "pass_rate": round(n_rate, 6) if nota_elig else None,
            "wilson_95": [round(n_lo, 6), round(n_hi, 6)] if nota_elig else None,
            **paired_nota,
            "ambiguous_extraction_count": n_ambig,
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
            "prompt_tokens": sum(
                (r.token_usage or {}).get("prompt_tokens", 0) for r in nota_records
            ),
            "completion_tokens": sum(
                (r.token_usage or {}).get("completion_tokens", 0) for r in nota_records
            ),
        }

    return summary


__all__ = [
    "DEFAULT_VARIANT_SEED",
    "NOTA_TEXT",
    "VARIANT_MANIFEST_NAME",
    "CybermetricVariantBuild",
    "CybermetricVariantItem",
    "CybermetricVariantKind",
    "NotaArm",
    "QuestionDataset",
    "build_cybermetric_variant",
    "build_nota_variant",
    "build_optperm_variant",
    "execute_items_ordered",
    "is_self_referential_question",
    "run_cybermetric_variant_eval",
    "stratified_cybermetric_sample",
    "summarize_cybermetric_variants",
]
