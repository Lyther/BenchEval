"""Wilson / Newcombe intervals and pass^k reliability helpers (no scipy)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bencheval.evidence import EvidenceRecord

Z_95 = 1.96


def wilson(k: int, n: int) -> tuple[float, float, float]:
    """Return (p_hat, lo, hi) with p_hat = k/n and (lo, hi) the Wilson score interval."""
    z = Z_95
    z2 = z * z
    denom = n + z2
    center = (k + z2 / 2) / denom
    inner = k * (n - k) / n + z2 / 4 if n else 0.0
    halfwidth = z * math.sqrt(inner) / denom
    lo = center - halfwidth
    hi = center + halfwidth
    p_hat = k / n if n else float("nan")
    return (p_hat, lo, hi)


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


def aggregate_pass_hat_k(
    records: Sequence[EvidenceRecord],
    *,
    ks: Sequence[int] | None = None,
) -> dict[int, tuple[float, int]]:
    """Average ``pass^k`` across tasks with at least ``k`` eligible attempts."""
    from bencheval.evidence import eligible_for_pass_at_k

    eligible = [r for r in records if eligible_for_pass_at_k(r)]
    if not eligible:
        return {}
    by_task: dict[str, tuple[int, int]] = {}
    for record in eligible:
        key = record.instance_id or record.task_id
        c, n = by_task.get(key, (0, 0))
        by_task[key] = (c + (1 if record.primary_pass else 0), n + 1)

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


__all__ = [
    "Z_95",
    "aggregate_pass_hat_k",
    "exact_binomial_two_sided",
    "newcombe_diff",
    "pass_at_k",
    "pass_hat_k",
    "wilson",
]
