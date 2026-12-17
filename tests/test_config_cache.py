"""Config loader caches and planner hot-path reuse."""

from __future__ import annotations

import time
from pathlib import Path

from bencheval.benchmark_plan import _slice_lookup_index, clear_plan_cache, plan_control_plane
from bencheval.benchmark_registry import load_benchmark_catalog
from bencheval.config_cache import clear_config_loader_caches


def test_plan_control_plane_reuses_cache_across_calls() -> None:
    clear_config_loader_caches()
    load_benchmark_catalog()
    samples: list[float] = []
    for _ in range(30):
        t0 = time.perf_counter()
        plan_control_plane(
            benchmark_id="bfcl-v4",
            slice_id="smoke-5",
            runtime_id=None,
            model_id="kimi-k2.7-code",
        )
        samples.append((time.perf_counter() - t0) * 1000.0)
    p50 = sorted(samples)[len(samples) // 2]
    assert p50 < 15.0, f"expected cached plan p50 < 15ms, got {p50:.2f}ms"


def test_clear_config_loader_caches_invalidates() -> None:
    clear_config_loader_caches()
    a = load_benchmark_catalog()
    clear_config_loader_caches()
    b = load_benchmark_catalog()
    assert a.schema_version == b.schema_version
    assert len(a.benchmarks) == len(b.benchmarks)


def test_slice_lookup_index_cached_per_slices_dir(tmp_path: Path) -> None:
    clear_plan_cache()
    dir_a = tmp_path / "slices-a"
    dir_b = tmp_path / "slices-b"
    dir_a.mkdir()
    dir_b.mkdir()
    _slice_lookup_index(str(dir_a.resolve()))
    _slice_lookup_index(str(dir_b.resolve()))
    assert _slice_lookup_index.cache_info().currsize == 2


def test_load_model_registry_cached_and_invalidated_on_edit(tmp_path: Path) -> None:
    import os

    from bencheval.model_registry import _load_model_registry_cached, load_model_registry

    clear_config_loader_caches()
    reg_file = tmp_path / "models.yaml"
    reg_file.write_text("models: []\n", encoding="utf-8")
    first = load_model_registry(reg_file)
    second = load_model_registry(reg_file)
    assert first is second
    assert _load_model_registry_cached.cache_info().hits >= 1

    # Bump size and mtime to ensure stat-keyed cache invalidates automatically.
    reg_file.write_text(
        "schema_version: 1\n"
        "models:\n"
        "  - id: demo-model\n"
        "    family: openai\n"
        "    display_name: Demo Model\n"
        "    provider_route: bytellm\n",
        encoding="utf-8",
    )
    st = reg_file.stat()
    os.utime(reg_file, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000))
    third = load_model_registry(reg_file)
    assert len(third.models) == 1

    clear_config_loader_caches()
    assert _load_model_registry_cached.cache_info().currsize == 0
