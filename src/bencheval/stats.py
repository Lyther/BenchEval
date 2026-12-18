"""Wilson / Newcombe intervals and pass^k reliability helpers (no scipy)."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from bencheval.exceptions import EvidenceValidationError

if TYPE_CHECKING:
    from bencheval.evidence import EvidenceRecord

Z_95 = 1.96


def _wilson_bounds(successes: float, n: int) -> tuple[float, float, float]:
    z = Z_95
    z2 = z * z
    denom = n + z2
    center = (successes + z2 / 2) / denom
    inner = successes * (n - successes) / n + z2 / 4 if n else 0.0
    halfwidth = z * math.sqrt(inner) / denom
    lo = center - halfwidth
    hi = center + halfwidth
    p_hat = successes / n if n else float("nan")
    return (p_hat, lo, hi)


def wilson(k: int, n: int) -> tuple[float, float, float]:
    """Return (p_hat, lo, hi) with p_hat = k/n and (lo, hi) the Wilson score interval."""
    return _wilson_bounds(k, n)


def wilson_rate(successes: float, n: int) -> tuple[float, float, float]:
    """Return (p_hat, lo, hi) for fractional successes in ``[0.0, n]`` across ``n`` units."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise ValueError(f"n must be a non-negative integer, got {n!r}")
    if (
        isinstance(successes, bool)
        or not isinstance(successes, (int, float))
        or not math.isfinite(float(successes))
    ):
        raise ValueError(f"successes must be a finite number in [0, n], got {successes!r}")
    clamped = float(successes)
    if clamped < -1e-12 or clamped > n + 1e-12:
        raise ValueError(f"successes must be in [0, n], got {successes!r} for n={n}")
    clamped = min(float(n), max(0.0, clamped))
    return _wilson_bounds(clamped, n)


def newcombe_diff(
    p_b: float,
    lo_b: float,
    hi_b: float,
    p_c: float,
    lo_c: float,
    hi_c: float,
    delta: float,
) -> tuple[float, float]:
    """Newcombe (1998) method 10 interval for ``delta = p_c - p_b``.

    The lower bound subtracts the candidate's lower Wilson distance combined
    with the baseline's upper distance; the upper bound adds the candidate's
    upper distance combined with the baseline's lower distance.
    """
    ci_low = delta - math.sqrt((p_c - lo_c) ** 2 + (hi_b - p_b) ** 2)
    ci_high = delta + math.sqrt((hi_c - p_c) ** 2 + (p_b - lo_b) ** 2)
    return (ci_low, ci_high)


def paired_diff_ci(task_deltas: Sequence[float]) -> tuple[float, float]:
    """Wilson-regularized paired difference CI for per-task rate deltas in ``[-1, 1]``."""
    if not task_deltas:
        return (0.0, 0.0)
    clamped: list[float] = []
    for raw in task_deltas:
        if (
            isinstance(raw, bool)
            or not isinstance(raw, (int, float))
            or not math.isfinite(float(raw))
        ):
            raise ValueError(f"task_deltas values must be finite numbers in [-1, 1], got {raw!r}")
        val = float(raw)
        if val < -1.0 - 1e-12 or val > 1.0 + 1e-12:
            raise ValueError(f"task_deltas values must be in [-1, 1], got {raw!r}")
        clamped.append(min(1.0, max(-1.0, val)))

    z2 = Z_95 * Z_95
    n_adj = len(clamped) + z2
    mean_adj = sum(clamped) / n_adj
    sq_adj = (sum(d * d for d in clamped) + z2) / n_adj
    var_adj = max(0.0, sq_adj - mean_adj * mean_adj)
    halfwidth = Z_95 * math.sqrt(var_adj / n_adj)
    return (max(-1.0, mean_adj - halfwidth), min(1.0, mean_adj + halfwidth))


def exact_binomial_two_sided(b: int, c: int) -> float:
    """Two-sided exact binomial p-value for discordant pair counts ``b`` and ``c``.

    Under the null the discordant pairs split evenly; the p-value doubles the
    lower tail of Binomial(b + c, 0.5) at min(b, c) and is capped at 1.0. Zero
    discordant pairs carry no evidence and return 1.0.
    """
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2.0 * tail)


