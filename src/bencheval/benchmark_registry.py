"""External benchmark catalog loader."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from bencheval.exceptions import BenchEvalError
from bencheval.paths import repo_root as _repo_root

BenchmarkCategory = Literal[
    "agentic_terminal",
    "coding",
    "cybersecurity",
    "data_science",
    "general_agent",
    "long_context",
    "ml_research",
    "multimodal",
    "os_desktop",
    "reasoning",
    "safety",
    "tool_use",
    "web_agent",
]

BenchmarkTier = Literal["calibration", "stretch", "reference_only"]
BenchmarkAdapterStatus = Literal[
    "adapter_pending",
    "cataloged",
    "manifest_available",
    "unverified",
]
BenchmarkBackend = Literal["inspect", "harbor", "external"]
BenchmarkProfile = Literal["E3", "E4"]
ContaminationRisk = Literal["low", "medium", "high", "unknown"]

_KEY_SEPARATOR_RE = re.compile(r"[\s_-]+")

# Immutable identity pins: digests are "sha256:<64 lowercase hex>" (the repo's
# hash-label idiom), git/HF revisions are full 40-hex commits.
_SHA256_PIN_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_GIT_COMMIT_PIN = r"^[0-9a-f]{40}$"


def _validate_pinned_files(files: dict[str, str]) -> dict[str, str]:
    for relpath, digest in files.items():
        if not relpath or relpath.startswith("/") or ".." in relpath.split("/"):
            raise ValueError(f"identity files key {relpath!r} must be a safe relative path")
        if not _SHA256_PIN_RE.fullmatch(digest):
            raise ValueError(
                f"identity files digest for {relpath!r} must be sha256:<64 lowercase hex>",
            )
    return files


class HfDatasetSnapshotIdentity(BaseModel):
    """Pin for a Hugging Face dataset snapshot (repo + revision + file digests)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["hf-dataset-snapshot"]
    repo: str = Field(min_length=1)
    revision: str = Field(pattern=_GIT_COMMIT_PIN)
    files: dict[str, str] = Field(min_length=1)

    @model_validator(mode="after")
    def _files_are_sha256_pins(self) -> Self:
        _validate_pinned_files(self.files)
        return self


class InspectEvalsCsvIdentity(BaseModel):
    """Pin for an inspect-evals CSV-backed task (dist + eval metadata + CSV bytes)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["inspect-evals-csv"]
    package: str = Field(min_length=1)
    package_version: str = Field(min_length=1)
    eval_version: str = Field(min_length=1)
    dataset_url: str = Field(min_length=1)
    sha256: str = Field(pattern=_SHA256_PIN_RE.pattern)


class BfclPopulationPin(BaseModel):
    """Trusted candidate universe of one pinned question file: id count and digest.

    ``ids_sha256`` is sha256 over the sorted unique ids joined by newlines (with
    a trailing newline). It is derived from the pinned file bytes, so a
    selection record's candidate pool can be checked against reviewed catalog
    data instead of against itself.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    count: int = Field(ge=1)
    ids_sha256: str = Field(pattern=_SHA256_PIN_RE.pattern)


class BfclPackageDataIdentity(BaseModel):
    """Pin for BFCL package data files inside the installed ``bfcl-eval`` dist."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["bfcl-package-data"]
    bfcl_eval_version: str = Field(min_length=1)
    upstream_commit: str = Field(pattern=_GIT_COMMIT_PIN)
    files: dict[str, str] = Field(min_length=1)
    # Optional per-question-file population anchors; keys must be pinned files.
    # Not part of the benchmark version digest (``combined_data_sha256`` covers
    # ``files`` only), so adding anchors never moves an admitted identity.
    populations: dict[str, BfclPopulationPin] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _files_are_sha256_pins(self) -> Self:
        _validate_pinned_files(self.files)
        unpinned = sorted(set(self.populations) - set(self.files))
        if unpinned:
            raise ValueError(f"identity populations name unpinned files: {unpinned}")
        return self


class BfclDerivedDataRef(BaseModel):
    """Catalog reference for the single BFCL derived-data diagnostic benchmark.

    It names the pinned source benchmark, the study that declares the
    transform and population, and the transform version; the content-bound
    derived identity itself is materialized per run and retained in proof.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["bfcl-derived-ref"]
    source_benchmark_id: str = Field(min_length=1)
    study_id: str = Field(min_length=1)
    transform_id: Literal["bfcl-tool-order"]
    transform_version: Literal["1"]


BenchmarkIdentity = Annotated[
    HfDatasetSnapshotIdentity
    | InspectEvalsCsvIdentity
    | BfclPackageDataIdentity
    | BfclDerivedDataRef,
    Field(discriminator="kind"),
]


