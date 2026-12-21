"""QA Round 11 remediation regressions (R11-01 / R12-01, R11-02, R11-03).

Covers:
- R11-01 / R12-01: configured wall-clock budget metadata retention across
  Harbor and executor-backed runs, numeric equality checking in model, runtime,
  evidence, and product comparators (rejecting mismatches, intra-run mixed
  capture, one-sided capture, and malformed values while keeping legacy
  uncaptured-on-both-sides evidence backward-compatible with an explicit caveat).
- R11-02: O(N) conflict-diagnostic counting in OperatorOperations.run_detail()
  with replay invariance and distinct conflict retention.
- R11-03: CyberMetric M-AP1 study wording distinguishing 1,188 item-model-arm
  evaluations from 1,259 recorded attempts (32 retried Gemini records).
"""

from __future__ import annotations

import io
import json
import shutil
import time
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from bencheval.application.operations import OperatorOperations
from bencheval.benchmark_plan import plan_control_plane
from bencheval.cli import main as cli_main
from bencheval.config_cache import clear_config_loader_caches
from bencheval.control_plane_executor import execute_control_plane_run
from bencheval.cybermetric_adapter import (
    CACHE_ROOT_ENV,
    CYBERMETRIC_BENCHMARK_ID,
    ChatResponse,
    CybermetricDeadlineError,
)
from bencheval.evidence import EvidenceRecord, read_evidence_jsonl
from bencheval.evidence_compare import compare_evidence_runs
from bencheval.model_compare import assess_model_comparison_validity, compare_model_evidence
from bencheval.product_compare import assess_product_comparison_validity
from bencheval.runtime_compare import assess_runtime_comparison_validity, compare_runtime_evidence
from bencheval.terminal_bench_harbor import HarborCliResult
from tests.specs.test_cybermetric_contracts import _Snapshot

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_record(
    *,
    run_id: str = "run-1",
    task_id: str = "task-1",
    model_id: str = "kimi-k2.7-code",
    runtime_id: str | None = "codex-cli",
    runtime_version: str | None = "0.148.0",
    runtime_config_hash: str | None = "sha256:rt",
    primary_pass: bool = True,
    interpretation_label: str = "model_comparison",
    adapter_metadata: dict[str, str] | None = None,
    native_score: dict[str, object] | None = None,
    failure_class: str | None = None,
    physical_launch_id: str | None = None,
) -> EvidenceRecord:
    return EvidenceRecord(
        run_id=run_id,
        task_id=task_id,
        instance_id=task_id,
        model_id=model_id,
        execution_profile="E2",
        backend="harbor" if runtime_id else "local",
        primary_pass=primary_pass,
        partial_score=1.0 if primary_pass else 0.0,
        latency_sec=1.0,
        cost_usd=0.01,
        benchmark_id="terminal-bench" if runtime_id else "cybermetric-500",
        benchmark_version="terminal-bench@2.1" if runtime_id else "cybermetric-500@32759c2f",
        slice_id="fixed-study",
        adapter_id="terminal-bench-harbor" if runtime_id else "cybermetric",
        harness_kind="harbor" if runtime_id else "cybermetric-native",
        harness_version="harbor@0.17.1" if runtime_id else "cybermetric-evaluator-v1@d73642a3",
        runtime_id=runtime_id,
        runtime_version=runtime_version if runtime_id else None,
        runtime_config_hash=runtime_config_hash if runtime_id else None,
        provider_id="bytellm",
        provider_config_hash="sha256:provider",
        interpretation_label=interpretation_label,
        adapter_metadata=dict(adapter_metadata or {}),
        native_score=native_score,
        failure_class=failure_class,
        physical_launch_id=physical_launch_id,
        created_at=datetime(2026, 12, 21, tzinfo=UTC),
    )