def _validate_pass_k_args(c: int, n: int, k: int) -> None:
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (c, n, k)):
        raise ValueError("c, n, and k must be integers")
    if n <= 0 or c < 0 or c > n or k < 1 or k > n:
        raise ValueError(
            f"invalid pass@k/pass^k arguments: c={c}, n={n}, k={k} "
            "(require n > 0, 0 <= c <= n, 1 <= k <= n)",
        )


def pass_hat_k(c: int, n: int, k: int) -> float:
    """Unbiased pass^k: probability all ``k`` draws without replacement succeed."""
    _validate_pass_k_args(c, n, k)
    if c < k:
        return 0.0
    return math.comb(c, k) / math.comb(n, k)


def pass_at_k(c: int, n: int, k: int) -> float:
    """Unbiased pass@k: probability at least one of ``k`` draws succeeds."""
    _validate_pass_k_args(c, n, k)
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def _evaluated_config_key(record: EvidenceRecord) -> tuple[object, ...]:
    return (
        record.benchmark_id,
        record.benchmark_version,
        record.slice_id,
        record.adapter_id,
        record.harness_kind,
        record.harness_version,
        record.model_id,
        record.runtime_id,
        record.runtime_version,
        record.runtime_config_hash,
        record.agent_id,
        record.provider_id,
        record.provider_config_hash,
        record.judge_model_id,
    )


def _attempt_identity_key(
    record: EvidenceRecord,
    *,
    scope_by_config: bool = True,
) -> tuple[object, ...]:
    task_key = record.instance_id or record.task_id
    launch_part: tuple[object, ...] = (
        ("physical", record.physical_launch_id)
        if record.physical_launch_id is not None
        else ("run", record.run_id, record.logical_attempt_number)
    )
    if scope_by_config:
        return (_evaluated_config_key(record), task_key, launch_part)
    return (task_key, launch_part)


def attempt_launch_key(
    record: EvidenceRecord,
    *,
    scope_by_config: bool = True,
) -> str:
    """Return a deterministic collision-resistant key for one distinct launch."""
    key = _attempt_identity_key(record, scope_by_config=scope_by_config)
    canonical = json.dumps(key, separators=(",", ":"), ensure_ascii=True)
    return f"sha256:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


def deduplicate_attempt_records(
    records: Sequence[EvidenceRecord],
    *,
    scope_by_config: bool = True,
) -> tuple[list[EvidenceRecord], tuple[str, ...]]:
    """Collapse exact replayed rows and isolate conflicting duplicate launch keys."""
    first_seen: dict[tuple[object, ...], EvidenceRecord] = {}
    ordered_keys: list[tuple[object, ...]] = []
    conflicted_keys: set[tuple[object, ...]] = set()
    conflicted_tasks: set[str] = set()
    for record in records:
        key = _attempt_identity_key(record, scope_by_config=scope_by_config)
        existing = first_seen.get(key)
        if existing is None:
            first_seen[key] = record
            ordered_keys.append(key)
            continue
        if record == existing:
            continue
        conflicted_keys.add(key)
        conflicted_tasks.add(record.instance_id or record.task_id)
    deduped = [first_seen[k] for k in ordered_keys if k not in conflicted_keys]
    return deduped, tuple(sorted(conflicted_tasks))