class BenchmarkEntry(BaseModel):
    """Catalog metadata for one public benchmark family."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str = Field(min_length=1)
    aliases: tuple[str, ...] = Field(default_factory=tuple)
    category: BenchmarkCategory
    tier: BenchmarkTier
    adapter_status: BenchmarkAdapterStatus
    recommended_backend: BenchmarkBackend
    recommended_profile: BenchmarkProfile
    task_count: int | None = Field(default=None, ge=1)
    public_indexed: bool
    contamination_risk: ContaminationRisk
    single_mode_required: bool
    source_url: str | None = Field(default=None, min_length=1)
    notes: str = Field(min_length=1)
    # Config-driven benchmark-to-adapter binding. The adapter implementation, not
    # benchmark YAML, declares the official runner family so config cannot silently
    # insert a behavior-changing harness layer.
    adapter_id: str | None = Field(default=None, min_length=1)
    executable: bool = False
    # Optional immutable identity pin for the benchmark's dataset/package bytes.
    # Binding an identity is not admission: ``executable`` is unchanged by it.
    identity: BenchmarkIdentity | None = None
    # Bare `bencheval run <benchmark>` resolves to this slice id when set.
    default_slice: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _executable_requires_adapter_binding(self) -> Self:
        if self.executable and not self.adapter_id:
            raise ValueError(
                f"benchmark {self.id!r} is executable but is missing adapter_id",
            )
        return self


class BenchmarkCatalog(BaseModel):
    """Validated catalog of external benchmark support metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int = Field(ge=1)
    benchmarks: tuple[BenchmarkEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids_and_aliases(self) -> Self:
        ids: dict[str, str] = {}
        aliases: dict[str, str] = {}
        for benchmark in self.benchmarks:
            folded_id = _fold_key(benchmark.id)
            if folded_id in ids:
                raise ValueError(f"duplicate benchmark id: {benchmark.id}")
            ids[folded_id] = benchmark.id
        for benchmark in self.benchmarks:
            for alias in benchmark.aliases:
                folded_alias = _fold_key(alias)
                id_owner = ids.get(folded_alias)
                if id_owner is not None and id_owner != benchmark.id:
                    message = (
                        f"benchmark alias {alias!r} for {benchmark.id} conflicts with id {id_owner}"
                    )
                    raise ValueError(
                        message,
                    )
                owner = aliases.get(folded_alias)
                if owner is not None and owner != benchmark.id:
                    raise ValueError(
                        f"duplicate benchmark alias {alias!r}: {owner} and {benchmark.id}",
                    )
                aliases[folded_alias] = benchmark.id
        return self

    def by_id_or_alias(self, key: str) -> BenchmarkEntry:
        folded = _fold_key(key)
        for benchmark in self.benchmarks:
            if _fold_key(benchmark.id) == folded:
                return benchmark
            if any(_fold_key(alias) == folded for alias in benchmark.aliases):
                return benchmark
        raise BenchEvalError(f"benchmark not found: {key}")


ExecutionSupport = Literal["executable_adapter", "manifest_only", "metadata_only"]


@dataclass(frozen=True, slots=True)
class BenchmarkFilter:
    category: BenchmarkCategory | None = None
    tier: BenchmarkTier | None = None
    adapter_status: BenchmarkAdapterStatus | None = None
    execution_support: ExecutionSupport | None = None


def default_benchmarks_path() -> Path:
    return _repo_root() / "config" / "benchmarks.yaml"


def _fold_key(value: str) -> str:
    return _KEY_SEPARATOR_RE.sub("-", value.strip().lower()).strip("-")


@lru_cache(maxsize=4)
def _load_benchmark_catalog_cached(
    catalog_path_str: str,
    mtime_ns: int,
    size: int,
) -> BenchmarkCatalog:
    del mtime_ns, size
    catalog_path = Path(catalog_path_str)
    try:
        raw = yaml.safe_load(catalog_path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as e:
        raise BenchEvalError(f"cannot decode benchmark catalog {catalog_path} as UTF-8: {e}") from e
    except OSError as e:
        raise BenchEvalError(f"cannot read benchmark catalog {catalog_path}: {e}") from e
    except yaml.YAMLError as e:
        raise BenchEvalError(f"{catalog_path.name}: invalid YAML: {e}") from e
    try:
        return BenchmarkCatalog.model_validate(raw)
    except ValidationError as e:
        raise BenchEvalError(f"{catalog_path.name}: {e}") from e


def clear_benchmark_catalog_cache() -> None:
    _load_benchmark_catalog_cached.cache_clear()


def load_benchmark_catalog(path: Path | None = None) -> BenchmarkCatalog:
    catalog_path = path or default_benchmarks_path()
    try:
        resolved = catalog_path.resolve()
        st = resolved.stat()
    except OSError as e:
        raise BenchEvalError(f"cannot read benchmark catalog {catalog_path}: {e}") from e
    return _load_benchmark_catalog_cached(str(resolved), st.st_mtime_ns, st.st_size)


def execution_support_label(entry: BenchmarkEntry) -> str:
    """Whether catalog metadata implies a runnable control-plane adapter.

    Config-driven: a benchmark is ``executable_adapter`` iff its catalog entry sets
    ``executable: true`` (which the model validator requires be paired with an
    ``adapter_id``). No benchmark IDs are hard-coded here.
    """
    if entry.executable:
        return "executable_adapter"
    if entry.adapter_status == "manifest_available":
        return "manifest_only"
    return "metadata_only"


def filter_benchmarks(
    catalog: BenchmarkCatalog,
    filters: BenchmarkFilter,
) -> tuple[BenchmarkEntry, ...]:
    entries = catalog.benchmarks
    if filters.category is not None:
        entries = tuple(b for b in entries if b.category == filters.category)
    if filters.tier is not None:
        entries = tuple(b for b in entries if b.tier == filters.tier)
    if filters.adapter_status is not None:
        entries = tuple(b for b in entries if b.adapter_status == filters.adapter_status)
    if filters.execution_support is not None:
        entries = tuple(
            b for b in entries if execution_support_label(b) == filters.execution_support
        )
    return tuple(sorted(entries, key=lambda b: b.id))
