"""Shared reject rules for provisional / uncaptured provenance labels."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from bencheval.evidence import EvidenceRecord

# Placeholder harness labels that adapters historically invented when capture failed.
_FALLBACK_HARNESS_VERSIONS: frozenset[str] = frozenset(
    {
        "swebench-native-smoke",
        "bfcl-native-smoke",
    },
)
_WALL_BUDGET_META_KEYS: tuple[str, ...] = (
    "max_wall_clock_sec_per_instance",
    "max_wall_clock_sec",
)
_WALL_BUDGET_TOL: float = 1e-9


def is_captured_axis(value: str | None) -> bool:
    """True when a provenance axis is a nonempty stripped string."""
    return isinstance(value, str) and bool(value.strip())


def is_provisional_benchmark_version(version: str | None) -> bool:
    if not is_captured_axis(version):
        return False
    assert version is not None
    return version.strip().startswith(("provisional:", "provisional/"))


def is_uncaptured_harness_version(version: str | None) -> bool:
    """True for a placeholder or mutable identity, not an installed clean revision."""
    if not is_captured_axis(version):
        return False
    assert version is not None
    marker = version.strip()
    if marker in _FALLBACK_HARNESS_VERSIONS:
        return True
    if marker.endswith("-dirty"):
        # A dirty worktree's executed bytes are not identified by the stamped
        # revision (in-checkout dependencies can differ); dirty checkouts are
        # diagnostic-only, never native/live proof.
        return True
    return marker.endswith("-smoke") and "native" in marker


def is_captured_harness_version(version: str | None) -> bool:
    """True when harness_version is a nonempty, source-owned revision (not fallback)."""
    if not is_captured_axis(version):
        return False
    return not is_uncaptured_harness_version(version)


def _parse_positive_wall_seconds(raw: object) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, str):
        return None
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        value = float(stripped)
    except ValueError:
        return None
    if not math.isfinite(value) or value <= 0.0:
        return None
    return value


def configured_wall_budget_validity_reasons(
    baseline: Sequence[EvidenceRecord],
    current: Sequence[EvidenceRecord],
) -> tuple[list[str], list[str]]:
    """Validate configured wall-clock budget metadata across compared runs.

    Compares ``max_wall_clock_sec_per_instance`` and ``max_wall_clock_sec``
    numerically. Rejects malformed/non-positive values, intra-run mixed capture
    or drift, one-sided capture, and cross-side mismatches. When neither side
    captured either configured wall limit (legacy historical evidence), returns
    zero blocking reasons with an explicit ``configured_wall_budget_uncaptured``
    caveat.
    """
    reasons: list[str] = []
    caveats: list[str] = []
    any_captured = False

    for key in _WALL_BUDGET_META_KEYS:
        side_values: dict[str, float | None] = {}
        side_failed = False

        for side_name, side_rows in (("baseline", baseline), ("current", current)):
            parsed: list[float] = []
            missing = 0
            malformed = False
            for row in side_rows:
                meta = row.adapter_metadata if isinstance(row.adapter_metadata, Mapping) else {}
                if key not in meta:
                    missing += 1
                    continue
                val = _parse_positive_wall_seconds(meta[key])
                if val is None:
                    malformed = True
                    break
                parsed.append(val)

            if malformed:
                reasons.append(f"configured {key} must be a positive finite number across all rows")
                side_failed = True
                any_captured = True
                break
            if parsed and missing:
                reasons.append(
                    f"configured {key} must be consistently captured across all {side_name} rows",
                )
                side_failed = True
                any_captured = True
                continue
            if parsed:
                any_captured = True
                if max(parsed) - min(parsed) > _WALL_BUDGET_TOL:
                    reasons.append(f"configured {key} must be constant within {side_name}")
                    side_failed = True
                    continue
                side_values[side_name] = parsed[0]
            else:
                side_values[side_name] = None

        if side_failed:
            continue

        base_val = side_values["baseline"]
        cur_val = side_values["current"]
        if (base_val is None) != (cur_val is None):
            reasons.append(
                f"configured {key} must be captured on both baseline and current when present",
            )
        elif (
            base_val is not None
            and cur_val is not None
            and abs(base_val - cur_val) > _WALL_BUDGET_TOL
        ):
            reasons.append(
                f"configured {key} must match across baseline and current "
                f"({base_val:g} vs {cur_val:g})",
            )

    if not any_captured and not reasons:
        caveats.append("configured_wall_budget_uncaptured")
    return reasons, caveats
