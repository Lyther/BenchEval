"""Typed loader and token cost estimation helpers for ``config/pricing/*.yaml``."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bencheval.exceptions import BenchEvalError
from bencheval.models import ModelFamily
from bencheval.paths import repo_root as default_repo_root

if TYPE_CHECKING:
    from bencheval.evidence import EvidenceRecord

CostBasis = Literal[
    "provider_reported",
    "reference_rate_estimate",
    "partial_provider_reported",
    "partial_reference_estimate",
    "mixed",
    "unavailable",
]
_DATED_PRICING_FILE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.yaml$")
_MTOK = Decimal(1_000_000)


@dataclass(frozen=True, slots=True)
class CostEstimate:
    """Explicit cost estimate and token breakdown for one or more evidence rows."""

    estimated_usd: float | None
    basis: CostBasis
    pricing_version: str | None
    prompt_tokens: int
    visible_completion_tokens: int
    output_tokens_billed: int
    unattributed_tokens: int
    total_tokens: int
    priced_records: int
    unpriced_records: int


class ModelPrice(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    input_usd_per_mtok: Decimal | None
    output_usd_per_mtok: Decimal | None


class PricingSheet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    providers: dict[str, list[ModelPrice]]

    def lookup(self, family: str | ModelFamily, model_id: str) -> ModelPrice | None:
        key = str(family)
        rows = self.providers.get(key)
        if rows is None:
            return None
        for mp in rows:
            if mp.id == model_id:
                return mp
        return None

    def lookup_by_model(self, model_id: str) -> tuple[str, ModelPrice] | None:
        """Find a model price entry across all provider sections by exact id or stripped prefix."""
        if not model_id:
            return None
        for family, rows in self.providers.items():
            for mp in rows:
                if mp.id == model_id:
                    return family, mp
        if "/" in model_id:
            short = model_id.split("/", 1)[1]
            if short:
                for family, rows in self.providers.items():
                    for mp in rows:
                        if mp.id == short:
                            return family, mp
        return None

    def estimate(
        self,
        family: str | ModelFamily,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
    ) -> Decimal | None:
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("token counts must be non-negative")
        mp = self.lookup(family, model_id)
        if mp is None:
            return None
        if mp.input_usd_per_mtok is None or mp.output_usd_per_mtok is None:
            return None
        mtok = Decimal(1_000_000)
        return (
            Decimal(input_tokens) * mp.input_usd_per_mtok / mtok
            + Decimal(output_tokens) * mp.output_usd_per_mtok / mtok
        )


def _flatten_providers(raw: dict[str, object]) -> dict[str, list[ModelPrice]]:
    out: dict[str, list[ModelPrice]] = {}
    for family, blob in raw.items():
        if not isinstance(blob, dict) or "models" not in blob:
            raise BenchEvalError(
                f"pricing: provider {family!r} must be a mapping with a 'models' list",
            )
        models_raw = blob["models"]
        if not isinstance(models_raw, list):
            raise BenchEvalError(f"pricing: provider {family!r} 'models' must be a list")
        models: list[ModelPrice] = []
        for m in models_raw:
            try:
                models.append(ModelPrice.model_validate(m))
            except ValidationError as e:
                raise BenchEvalError(f"pricing: invalid model entry: {e}") from e
        out[family] = models
    return out


def _coerce_version_str(value: object) -> str:
    if isinstance(value, str):
        return value
    raise BenchEvalError("pricing: version must be a string (YYYY-MM-DD)")


def _parse_pricing_text(text: str, *, source: str = "pricing.yaml") -> PricingSheet:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise BenchEvalError(f"pricing ({source}): invalid YAML: {e}") from e
    if not isinstance(data, dict):
        raise BenchEvalError("pricing: pricing YAML must be a mapping at top level")
    extra = set(data.keys()) - {"version", "providers"}
    if extra:
        raise BenchEvalError(f"pricing: unknown top-level keys: {sorted(extra)}")
    if "version" not in data or "providers" not in data:
        raise BenchEvalError("pricing: pricing YAML must contain version and providers")
    version_raw = data["version"]
    version = _coerce_version_str(version_raw)
    providers_raw = data["providers"]
    if not isinstance(providers_raw, dict):
        raise BenchEvalError("pricing: providers must be a mapping")
    flat = _flatten_providers(providers_raw)
    try:
        return PricingSheet(version=version, providers=flat)
    except ValidationError as e:
        raise BenchEvalError(f"pricing: invalid pricing sheet: {e}") from e


def load_pricing(path: Path | str) -> PricingSheet:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as e:
        raise BenchEvalError(f"pricing: cannot read {p}: {e}") from e
    return _parse_pricing_text(text, source=str(p))


def default_pricing_path(repo_root: Path | str | None = None) -> Path | None:
    """Return the newest dated ``YYYY-MM-DD.yaml`` file under ``config/pricing/``."""
    root = Path(repo_root) if repo_root is not None else default_repo_root()
    pricing_dir = root / "config" / "pricing"
    if not pricing_dir.is_dir():
        return None
    candidates = [
        p
        for p in pricing_dir.iterdir()
        if p.is_file() and _DATED_PRICING_FILE_RE.fullmatch(p.name) is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.name)


def load_default_pricing(repo_root: Path | str | None = None) -> PricingSheet | None:
    """Load the newest dated pricing sheet under ``config/pricing/``, or None if absent."""
    path = default_pricing_path(repo_root)
    return load_pricing(path) if path is not None else None


def _nonneg_token(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0
    return value


def extract_token_accounting(
    token_usage: Mapping[str, int] | None,
) -> tuple[int, int, int, int, int]:
    """Return ``(prompt_tokens, visible_completion, output_billed, unattributed, total_tokens)``.

    Any gap where ``total_tokens > prompt_tokens + visible_completion_tokens`` (e.g.
    reasoning/thinking tokens billed as output) is surfaced as ``unattributed_tokens``
    and included in ``output_tokens_billed``.
    """
    if not token_usage:
        return (0, 0, 0, 0, 0)
    prompt = _nonneg_token(
        token_usage["prompt_tokens"]
        if "prompt_tokens" in token_usage
        else token_usage.get("input_tokens"),
    )
    visible_comp = _nonneg_token(
        token_usage["completion_tokens"]
        if "completion_tokens" in token_usage
        else token_usage.get("output_tokens"),
    )
    raw_total = _nonneg_token(token_usage.get("total_tokens"))
    reported_sum = prompt + visible_comp
    if raw_total > reported_sum:
        unattributed = raw_total - reported_sum
        total = raw_total
    else:
        unattributed = 0
        total = max(raw_total, reported_sum)
    output_billed = visible_comp + unattributed
    return (prompt, visible_comp, output_billed, unattributed, total)


def has_incomplete_aggregate_token_usage(
    record: EvidenceRecord,
    effective_usage: Mapping[str, int] | None = None,
) -> bool:
    """Return True when an aggregate record's token usage covers only a subset of items."""
    if effective_usage is None:
        from bencheval.evidence import extract_record_token_usage

        effective_usage, _ = extract_record_token_usage(record)
    meta = record.adapter_metadata if isinstance(record.adapter_metadata, Mapping) else {}
    if meta.get("hle_token_usage_coverage") in {"partial", "none"}:
        return True
    native = record.native_score if isinstance(record.native_score, Mapping) else {}
    raw_total = native.get("total")
    if isinstance(raw_total, int) and not isinstance(raw_total, bool) and raw_total > 0:
        for count_key in (
            "usable_usage_row_count",
            "prompt_tokens_row_count",
            "completion_tokens_row_count",
        ):
            cnt = native.get(count_key)
            if isinstance(cnt, int) and not isinstance(cnt, bool) and cnt < raw_total:
                return True
        if effective_usage and "total_tokens" in effective_usage:
            t_cnt = native.get("total_tokens_row_count")
            if isinstance(t_cnt, int) and not isinstance(t_cnt, bool) and t_cnt < raw_total:
                return True
        raw_present = meta.get("hle_usage_rows_present")
        if (
            isinstance(raw_present, str)
            and raw_present.strip().isdigit()
            and int(raw_present.strip()) < raw_total
        ):
            return True
    return False