def _run_cli_compare(
    base_path: Path, cur_path: Path, out_path: Path
) -> tuple[int, dict[str, object]]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = cli_main(["compare", str(base_path), str(cur_path), "--output", str(out_path)])
    payload = json.loads(buf.getvalue() or "{}")
    return rc, payload


# --- R11-01 / R12-01: Configured wall-clock budget comparability ---


def test_r11_01_harbor_model_and_runtime_wall_budget_comparability(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path.resolve()
    shutil.copytree(_REPO_ROOT / "config", root / "config")
    monkeypatch.setenv("BENCHEVAL_HOME", str(root))
    slices = root / "config" / "slices"
    base_slice = (slices / "terminal-bench-tier1-one.yaml").read_text(encoding="utf-8")
    runtime_cfg = root / "config" / "runtimes" / "codex-cli.yaml"
    base_runtime = runtime_cfg.read_text(encoding="utf-8")

    def execute_arm(
        label: str,
        *,
        model: str,
        runtime: str,
        wall: int,
        multiplier: int,
        reward: float,
        purpose: str,
    ) -> tuple[list[EvidenceRecord], Path]:
        (slices / "study.yaml").write_text(
            base_slice.replace("tier1-one", "fixed-study")
            .replace("adapter_smoke", purpose)
            .replace("per_instance: 600", f"per_instance: {wall}"),
            encoding="utf-8",
        )
        runtime_cfg.write_text(
            base_runtime.replace(
                "setup_timeout_multiplier: 8", f"setup_timeout_multiplier: {multiplier}"
            ),
            encoding="utf-8",
        )
        clear_config_loader_caches()
        plan = plan_control_plane(
            benchmark_id="terminal-bench",
            slice_id="fixed-study",
            runtime_id=runtime,
            model_id=model,
        )

        def runner(command, *, cwd, timeout_sec):
            del cwd
            assert timeout_sec == wall
            jobs = Path(command[command.index("--jobs-dir") + 1]) / "job" / "fix-git__one"
            jobs.mkdir(parents=True)
            actor = plan.actor_binding_snapshot
            assert actor is not None
            (jobs / "result.json").write_text(
                json.dumps(
                    {
                        "agent_info": {
                            "name": actor.harbor_agent,
                            "version": actor.agent_version_pin,
                        },
                        "verifier_result": {"rewards": {"reward": reward}},
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            return HarborCliResult(0, "", "", 1.0, tuple(command))

        ev_path = root / f"{label}.jsonl"
        execute_control_plane_run(
            plan=plan,
            output_path=ev_path,
            artifacts_dir=root / label,
            harbor_process_runner=runner,
            run_id=f"offline-{label}",
        )
        return read_evidence_jsonl(ev_path), ev_path

    try:
        m_base, m_base_p = execute_arm(
            "m-base",
            model="kimi-k2.7-code",
            runtime="codex-cli",
            wall=600,
            multiplier=8,
            reward=1.0,
            purpose="model_comparison",
        )
        assert m_base[0].adapter_metadata["max_wall_clock_sec_per_instance"] == "600"
        assert m_base[0].adapter_metadata["max_wall_clock_sec"] == "600"

        m_equal, m_equal_p = execute_arm(
            "m-equal",
            model="glm-5.2",
            runtime="codex-cli",
            wall=600,
            multiplier=8,
            reward=0.0,
            purpose="model_comparison",
        )
        m_setup_drift, m_setup_p = execute_arm(
            "m-setup",
            model="glm-5.2",
            runtime="codex-cli",
            wall=600,
            multiplier=2,
            reward=0.0,
            purpose="model_comparison",
        )
        m_wall_drift, m_wall_p = execute_arm(
            "m-wall",
            model="glm-5.2",
            runtime="codex-cli",
            wall=60,
            multiplier=8,
            reward=0.0,
            purpose="model_comparison",
        )

        assert compare_model_evidence(m_base, m_equal).validity.valid is True
        rc_eq, cli_eq = _run_cli_compare(m_base_p, m_equal_p, root / "m-eq.json")
        assert rc_eq == 0 and cli_eq["comparison_valid"] is True

        assert compare_model_evidence(m_base, m_setup_drift).validity.valid is False
        rc_sd, cli_sd = _run_cli_compare(m_base_p, m_setup_p, root / "m-sd.json")
        assert rc_sd == 1 and cli_sd["comparison_valid"] is False

        v_m_wall = compare_model_evidence(m_base, m_wall_drift).validity
        assert v_m_wall.valid is False
        assert any("max_wall_clock_sec_per_instance" in r for r in v_m_wall.reasons)
        rc_mw, cli_mw = _run_cli_compare(m_base_p, m_wall_p, root / "m-mw.json")
        assert rc_mw == 1 and cli_mw["comparison_valid"] is False

        r_base, r_base_p = execute_arm(
            "r-base",
            model="kimi-k2.7-code",
            runtime="codex-cli",
            wall=600,
            multiplier=8,
            reward=1.0,
            purpose="runtime_comparison",
        )
        r_equal, r_equal_p = execute_arm(
            "r-equal",
            model="kimi-k2.7-code",
            runtime="claude-code",
            wall=600,
            multiplier=8,
            reward=0.0,
            purpose="runtime_comparison",
        )
        r_wall_drift, r_wall_p = execute_arm(
            "r-wall",
            model="kimi-k2.7-code",
            runtime="claude-code",
            wall=60,
            multiplier=8,
            reward=0.0,
            purpose="runtime_comparison",
        )

        assert compare_runtime_evidence(r_base, r_equal).validity.valid is True
        rc_req, cli_req = _run_cli_compare(r_base_p, r_equal_p, root / "r-eq.json")
        assert rc_req == 0 and cli_req["comparison_valid"] is True

        v_r_wall = compare_runtime_evidence(r_base, r_wall_drift).validity
        assert v_r_wall.valid is False
        assert any("max_wall_clock_sec_per_instance" in r for r in v_r_wall.reasons)
        rc_rw, cli_rw = _run_cli_compare(r_base_p, r_wall_p, root / "r-rw.json")
        assert rc_rw == 1 and cli_rw["comparison_valid"] is False
    finally:
        clear_config_loader_caches()


def test_r11_01_cybermetric_wall_budget_drift_rejected_when_all_rows_eligible(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path.resolve()
    shutil.copytree(_REPO_ROOT / "config", root / "config")
    snap = _Snapshot(root / "cm-cache")
    ds = snap.dataset()

    # Bind the synthetic snapshot hash and 8-question slice in the isolated config tree.
    benchmarks_path = root / "config" / "benchmarks.yaml"
    catalog = yaml.safe_load(benchmarks_path.read_text(encoding="utf-8"))
    for entry in catalog["benchmarks"]:
        if entry["id"] == CYBERMETRIC_BENCHMARK_ID:
            entry["identity"]["files"]["CyberMetric-500-v1.json"] = snap.sha256
    benchmarks_path.write_text(yaml.safe_dump(catalog, sort_keys=False), encoding="utf-8")

    slice_path = root / "config" / "slices" / "cybermetric-budget-test.yaml"
    slice_template = {
        "schema_version": "0.1",
        "slice": {
            "id": "cybermetric-budget-test",
            "benchmark_id": CYBERMETRIC_BENCHMARK_ID,
            "purpose": "model_comparison",
            "selection_policy": "fixed_instance_ids",
            "instances": [q.instance_id for q in ds.questions],
            "valid_for": ["model_comparison"],
            "invalid_for": [],
        },
        "budget": {
            "max_instances": len(ds.questions),
            "max_wall_clock_sec_per_instance": 120,
            "max_total_cost_usd": 1,
        },
        "labels": {
            "contamination_warning": True,
            "public_benchmark": True,
            "full_suite_required_for_public_claim": False,
        },
    }

    monkeypatch.setenv("BENCHEVAL_HOME", str(root))
    monkeypatch.setenv(CACHE_ROOT_ENV, str(snap.cache_root))

    def execute_cm(label: str, model: str, wall: int, *, expire_first: bool = False):
        slice_template["budget"]["max_wall_clock_sec_per_instance"] = wall
        slice_path.write_text(yaml.safe_dump(slice_template, sort_keys=False), encoding="utf-8")
        clear_config_loader_caches()
        plan = plan_control_plane(
            benchmark_id=CYBERMETRIC_BENCHMARK_ID,
            slice_id="cybermetric-budget-test",
            runtime_id=None,
            model_id=model,
        )
        calls = 0

        def reply(request, *, launch, timeout_sec):
            nonlocal calls
            del request, launch
            assert 0 < timeout_sec <= wall
            calls += 1
            if expire_first and calls == 1:
                raise CybermetricDeadlineError("simulated deadline")
            return ChatResponse(
                content="ANSWER: A",
                served_model=model,
                usage={"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
                latency_sec=0.01,
                raw={},
            )

        out = root / f"cm-{label}.jsonl"
        execute_control_plane_run(
            plan=plan,
            output_path=out,
            artifacts_dir=root / f"cm-{label}",
            run_id=f"offline-cm-{label}",
            cybermetric_request_runner=reply,
        )
        return read_evidence_jsonl(out), out

    try:
        base_rows, base_p = execute_cm("base", "glm-4.7", 120)
        eq_rows, eq_p = execute_cm("equal", "gemini-3-flash-preview", 120)
        drift_rows, drift_p = execute_cm("drift", "gemini-3-flash-preview", 30)
        exp_rows, exp_p = execute_cm("expired", "gemini-3-flash-preview", 30, expire_first=True)

        assert compare_model_evidence(base_rows, eq_rows).validity.valid is True
        rc_eq, cli_eq = _run_cli_compare(base_p, eq_p, root / "cm-eq.json")
        assert rc_eq == 0 and cli_eq["comparison_valid"] is True

        # All 8 rows are eligible on both sides, yet wall budget drifted 120 -> 30.
        v_drift = compare_model_evidence(base_rows, drift_rows).validity
        assert v_drift.valid is False
        assert any("max_wall_clock_sec_per_instance" in r for r in v_drift.reasons)
        assert any("max_wall_clock_sec" in r for r in v_drift.reasons)
        rc_dr, cli_dr = _run_cli_compare(base_p, drift_p, root / "cm-dr.json")
        assert rc_dr == 1 and cli_dr["comparison_valid"] is False

        assert compare_model_evidence(base_rows, exp_rows).validity.valid is False
        rc_ex, cli_ex = _run_cli_compare(base_p, exp_p, root / "cm-ex.json")
        assert rc_ex == 1 and cli_ex["comparison_valid"] is False
    finally:
        clear_config_loader_caches()


def test_r11_01_wall_budget_edges_numeric_normalization_and_historical_compat() -> None:
    # Numeric formatting equivalence ("120" vs "120.0") must pass.
    base_num = [
        _make_record(
            run_id="b",
            model_id="m1",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "120",
                "max_wall_clock_sec": "120",
            },
        )
    ]
    cur_num = [
        _make_record(
            run_id="c",
            model_id="m2",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "120.0",
                "max_wall_clock_sec": "120.0",
            },
        )
    ]
    assert assess_model_comparison_validity(base_num, cur_num).valid is True

    # One-sided capture must be rejected across model, runtime, evidence, and product modes.
    legacy_cur = [_make_record(run_id="c", model_id="m2", runtime_id=None, adapter_metadata={})]
    assert assess_model_comparison_validity(base_num, legacy_cur).valid is False
    assert assess_product_comparison_validity(base_num, legacy_cur).valid is False

    base_rt = [
        _make_record(
            run_id="b",
            model_id="m1",
            runtime_id="codex-cli",
            interpretation_label="runtime_comparison",
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "600",
                "max_wall_clock_sec": "600",
            },
        )
    ]
    cur_rt_legacy = [
        _make_record(
            run_id="c",
            model_id="m1",
            runtime_id="claude-code",
            interpretation_label="runtime_comparison",
            adapter_metadata={},
        )
    ]
    assert assess_runtime_comparison_validity(base_rt, cur_rt_legacy).valid is False

    same_b = [
        _make_record(
            run_id="b",
            model_id="m1",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "120",
                "max_wall_clock_sec": "120",
            },
        )
    ]
    same_c_drift = [
        _make_record(
            run_id="c",
            model_id="m1",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "30",
                "max_wall_clock_sec": "30",
            },
        )
    ]
    ev_report = compare_evidence_runs(same_b, same_c_drift, mode="legacy")
    assert ev_report.comparison_valid is False
    assert any("max_wall_clock_sec_per_instance" in r for r in ev_report.validity_reasons)

    # Product comparison rejects slice wall-clock drift even across distinct stacks.
    prod_drift = [
        _make_record(
            run_id="c",
            model_id="m2",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "30",
                "max_wall_clock_sec": "30",
            },
        )
    ]
    v_prod = assess_product_comparison_validity(base_num, prod_drift)
    assert v_prod.valid is False
    assert any("max_wall_clock_sec_per_instance" in r for r in v_prod.reasons)

    # Mixed capture within a single side must be rejected.
    mixed_base = [
        _make_record(
            run_id="b",
            task_id="t1",
            model_id="m1",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "120",
                "max_wall_clock_sec": "240",
            },
        ),
        _make_record(run_id="b", task_id="t2", model_id="m1", runtime_id=None, adapter_metadata={}),
    ]
    full_cur = [
        _make_record(
            run_id="c",
            task_id="t1",
            model_id="m2",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "120",
                "max_wall_clock_sec": "240",
            },
        ),
        _make_record(
            run_id="c",
            task_id="t2",
            model_id="m2",
            runtime_id=None,
            adapter_metadata={
                "max_wall_clock_sec_per_instance": "120",
                "max_wall_clock_sec": "240",
            },
        ),
    ]
    assert assess_model_comparison_validity(mixed_base, full_cur).valid is False

    # Malformed / non-positive values must fail closed.
    for bad in ("0", "-10", "nan", "inf", "abc", ""):
        bad_cur = [
            _make_record(
                run_id="c",
                model_id="m2",
                runtime_id=None,
                adapter_metadata={
                    "max_wall_clock_sec_per_instance": bad,
                    "max_wall_clock_sec": "120",
                },
            )
        ]
        assert assess_model_comparison_validity(base_num, bad_cur).valid is False

    # Legacy uncaptured on BOTH sides remains valid with an explicit caveat.
    legacy_b = [_make_record(run_id="b", model_id="m1", runtime_id=None, adapter_metadata={})]
    legacy_c = [_make_record(run_id="c", model_id="m2", runtime_id=None, adapter_metadata={})]
    v_legacy = assess_model_comparison_validity(legacy_b, legacy_c)
    assert v_legacy.valid is True
    assert "configured_wall_budget_uncaptured" in v_legacy.caveats