def aggregate_pass_hat_k(
    records: Sequence[EvidenceRecord],
    *,
    ks: Sequence[int] | None = None,
    prepared: object | None = None,
) -> dict[int, tuple[float, int]]:
    """Average ``pass^k`` across per-instance tasks with at least ``k`` eligible attempts.

    Whole-slice and BFCL category aggregate records are excluded so separate
    aggregate slice or category rows are never treated as repeated attempts of
    a single task.
    """
    from bencheval.evidence import eligible_for_pass_at_k
    from bencheval.score_summary import (
        PreparedEvidencePopulation,
        is_non_instance_aggregate_record,
    )

    if isinstance(prepared, PreparedEvidencePopulation) and prepared.scope_by_config:
        if prepared.conflicts:
            raise EvidenceValidationError(
                "conflicting duplicate attempt records for task(s): "
                f"{', '.join(prepared.conflicts)}",
            )
        eligible = list(prepared.eligible_per_instance_records)
    else:
        deduped, conflicts = deduplicate_attempt_records(records, scope_by_config=True)
        if conflicts:
            raise EvidenceValidationError(
                f"conflicting duplicate attempt records for task(s): {', '.join(conflicts)}",
            )
        eligible = [
            r
            for r in deduped
            if eligible_for_pass_at_k(r) and not is_non_instance_aggregate_record(r)
        ]
    if not eligible:
        return {}
    by_task: dict[tuple[tuple[object, ...], str], tuple[int, int]] = {}
    for record in eligible:
        group_key = (_evaluated_config_key(record), record.instance_id or record.task_id)
        c, n = by_task.get(group_key, (0, 0))
        by_task[group_key] = (c + (1 if record.primary_pass else 0), n + 1)

    max_n = max(n for _, n in by_task.values())
    if ks is None:
        target_ks = list(range(1, max_n + 1))
    else:
        validated: list[int] = []
        for k in ks:
            if isinstance(k, bool) or not isinstance(k, int) or k < 1:
                raise ValueError(f"k values must be positive integers, got {k!r}")
            validated.append(k)
        target_ks = sorted(set(validated))

    out: dict[int, tuple[float, int]] = {}
    for k in target_ks:
        vals = [pass_hat_k(c, n, k) for c, n in by_task.values() if n >= k]
        if vals:
            out[k] = (sum(vals) / len(vals), len(vals))
    return out


def _require_non_neg_int(value: int, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    return value


def horowitz_manski_rate_bounds(
    successes: int,
    missing: int,
    planned_total: int,
) -> tuple[float, float]:
    """Deterministic finite-population Horowitz–Manski worst-case rate bounds.

    For a fixed set of ``planned_total > 0`` equally weighted binary items with
    ``successes`` observed passes and ``missing`` unresolved outcomes, every
    possible binary completion yields a success fraction inside
    ``[successes / planned_total, (successes + missing) / planned_total]``.
    """
    if isinstance(planned_total, bool) or not isinstance(planned_total, int) or planned_total <= 0:
        raise ValueError(f"planned_total must be a positive integer, got {planned_total!r}")
    s = _require_non_neg_int(successes, name="successes")
    m = _require_non_neg_int(missing, name="missing")
    if s + m > planned_total:
        raise ValueError(f"successes ({s}) + missing ({m}) exceeds planned_total ({planned_total})")
    return (s / planned_total, (s + m) / planned_total)


def horowitz_manski_diff_bounds(
    left_successes: int,
    left_missing: int,
    right_successes: int,
    right_missing: int,
    planned_total: int,
) -> tuple[float, float]:
    """Logical worst-case bounds on ``right_rate - left_rate`` over a fixed target set."""
    left_lo, left_hi = horowitz_manski_rate_bounds(left_successes, left_missing, planned_total)
    right_lo, right_hi = horowitz_manski_rate_bounds(right_successes, right_missing, planned_total)
    return (right_lo - left_hi, right_hi - left_lo)


def format_exact_p_value(p: float | None) -> str:
    """Format an unrounded p-value without flattening tiny nonzero values to 0.0."""
    if p is None:
        return "undefined"
    if 0.0 < p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.6g}"


__all__ = [
    "Z_95",
    "aggregate_pass_hat_k",
    "attempt_launch_key",
    "deduplicate_attempt_records",
    "exact_binomial_two_sided",
    "format_exact_p_value",
    "horowitz_manski_diff_bounds",
    "horowitz_manski_rate_bounds",
    "newcombe_diff",
    "paired_diff_ci",
    "pass_at_k",
    "pass_hat_k",
    "wilson",
    "wilson_rate",
]