def has_unmetered_judge_usage(record: EvidenceRecord) -> bool:
    """Return True when a separately dispatched judge phase lacks token/cost metering."""
    meta = record.adapter_metadata if isinstance(record.adapter_metadata, Mapping) else {}
    native = record.native_score if isinstance(record.native_score, Mapping) else {}
    if (
        meta.get("hle_token_usage_scope") == "prediction_only_judge_unmetered"
        or native.get("token_usage_scope") == "prediction_only_judge_unmetered"
    ):
        return True
    is_hle = (
        record.adapter_id == "hle"
        or record.benchmark_id == "hle"
        or meta.get("adapter_id") == "hle"
        or record.harness_kind == "hle-native"
        or meta.get("harness_kind") == "hle-native"
    )
    if not is_hle:
        return False
    if meta.get("hle_judge_launched") == "false" or native.get("judge_launched") is False:
        return False
    return bool(
        meta.get("hle_judge_launched") == "true"
        or native.get("judge_launched") is True
        or record.judge_model_id
        or meta.get("effective_judge_model_id")
        or native.get("effective_judge_model_id")
        or isinstance(native.get("total"), int)
    )


def _record_cost_decimal(
    record: EvidenceRecord,
    sheet: PricingSheet | None,
) -> tuple[Decimal | None, CostBasis, tuple[int, int, int, int, int]]:
    from bencheval.evidence import extract_record_token_usage

    effective_usage, native_cost = extract_record_token_usage(record)
    accounting = extract_token_accounting(effective_usage)
    prompt, _, output_billed, _, _ = accounting
    reported_unavailable = record.adapter_metadata.get("reported_cost_usd") == "unavailable"
    effective_cost = (
        record.cost_usd
        if record.cost_usd > 0.0
        else (native_cost if native_cost is not None and native_cost > 0.0 else 0.0)
    )
    if effective_cost > 0.0 and not reported_unavailable:
        return Decimal(str(effective_cost)), "provider_reported", accounting
    if has_incomplete_aggregate_token_usage(record, effective_usage):
        return None, "unavailable", accounting
    if sheet is not None and (prompt > 0 or output_billed > 0):
        candidates: list[str] = [record.model_id]
        api_model = record.adapter_metadata.get("api_model")
        if isinstance(api_model, str) and api_model and api_model not in candidates:
            candidates.append(api_model)
        for cand in candidates:
            found = sheet.lookup_by_model(cand)
            if found is None:
                continue
            _, mp = found
            if mp.input_usd_per_mtok is None or mp.output_usd_per_mtok is None:
                continue
            dec = (
                Decimal(prompt) * mp.input_usd_per_mtok / _MTOK
                + Decimal(output_billed) * mp.output_usd_per_mtok / _MTOK
            )
            row_basis: CostBasis = (
                "partial_reference_estimate"
                if has_unmetered_judge_usage(record)
                else "reference_rate_estimate"
            )
            return dec, row_basis, accounting
    return None, "unavailable", accounting