# --- R11-02: O(N) conflict diagnostic counting in OperatorOperations.run_detail ---


def test_r11_02_conflicted_operational_summary_scales_linearly_and_preserves_counts(
    tmp_path: Path,
) -> None:
    ops = OperatorOperations()

    # 1. Scale check: 2,500 healthy rows + 1 duplicate attempt conflict must stay fast.
    n_rows = 2500
    rows = [
        _make_record(
            run_id="r11-scale",
            task_id=f"case-{i}",
            primary_pass=True,
            adapter_metadata={},
        )
        for i in range(n_rows)
    ]
    rows.append(
        _make_record(
            run_id="r11-scale",
            task_id="case-0",
            primary_pass=False,
            adapter_metadata={},
        )
    )
    ev = tmp_path / "scale.jsonl"
    ev.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")
    manifest = tmp_path / "manifest.jsonl"
    ops.register(
        run_id="r11-scale",
        model_id="kimi-k2.7-code",
        status="completed",
        benchmark_id="terminal-bench",
        slice_id="fixed-study",
        runtime_id="codex-cli",
        evidence_path=ev,
        manifest_path=manifest,
    )

    started = time.perf_counter()
    detail = ops.run_detail("r11-scale", manifest)
    elapsed = time.perf_counter() - started
    assert elapsed < 0.75, f"conflicted run_detail took {elapsed:.3f}s on {n_rows} rows (O(N^2)?)"
    assert detail.operational_summary is not None
    assert detail.operational_summary.pass_count is None
    assert detail.operational_summary.estimated_cost_basis == "conflict_suppressed"
    assert detail.operational_summary.attempt_conflict_tasks == ("case-0",)
    assert detail.operational_summary.dual_outcome_conflict_count == 0
    # UI run_detail caps evidence preview at 200 rows; raw visibility checked below.
    assert len(detail.evidence) == 200

    # 2. Replay invariance & distinct dual-outcome conflict counting under attempt_launch_key.
    c1 = _make_record(
        run_id="r11-replay",
        task_id="case-a",
        primary_pass=False,
        physical_launch_id="launch-1",
        native_score={
            "verifier_reward": 1.0,
            "runtime_exception": {"exception_type": "TimeoutError"},
        },
    )
    c1_alt = _make_record(
        run_id="r11-replay",
        task_id="case-a",
        primary_pass=False,
        physical_launch_id="launch-1",
        native_score={
            "verifier_reward": 1.0,
            "runtime_exception": {"exception_type": "RuntimeError"},
        },
    )
    c2 = _make_record(
        run_id="r11-replay",
        task_id="case-b",
        primary_pass=False,
        physical_launch_id="launch-2",
        native_score={
            "verifier_reward": 1.0,
            "runtime_exception": {"exception_type": "TimeoutError"},
        },
    )
    order_1 = [c1, c1, c1_alt, c2, c2]
    order_2 = [c2, c1_alt, c1, c2, c1]
    counts: list[int] = []
    for idx, seq in enumerate((order_1, order_2), 1):
        ev_p = tmp_path / f"replay-{idx}.jsonl"
        ev_p.write_text("".join(r.model_dump_json() + "\n" for r in seq), encoding="utf-8")
        m_p = tmp_path / f"manifest-{idx}.jsonl"
        ops.register(
            run_id="r11-replay",
            model_id="kimi-k2.7-code",
            status="completed",
            benchmark_id="terminal-bench",
            slice_id="fixed-study",
            runtime_id="codex-cli",
            evidence_path=ev_p,
            manifest_path=m_p,
        )
        d = ops.run_detail("r11-replay", m_p)
        assert d.operational_summary is not None
        assert d.operational_summary.pass_count is None
        assert d.operational_summary.estimated_cost_basis == "conflict_suppressed"
        assert len(d.evidence) == len(seq)
        counts.append(d.operational_summary.dual_outcome_conflict_count)
    assert counts == [3, 3]


# --- R11-03: CyberMetric pilot evaluations vs recorded attempts wording ---


def test_r11_03_ap1_study_doc_distinguishes_evaluations_and_recorded_attempts() -> None:
    doc = (
        _REPO_ROOT / "docs" / "context" / "anti-pollution-evaluation-results-20261207.md"
    ).read_text(encoding="utf-8")
    assert "1,188 item-model-arm evaluations" in doc
    assert "1,259 recorded attempts" in doc
    assert "32 retried" in doc
