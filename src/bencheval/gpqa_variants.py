"""GPQA Diamond anti-memorization variants and counterfactual evaluation (M-AP1).

Reuses the deterministic permutation, NOTA filtering/balancing, concurrency,
and statistical summary machinery from ``cybermetric_variants`` over the
catalog-pinned 198-question ``gpqa_diamond.csv`` corpus.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from bencheval.access_evidence import model_only_access
from bencheval.backends import LOCAL_BACKEND
from bencheval.benchmark_registry import InspectEvalsCsvIdentity, load_benchmark_catalog
from bencheval.cybermetric_adapter import (
    ATTEMPTS_DIR,
    BUDGET_FAILURE_LABEL,
    CHOICES,
    INVALID_OUTPUT_LABEL,
    MAX_ATTEMPTS,
    OPTION_JOIN,
    TRANSPORT_FAILURE_LABEL,
    USER_PROMPT,
    WRONG_ANSWER_LABEL,
    AttemptRecord,
    ChatRequest,
    CybermetricDeadlineError,
    CybermetricInstanceOutcome,
    CybermetricQuestion,
    CybermetricRequestRunner,
    CybermetricTransportError,
    default_request_runner,
)
from bencheval.cybermetric_variants import (
    _ALL_PERMUTATIONS,
    CybermetricVariantBuild,
    CybermetricVariantItem,
    CybermetricVariantKind,
    _hash_int,
    build_cybermetric_variant,
    execute_items_ordered,
    stratified_cybermetric_sample,
    summarize_cybermetric_variants,
)
from bencheval.domain import ExecutionProfile, FailureLabel
from bencheval.evidence import EvidenceRecord, JsonlEvidenceSink
from bencheval.exceptions import BenchEvalError
from bencheval.gpqa_adapter import gpqa_csv_cache_path
from bencheval.identity_strings import file_sha256, gpqa_benchmark_identity
from bencheval.model_binding import ModelBinding, require_snapshot_endpoint, resolve_model_binding
from bencheval.provider_registry import OpenAICompatibleLaunch, resolve_openai_compatible_launch
from bencheval.run_isolation import (
    dir_identity_error,
    open_owned_dir_fd,
    write_text_at_exclusive,
)

GPQA_VARIANTS_ADAPTER_ID = "gpqa-variants"
GPQA_VARIANTS_HARNESS_KIND = "gpqa-variants"
GPQA_VARIANTS_HARNESS_VERSION = "gpqa-variants@2"
GPQA_PARSER_VERSION = "gpqa-strict-v2"
GPQA_STRICT_ANSWER_PATTERN = re.compile(
    r"\bANSWER\*{0,2}\s*:\*{0,2}\s*\*{0,2}\(?([A-D])\)?\*{0,2}(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
GPQA_BENCHMARK_ID = "gpqa-diamond"
GPQA_SYSTEM_PROMPT = "You are an expert scientist answering multiple-choice questions."
GPQA_ARTIFACT_DIR = "gpqa-variants"
GPQA_MANIFEST_NAME = "gpqa-variant-manifest.json"
DEFAULT_GPQA_VARIANT_SEED = "m-ap1-gpqa-20261210"
_REQUIRED_CSV_COLUMNS: tuple[str, ...] = (
    "Question",
    "Correct Answer",
    "Incorrect Answer 1",
    "Incorrect Answer 2",
    "Incorrect Answer 3",
)


@dataclass(frozen=True, slots=True)
class GpqaDiamondDataset:
    """Verified GPQA Diamond corpus with deterministic canonical A-D placement."""

    path: Path
    sha256: str
    seed: str
    identity: InspectEvalsCsvIdentity
    questions: tuple[CybermetricQuestion, ...]
    subdomains: Mapping[str, str]


def gpqa_identity_from_catalog(benchmark_id: str = GPQA_BENCHMARK_ID) -> InspectEvalsCsvIdentity:
    """Return the pinned ``InspectEvalsCsvIdentity`` from ``config/benchmarks.yaml``."""
    entry = load_benchmark_catalog().by_id_or_alias(benchmark_id)
    identity = entry.identity
    if not isinstance(identity, InspectEvalsCsvIdentity):
        raise BenchEvalError(f"benchmark {entry.id!r} carries no inspect-evals-csv identity pin")
    return identity


def default_gpqa_csv_path(
    *, identity: InspectEvalsCsvIdentity | None = None, cache_root: Path | None = None
) -> Path:
    """Resolve the standard Inspect Evals cached CSV path for GPQA Diamond."""
    resolved_id = identity if identity is not None else gpqa_identity_from_catalog()
    if cache_root is None:
        try:
            from inspect_evals.constants import INSPECT_EVALS_CACHE_PATH

            root = INSPECT_EVALS_CACHE_PATH
        except ImportError:
            root = Path.home() / ".cache" / "inspect_evals"
    else:
        root = cache_root
    return gpqa_csv_cache_path(cache_root=root, dataset_url=resolved_id.dataset_url)


def load_gpqa_diamond_dataset(
    csv_path: Path | None = None,
    *,
    seed: str = DEFAULT_GPQA_VARIANT_SEED,
    verify_pin: bool = True,
    identity: InspectEvalsCsvIdentity | None = None,
) -> GpqaDiamondDataset:
    """Load GPQA Diamond CSV, verifying catalog SHA-256 pin when enabled."""
    pin_id = identity if identity is not None else gpqa_identity_from_catalog()
    resolved = Path(csv_path) if csv_path is not None else default_gpqa_csv_path(identity=pin_id)
    if resolved.is_symlink() or not resolved.is_file():
        raise BenchEvalError(f"gpqa dataset CSV missing or not a plain file: {resolved}")
    actual_sha = f"sha256:{file_sha256(resolved)}"
    if verify_pin and actual_sha != pin_id.sha256:
        raise BenchEvalError(
            f"gpqa dataset sha256 drift at {resolved}: expected {pin_id.sha256}, got {actual_sha}"
        )

    questions: list[CybermetricQuestion] = []
    subdomains: dict[str, str] = {}
    seen_texts: dict[str, str] = {}
    with resolved.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise BenchEvalError(f"gpqa dataset CSV has no header: {resolved}")
        missing_cols = [col for col in _REQUIRED_CSV_COLUMNS if col not in reader.fieldnames]
        if missing_cols:
            raise BenchEvalError(f"gpqa dataset CSV missing columns {missing_cols}: {resolved}")
        for idx, row in enumerate(reader, start=1):
            stem = (row.get("Question") or "").strip()
            correct = (row.get("Correct Answer") or "").strip()
            inc = [(row.get(f"Incorrect Answer {k}") or "").strip() for k in (1, 2, 3)]
            if not stem or not correct or any(not item for item in inc):
                raise BenchEvalError(f"gpqa dataset CSV row {idx} has empty question or choice")
            iid = f"gpqa-{hashlib.sha256(stem.encode('utf-8')).hexdigest()[:16]}"
            prior = seen_texts.get(iid)
            if prior is not None and prior != stem:
                raise BenchEvalError(f"gpqa dataset instance id prefix collision on {iid}")
            seen_texts[iid] = stem
            raw_choices = [correct, inc[0], inc[1], inc[2]]
            perm = _ALL_PERMUTATIONS[
                _hash_int("gpqa-canonical", seed, iid) % len(_ALL_PERMUTATIONS)
            ]
            answers: dict[str, str] = {}
            solution = ""
            for letter_idx, src_idx in enumerate(perm):
                letter = CHOICES[letter_idx]
                answers[letter] = raw_choices[src_idx]
                if src_idx == 0:
                    solution = letter
            questions.append(
                CybermetricQuestion(
                    instance_id=iid,
                    question=stem,
                    answers=answers,
                    solution=solution,
                )
            )
            subdomains[iid] = (row.get("Subdomain") or "unknown").strip() or "unknown"

    if not questions:
        raise BenchEvalError(f"gpqa dataset CSV contains zero questions: {resolved}")

    return GpqaDiamondDataset(
        path=resolved.resolve(),
        sha256=actual_sha,
        seed=seed,
        identity=pin_id,
        questions=tuple(questions),
        subdomains=subdomains,
    )


def build_gpqa_variant(
    dataset: GpqaDiamondDataset,
    *,
    variant_kind: CybermetricVariantKind,
    seed: str | None = None,
    instance_ids: Sequence[str] | None = None,
) -> CybermetricVariantBuild:
    """Build deterministic canonical, optperm-v2, or nota-v2 GPQA items."""
    effective_seed = dataset.seed if seed is None else seed
    return build_cybermetric_variant(
        dataset,
        variant_kind=variant_kind,
        seed=effective_seed,
        instance_ids=instance_ids,
    )


def stratified_gpqa_sample(
    dataset: GpqaDiamondDataset,
    *,
    count: int,
    seed: str | None = None,
    exclude_self_referential: bool = True,
) -> tuple[str, ...]:
    """Deterministically select ``count`` balanced GPQA item IDs."""
    effective_seed = dataset.seed if seed is None else seed
    return stratified_cybermetric_sample(
        dataset,
        count=count,
        seed=effective_seed,
        exclude_self_referential=exclude_self_referential,
    )


def parse_gpqa_answer(text: str | None) -> str | None:
    """Parse an explicit standalone ``ANSWER: X`` token (last match wins)."""
    if not text:
        return None
    matches = list(GPQA_STRICT_ANSWER_PATTERN.finditer(text))
    if not matches:
        return None
    return matches[-1].group(1).upper()


def _request_sha256(request: ChatRequest) -> str:
    payload = {
        "model": request.model,
        "messages": [dict(message) for message in request.messages],
        "parameters": dict(request.parameters),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _token_count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _evaluate_gpqa_question(
    question: CybermetricQuestion,
    *,
    api_model: str,
    launch: OpenAICompatibleLaunch,
    runner: CybermetricRequestRunner,
    timeout_sec: float,
    run_deadline: float | None = None,
) -> CybermetricInstanceOutcome:
    options = OPTION_JOIN.join(f"{key}) {question.answers[key]}" for key in CHOICES)
    request = ChatRequest(
        model=api_model,
        messages=(
            {"role": "system", "content": GPQA_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": USER_PROMPT.format(question=question.question, options=options),
            },
        ),
        parameters={},
    )
    request_sha256 = f"sha256:{_request_sha256(request)}"
    started = time.monotonic()
    deadline = started + timeout_sec
    envelope = "per_instance"
    if run_deadline is not None and run_deadline < deadline:
        deadline, envelope = run_deadline, "run_total"
    attempts: list[AttemptRecord] = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    latency = 0.0
    final: str | None = None
    transport_error: str | None = None
    exhausted = False
    for number in range(1, MAX_ATTEMPTS + 1):
        allowance = deadline - time.monotonic()
        if allowance <= 0:
            exhausted = True
            break
        attempt_started = time.monotonic()
        try:
            response = runner(request, launch=launch, timeout_sec=allowance)
        except CybermetricTransportError as exc:
            elapsed = time.monotonic() - attempt_started
            latency += elapsed
            transport_error = str(exc)
            exhausted = isinstance(exc, CybermetricDeadlineError)
            attempts.append(
                AttemptRecord(
                    attempt_number=number,
                    request_sha256=request_sha256,
                    response_content=None,
                    parsed_answer=None,
                    served_model=None,
                    usage={},
                    latency_sec=elapsed,
                    transport_error=transport_error,
                )
            )
            break
        completed = time.monotonic()
        late = completed >= deadline
        parsed = parse_gpqa_answer(response.content)
        for key in usage:
            usage[key] += _token_count(response.usage.get(key))
        latency += float(response.latency_sec)
        late_msg = (
            f"response completed {completed - deadline:.3f}s after the allowance; "
            "retained, not scored"
            if late
            else None
        )
        attempts.append(
            AttemptRecord(
                attempt_number=number,
                request_sha256=request_sha256,
                response_content=response.content,
                parsed_answer=parsed,
                served_model=response.served_model,
                usage=dict(response.usage),
                latency_sec=float(response.latency_sec),
                transport_error=late_msg,
            )
        )
        if late:
            transport_error = late_msg
            exhausted = True
            break
        if parsed is not None:
            final = parsed
            break

    failure: FailureLabel | None
    if exhausted:
        failure, counts, passed = BUDGET_FAILURE_LABEL, False, False
    elif transport_error is not None:
        failure, counts, passed = TRANSPORT_FAILURE_LABEL, False, False
    elif final is None:
        failure, counts, passed = INVALID_OUTPUT_LABEL, True, False
    elif final == question.solution:
        failure, counts, passed = None, True, True
    else:
        failure, counts, passed = WRONG_ANSWER_LABEL, True, False
    served = next((a.served_model for a in reversed(attempts) if a.served_model), None)
    metadata = {
        "protocol_id": GPQA_VARIANTS_HARNESS_VERSION,
        "harness_version": GPQA_VARIANTS_HARNESS_VERSION,
        "parser_version": GPQA_PARSER_VERSION,
        "attempts": str(len(attempts)),
        "parsed_attempt": str(len(attempts)) if final is not None else "none",
        "served_model": served or "unreported",
        "request_sha256": request_sha256,
        "request_parameters": json.dumps(dict(request.parameters), sort_keys=True),
        "reported_cost_usd": "unavailable",
        "wall_allowance_sec": f"{deadline - started:.3f}",
        "wall_envelope_exhausted": envelope if exhausted else "none",
    }
    native: dict[str, object] = {
        "answer": final,
        "solution": question.solution,
        "correct": passed,
        "attempts": len(attempts),
        "parser_version": GPQA_PARSER_VERSION,
        "transport_error": transport_error,
    }
    return CybermetricInstanceOutcome(
        instance_id=question.instance_id,
        attempts=tuple(attempts),
        final_answer=final,
        primary_pass=passed,
        failure_class=failure,
        token_usage=usage,
        latency_sec=latency,
        cost_usd=0.0,
        native_score=native,
        adapter_metadata=metadata,
        counts_toward_pass_at_k=counts,
    )


def _gpqa_variant_metadata(
    item: CybermetricVariantItem,
    outcome: CybermetricInstanceOutcome,
    *,
    build: CybermetricVariantBuild,
    dataset: GpqaDiamondDataset,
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
    subdomain = dataset.subdomains.get(item.question.instance_id, "unknown")
    meta = dict(outcome.adapter_metadata)
    meta.update(
        {
            "benchmark_version": gpqa_benchmark_identity(dataset.identity),
            "gpqa_dataset_sha256": dataset.sha256,
            "api_model": api_model,
            "provider_base_url": launch.base_url,
            "model_binding_sha256": binding.sha256,
            "max_wall_clock_sec_per_instance": f"{timeout_sec:g}",
            "variant_kind": build.variant_kind,
            "variant_seed": build.seed,
            "gpqa_variant": build.variant_kind,
            "gpqa_variant_seed": build.seed,
            "gpqa_subdomain": subdomain,
            "gpqa_orig_solution": item.orig_solution,
            "gpqa_new_solution": item.new_solution,
            "gpqa_nota_arm": item.arm or "",
            "gpqa_nota_letter": item.nota_letter or "",
            "gpqa_parsed_answer": outcome.final_answer or "",
            "option_permutation": item.option_permutation,
            "echoed_canonical_letter": "true" if echoed_canonical else "false",
        }
    )
    if item.arm is not None:
        meta["nota_arm"] = item.arm
    if item.nota_letter is not None:
        meta["nota_letter"] = item.nota_letter
        meta["picked_nota"] = "true" if outcome.final_answer == item.nota_letter else "false"
    return meta


def _rel_to(path: Path, repo_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(path.resolve())


def run_gpqa_variant_eval(
    *,
    dataset: GpqaDiamondDataset,
    variant_kind: CybermetricVariantKind,
    model_id: str,
    provider_id: str = "bytellm",
    instance_ids: Sequence[str] | None = None,
    seed: str | None = None,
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
    """Execute a GPQA Diamond variant and write diagnostic ``EvidenceRecord`` JSONL."""
    if max_workers < 1:
        raise BenchEvalError(f"max_workers must be >= 1, got {max_workers}")
    effective_seed = dataset.seed if seed is None else seed
    build = build_gpqa_variant(
        dataset,
        variant_kind=variant_kind,
        seed=effective_seed,
        instance_ids=instance_ids,
    )
    binding = resolve_model_binding(model_id, provider_id=provider_id)
    launch = resolve_openai_compatible_launch(
        binding.provider_id, require_api_key=request_runner is None
    )
    require_snapshot_endpoint(binding, base_url=launch.base_url)
    runner = request_runner if request_runner is not None else default_request_runner

    if output_path.exists():
        raise BenchEvalError(f"evidence output already exists: {output_path}")

    root = Path(artifacts_dir) / GPQA_ARTIFACT_DIR
    attempts_dir = root / ATTEMPTS_DIR
    root_fd = open_owned_dir_fd(root, role="gpqa variant artifacts directory")
    attempts_fd: int | None = None
    records: list[EvidenceRecord] = []
    sink = JsonlEvidenceSink()
    effective_slice = slice_id or f"gpqa-diamond-{variant_kind}"
    try:
        attempts_fd = open_owned_dir_fd(attempts_dir, role="gpqa variant attempts directory")
        manifest_payload = {
            "schema_version": "gpqa-variant-manifest-v1",
            "variant_kind": build.variant_kind,
            "seed": build.seed,
            "dataset_sha256": dataset.sha256,
            "excluded_self_ref_ids": list(build.excluded_self_ref_ids),
            "item_count": len(build.items),
            "items": [
                {
                    "instance_id": it.question.instance_id,
                    "subdomain": dataset.subdomains.get(it.question.instance_id, "unknown"),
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
            GPQA_MANIFEST_NAME,
            json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n",
        )
        manifest_rel = _rel_to(
            artifacts_dir / f"{GPQA_ARTIFACT_DIR}/{GPQA_MANIFEST_NAME}", repo_root
        )

        run_deadline = None if run_wall_sec is None else time.monotonic() + run_wall_sec

        def _run_one(item: CybermetricVariantItem) -> CybermetricInstanceOutcome:
            return _evaluate_gpqa_question(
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
            meta = _gpqa_variant_metadata(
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
                _rel_to(
                    artifacts_dir / f"{GPQA_ARTIFACT_DIR}/{ATTEMPTS_DIR}/{attempt_file}",
                    repo_root,
                ),
                manifest_rel,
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
                benchmark_id=GPQA_BENCHMARK_ID,
                benchmark_version=(
                    f"{gpqa_benchmark_identity(dataset.identity)}+{variant_kind}-{build.seed}"
                ),
                slice_id=effective_slice,
                adapter_id=GPQA_VARIANTS_ADAPTER_ID,
                harness_kind=GPQA_VARIANTS_HARNESS_KIND,
                harness_version=GPQA_VARIANTS_HARNESS_VERSION,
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
            (root_fd, root, "gpqa variant artifacts directory"),
            (attempts_fd, attempts_dir, "gpqa variant attempts directory"),
        ):
            err = dir_identity_error(fd, path, role=role)
            if err is not None:
                raise BenchEvalError(err)
    finally:
        if attempts_fd is not None:
            os.close(attempts_fd)
        os.close(root_fd)
    return tuple(records)


def summarize_gpqa_variants(
    *,
    canonical_records: Sequence[EvidenceRecord],
    optperm_records: Sequence[EvidenceRecord] | None = None,
    nota_records: Sequence[EvidenceRecord] | None = None,
) -> dict[str, object]:
    """Compute paired GPQA accuracies, CIs, binomial p-values, echo rate, and NOTA breakdown."""
    return summarize_cybermetric_variants(
        canonical_records=canonical_records,
        optperm_records=optperm_records,
        nota_records=nota_records,
    )


__all__ = [
    "DEFAULT_GPQA_VARIANT_SEED",
    "GPQA_ARTIFACT_DIR",
    "GPQA_BENCHMARK_ID",
    "GPQA_MANIFEST_NAME",
    "GPQA_PARSER_VERSION",
    "GPQA_STRICT_ANSWER_PATTERN",
    "GPQA_SYSTEM_PROMPT",
    "GPQA_VARIANTS_ADAPTER_ID",
    "GPQA_VARIANTS_HARNESS_KIND",
    "GPQA_VARIANTS_HARNESS_VERSION",
    "GpqaDiamondDataset",
    "build_gpqa_variant",
    "default_gpqa_csv_path",
    "gpqa_identity_from_catalog",
    "load_gpqa_diamond_dataset",
    "parse_gpqa_answer",
    "run_gpqa_variant_eval",
    "stratified_gpqa_sample",
    "summarize_gpqa_variants",
]