def estimate_record_cost(
    record: EvidenceRecord,
    sheet: PricingSheet | None = None,
) -> CostEstimate:
    """Compute an explicit cost estimate for one evidence row without mutating ``cost_usd``."""
    dec, basis, (prompt, vis_comp, out_billed, unattr, total) = _record_cost_decimal(record, sheet)
    return CostEstimate(
        estimated_usd=round(float(dec), 8) if dec is not None else None,
        basis=basis,
        pricing_version=(
            sheet.version
            if basis in ("reference_rate_estimate", "partial_reference_estimate")
            and sheet is not None
            else None
        ),
        prompt_tokens=prompt,
        visible_completion_tokens=vis_comp,
        output_tokens_billed=out_billed,
        unattributed_tokens=unattr,
        total_tokens=total,
        priced_records=1 if dec is not None else 0,
        unpriced_records=0 if dec is not None else 1,
    )


def estimate_records_cost(
    records: Sequence[EvidenceRecord],
    sheet: PricingSheet | None = None,
) -> CostEstimate:
    """Aggregate token accounting and reference/provider cost across evidence rows."""
    if not records:
        return CostEstimate(
            estimated_usd=None,
            basis="unavailable",
            pricing_version=None,
            prompt_tokens=0,
            visible_completion_tokens=0,
            output_tokens_billed=0,
            unattributed_tokens=0,
            total_tokens=0,
            priced_records=0,
            unpriced_records=0,
        )

    prompt_sum = 0
    vis_comp_sum = 0
    out_billed_sum = 0
    unattr_sum = 0
    total_sum = 0
    provider_cnt = 0
    ref_cnt = 0
    partial_ref_cnt = 0
    unpriced_cnt = 0
    total_dec = Decimal(0)

    for record in records:
        dec, row_basis, (p, vc, ob, ua, tt) = _record_cost_decimal(record, sheet)
        prompt_sum += p
        vis_comp_sum += vc
        out_billed_sum += ob
        unattr_sum += ua
        total_sum += tt
        if row_basis == "provider_reported" and dec is not None:
            provider_cnt += 1
            total_dec += dec
        elif row_basis == "reference_rate_estimate" and dec is not None:
            ref_cnt += 1
            total_dec += dec
        elif row_basis == "partial_reference_estimate" and dec is not None:
            partial_ref_cnt += 1
            total_dec += dec
        else:
            unpriced_cnt += 1

    priced_cnt = provider_cnt + ref_cnt + partial_ref_cnt
    if priced_cnt == 0:
        basis: CostBasis = "unavailable"
        estimated: float | None = None
        pricing_version: str | None = None
    else:
        estimated = round(float(total_dec), 8)
        if unpriced_cnt > 0:
            basis = (
                "partial_provider_reported"
                if (ref_cnt == 0 and partial_ref_cnt == 0)
                else "partial_reference_estimate"
            )
        elif partial_ref_cnt > 0:
            basis = "partial_reference_estimate"
        elif provider_cnt > 0 and ref_cnt == 0:
            basis = "provider_reported"
        elif ref_cnt > 0 and provider_cnt == 0:
            basis = "reference_rate_estimate"
        else:
            basis = "mixed"
        pricing_version = (
            sheet.version if (ref_cnt + partial_ref_cnt) > 0 and sheet is not None else None
        )

    return CostEstimate(
        estimated_usd=estimated,
        basis=basis,
        pricing_version=pricing_version,
        prompt_tokens=prompt_sum,
        visible_completion_tokens=vis_comp_sum,
        output_tokens_billed=out_billed_sum,
        unattributed_tokens=unattr_sum,
        total_tokens=total_sum,
        priced_records=priced_cnt,
        unpriced_records=unpriced_cnt,
    )


__all__ = [
    "CostBasis",
    "CostEstimate",
    "ModelPrice",
    "PricingSheet",
    "default_pricing_path",
    "estimate_record_cost",
    "estimate_records_cost",
    "extract_token_accounting",
    "has_incomplete_aggregate_token_usage",
    "has_unmetered_judge_usage",
    "load_default_pricing",
    "load_pricing",
]
