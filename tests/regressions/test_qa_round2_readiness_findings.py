"""Regression tests for QA round-2 readiness findings (F001, F003, F009, F010, F011)."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bencheval.cli import main as cli_main
from bencheval.evidence import EvidenceRecord
from bencheval.exceptions import EvidenceValidationError
from bencheval.live_run_manifest import LiveRunRecord, append_live_run
from bencheval.model_compare import compare_model_evidence
from bencheval.pricing import load_default_pricing
from bencheval.product_compare import (
    compare_product_evidence,
    render_product_comparison_markdown,
)
from bencheval.report import generate_evidence_report
from bencheval.runtime_compare import compare_runtime_evidence
from bencheval.stats import aggregate_pass_hat_k, newcombe_diff, paired_diff_ci, wilson


def _record(**overrides: object) -> EvidenceRecord:
    base: dict[str, object] = {
        "run_id": "run-1",
        "task_id": "fix-git",
        "instance_id": "fix-git",
        "model_id": "gpt-5.2-2025-12-11",
        "execution_profile": "E2",
        "backend": "harbor",
        "primary_pass": True,
        "partial_score": 1.0,
        "cost_usd": 0.0,
        "latency_sec": 60.0,
        "attempt_validity": "valid",
        "interpretation_label": "product_comparison",
        "benchmark_id": "terminal-bench",
        "benchmark_version": "terminal-bench@2.1+data-abc",
        "slice_id": "tier1-one",
        "adapter_id": "terminal-bench-harbor",
        "harness_kind": "harbor",
        "harness_version": "harbor@0.17.1",
        "runtime_id": "codex-cli",
        "runtime_version": "0.148.0",
        "runtime_config_hash": "sha256:rt-a",
        "agent_id": None,
        "provider_id": "bytellm",
        "provider_config_hash": "sha256:prov-a",
        "judge_model_id": None,
        "created_at": datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
    }
    base.update(overrides)
    return EvidenceRecord(**base)


def test_f001_report_order_invariant_conflicts_and_revision_judge_scoping(tmp_path: Path) -> None:
    launch_pass = _record(
        run_id="run-1",
        physical_launch_id="launch-1",
        logical_attempt_number=1,
        primary_pass=True,
        partial_score=1.0,
    )
    launch_fail = _record(
        run_id="run-1",
        physical_launch_id="launch-1",
        logical_attempt_number=2,
        primary_pass=False,
        partial_score=0.0,
    )
    launch_second_pass = _record(
        run_id="run-2",
        physical_launch_id="launch-2",
        primary_pass=True,
        partial_score=1.0,
    )

    for ordered in (
        [launch_pass, launch_fail, launch_second_pass],
        [launch_fail, launch_pass, launch_second_pass],
    ):
        with pytest.raises(EvidenceValidationError, match="conflicting duplicate"):
            aggregate_pass_hat_k(ordered)
        with pytest.raises(EvidenceValidationError, match="conflicting duplicate"):
            generate_evidence_report(ordered)

    ev_path = tmp_path / "conflict.jsonl"
    ev_path.write_text(
        "\n".join(r.model_dump_json() for r in [launch_fail, launch_pass, launch_second_pass])
        + "\n",
        encoding="utf-8",
    )
    assert (
        cli_main(
            [
                "report",
                str(ev_path),
                "--output",
                str(tmp_path / "conflict.md"),
            ],
        )
        == 1
    )

    other_side = [_record(run_id="run-other", runtime_config_hash="sha256:rt-other")]
    cmp_a = compare_product_evidence([launch_pass, launch_fail, launch_second_pass], other_side)
    cmp_b = compare_product_evidence([launch_fail, launch_pass, launch_second_pass], other_side)
    assert cmp_a.validity.valid is False
    assert cmp_b.validity.valid is False
    assert cmp_a.baseline.pass_rate == pytest.approx(cmp_b.baseline.pass_rate)
    assert cmp_a.baseline.attempt_count == cmp_b.baseline.attempt_count == 1
    assert cmp_a.baseline.pass_hat_k == cmp_b.baseline.pass_hat_k

    # Distinct benchmark_version or judge_model_id must never pool into pass^2.
    rev1 = _record(run_id="run-rev1", benchmark_version="terminal-bench@2.0+data-111")
    rev2 = _record(run_id="run-rev2", benchmark_version="terminal-bench@2.1+data-222")
    assert 2 not in aggregate_pass_hat_k([rev1, rev2])

    hle_judge_a = _record(
        run_id="run-hle-1",
        benchmark_id="hle",
        benchmark_version="hle@5a81a4+data-111",
        slice_id="smoke",
        adapter_id="hle",
        harness_kind="hle-native",
        harness_version="hle@1",
        runtime_id=None,
        runtime_version=None,
        runtime_config_hash=None,
        judge_model_id="judge-a",
    )
    hle_judge_b = hle_judge_a.model_copy(
        update={"run_id": "run-hle-2", "judge_model_id": "judge-b"},
    )
    assert 2 not in aggregate_pass_hat_k([hle_judge_a, hle_judge_b])

    # Exact replay leaves report attempt count and pass^k unchanged.
    replayed_md = generate_evidence_report([launch_pass, launch_pass, launch_second_pass])
    assert "- Tasks (attempts): 2" in replayed_md
    assert "Repeat reliability (pass^k): pass^2=100.00% (tasks=1)" in replayed_md


def test_f003_agent_config_drift_and_cross_side_config_variations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agent_base_t1 = _record(
        run_id="agent-b1",
        task_id="t1",
        instance_id="t1",
        runtime_id=None,
        runtime_version=None,
        runtime_config_hash="sha256:actor-cfg-1",
        agent_id="terminus-2",
    )
    agent_base_t2_drift = _record(
        run_id="agent-b1",
        task_id="t2",
        instance_id="t2",
        runtime_id=None,
        runtime_version=None,
        runtime_config_hash="sha256:actor-cfg-2",
        agent_id="terminus-2",
    )
    agent_cur_t1 = _record(
        run_id="agent-c1",
        task_id="t1",
        instance_id="t1",
        runtime_id=None,
        runtime_version=None,
        runtime_config_hash="sha256:actor-cfg-cur",
        agent_id="terminus-2",
        model_id="gpt-5.4-2026-03-05",
    )
    agent_cur_t2 = agent_cur_t1.model_copy(update={"task_id": "t2", "instance_id": "t2"})

    drifted = compare_product_evidence(
        [agent_base_t1, agent_base_t2_drift],
        [agent_cur_t1, agent_cur_t2],
    )
    assert drifted.validity.valid is False
    assert any("runtime_config_hash must be constant" in r for r in drifted.validity.reasons)

    missing_hash = compare_product_evidence(
        [agent_base_t1.model_copy(update={"runtime_config_hash": None})],
        [agent_cur_t1],
    )
    assert missing_hash.validity.valid is False
    assert any(
        "runtime_config_hash must be captured within baseline when agent_id is set" in r
        for r in missing_hash.validity.reasons
    )

    # Admitted Codex CLI path varying both model_id and stable runtime_config_hash.
    codex_b = _record(
        run_id="codex-b",
        model_id="gpt-5.2-2025-12-11",
        runtime_config_hash="sha256:codex-cfg-1",
    )
    codex_c = _record(
        run_id="codex-c",
        model_id="gpt-5.4-2026-03-05",
        runtime_config_hash="sha256:codex-cfg-2",
    )
    confounded = compare_product_evidence([codex_b], [codex_c])
    assert confounded.validity.valid is True
    assert set(confounded.varied_axes) == {"model_id", "runtime_config_hash"}
    assert "product_comparison_confounded_axes" in confounded.caveats

    base_p = tmp_path / "codex_b.jsonl"
    cur_p = tmp_path / "codex_c.jsonl"
    out_p = tmp_path / "codex_cmp.json"
    base_p.write_text(codex_b.model_dump_json() + "\n", encoding="utf-8")
    cur_p.write_text(codex_c.model_dump_json() + "\n", encoding="utf-8")
    capsys.readouterr()
    exit_code = cli_main(
        [
            "compare",
            str(base_p),
            str(cur_p),
            "--mode",
            "product",
            "--format",
            "json",
            "--output",
            str(out_p),
        ],
    )
    assert exit_code == 0
    cli_payload = json.loads(capsys.readouterr().out)
    assert set(cli_payload["varied_axes"]) == {"model_id", "runtime_config_hash"}

    # Same actor, same model, only runtime_config_hash changed.
    cfg_only = compare_product_evidence(
        [codex_b],
        [codex_b.model_copy(update={"run_id": "codex-c2", "runtime_config_hash": "sha256:cfg-2"})],
    )
    assert cfg_only.varied_axes == ("runtime_config_hash",)
    assert "product_comparison_confounded_axes" not in cfg_only.caveats

    # Same provider, only provider_config_hash changed.
    prov_only = compare_product_evidence(
        [codex_b],
        [
            codex_b.model_copy(
                update={"run_id": "codex-c3", "provider_config_hash": "sha256:prov-2"}
            ),
        ],
    )
    assert prov_only.varied_axes == ("provider_config_hash",)


def test_f010_paired_diff_ci_exact_coverage_correlation_and_symmetry() -> None:
    # Peer #3's N=100 exact negative-correlation experiment (a=d=0, b+c=100, true delta=0).
    cov_paired = 0.0
    cov_indep = 0.0
    for c_cnt in range(101):
        b_cnt = 100 - c_cnt
        prob = math.comb(100, c_cnt) / (2**100)
        deltas = [-1.0] * b_cnt + [1.0] * c_cnt
        lo_p, hi_p = paired_diff_ci(deltas)
        if lo_p <= 0.0 <= hi_p:
            cov_paired += prob

        pb, lb, ub = wilson(b_cnt, 100)
        pc, lc, uc = wilson(c_cnt, 100)
        lo_i, hi_i = newcombe_diff(pb, lb, ub, pc, lc, uc, pc - pb)
        if lo_i <= 0.0 <= hi_i:
            cov_indep += prob

    assert cov_indep < 0.85
    assert cov_paired >= 0.94

    # 43 baseline-only wins vs 57 candidate-only wins across all three paired compare entrypoints.
    base_rows = [
        _record(
            run_id="base-43-57",
            task_id=f"task-{idx:03d}",
            instance_id=f"task-{idx:03d}",
            model_id="model-a",
            primary_pass=idx < 43,
            partial_score=1.0 if idx < 43 else 0.0,
        )
        for idx in range(100)
    ]
    cur_rows = [
        _record(
            run_id="cur-43-57",
            task_id=f"task-{idx:03d}",
            instance_id=f"task-{idx:03d}",
            model_id="model-b",
            primary_pass=idx >= 43,
            partial_score=1.0 if idx >= 43 else 0.0,
        )
        for idx in range(100)
    ]
    prod_report = compare_product_evidence(base_rows, cur_rows)
    assert prod_report.pass_rate_delta == pytest.approx(0.14)
    assert prod_report.pass_rate_delta_ci_low < 0.0 < prod_report.pass_rate_delta_ci_high
    assert "paired 95% CI" in render_product_comparison_markdown(prod_report)

    rt_cur = [
        r.model_copy(update={"model_id": "model-a", "runtime_id": "claude-code"}) for r in cur_rows
    ]
    rt_report = compare_runtime_evidence(base_rows, rt_cur)
    assert rt_report.pass_rate_delta_ci_low == pytest.approx(prod_report.pass_rate_delta_ci_low)
    assert rt_report.pass_rate_delta_ci_high == pytest.approx(prod_report.pass_rate_delta_ci_high)

    mc_base = [r.model_copy(update={"interpretation_label": "model_comparison"}) for r in base_rows]
    mc_cur = [r.model_copy(update={"interpretation_label": "model_comparison"}) for r in cur_rows]
    model_report = compare_model_evidence(mc_base, mc_cur)
    assert model_report.pass_rate_delta_ci_low == pytest.approx(
        prod_report.pass_rate_delta_ci_low,
    )
    assert model_report.pass_rate_delta_ci_high == pytest.approx(
        prod_report.pass_rate_delta_ci_high,
    )

    # Positive correlation tightens the paired interval relative to independent Newcombe.
    pos_deltas = [0.0] * 90 + [-1.0] * 5 + [1.0] * 5
    lo_pos, hi_pos = paired_diff_ci(pos_deltas)
    pb_p, lb_p, ub_p = wilson(50, 100)
    lo_ind_pos, hi_ind_pos = newcombe_diff(pb_p, lb_p, ub_p, pb_p, lb_p, ub_p, 0.0)
    assert (hi_pos - lo_pos) < (hi_ind_pos - lo_ind_pos)

    # Multi-repeat fractional per-task deltas: symmetry and mean containment.
    frac_deltas = [0.5, -0.25, 0.0, 0.75, -0.5]
    mean_d = sum(frac_deltas) / len(frac_deltas)
    lo_f, hi_f = paired_diff_ci(frac_deltas)
    lo_neg, hi_neg = paired_diff_ci([-d for d in frac_deltas])
    assert lo_f <= mean_d <= hi_f
    assert lo_neg == pytest.approx(-hi_f)
    assert hi_neg == pytest.approx(-lo_f)
    assert paired_diff_ci([]) == (0.0, 0.0)


def test_f009_report_shows_unavailable_attempt_cells_and_partial_totals() -> None:
    cyber_unmetered = _record(
        run_id="run-cyber",
        task_id="cyber-1",
        instance_id="cyber-1",
        benchmark_id="cybermetric-500",
        benchmark_version="cybermetric@1",
        slice_id="smoke-1",
        adapter_id="cybermetric",
        harness_kind="cybermetric-native",
        harness_version="cybermetric@1",
        runtime_id=None,
        runtime_version=None,
        runtime_config_hash=None,
        backend="local",
        cost_usd=0.0,
        token_usage={"prompt_tokens": 5000, "completion_tokens": 2553, "total_tokens": 7553},
        native_score={"cost_basis": "unmeasured_no_provider_metering"},
        adapter_metadata={"reported_cost_usd": "unavailable"},
    )
    sheet = load_default_pricing()
    all_unmetered = generate_evidence_report([cyber_unmetered], pricing_sheet=sheet)
    assert "- Total cost (USD): unavailable (unmetered)" in all_unmetered
    assert "| cyber-1 | gpt-5.2-2025-12-11 | local | yes | 1.0000 | unavailable |" in all_unmetered

    measured = _record(
        run_id="run-metered",
        task_id="measured-1",
        instance_id="measured-1",
        backend="harbor",
        cost_usd=1.25,
    )
    mixed = generate_evidence_report([measured, cyber_unmetered], pricing_sheet=sheet)
    assert "- Total cost (USD): 1.2500 (partial: 1/2 metered, 1 unmetered)" in mixed
    assert "| measured-1 | gpt-5.2-2025-12-11 | harbor | yes | 1.0000 | 1.2500 |" in mixed
    assert "| cyber-1 | gpt-5.2-2025-12-11 | local | yes | 1.0000 | unavailable |" in mixed


def test_f011_evidence_list_hints_surviving_legacy_bundled_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)

    fake_bundled = tmp_path / "site_bencheval" / "_bundled"
    (fake_bundled / "config").mkdir(parents=True)
    (fake_bundled / "config" / "benchmarks.yaml").write_text("benchmarks: []\n", encoding="utf-8")
    legacy_manifest = fake_bundled / "results" / "manifests" / "runs.jsonl"
    append_live_run(
        legacy_manifest,
        LiveRunRecord(
            run_id="run-legacy-upgrade",
            model_id="kimi-k2.7-code",
            host="test-host",
            status="completed",
            benchmark="terminal-bench",
            generated_at=datetime(2026, 11, 30, 12, 0, tzinfo=UTC),
        ),
    )
    monkeypatch.setattr("bencheval.paths._bundled_config_root", lambda: fake_bundled)

    capsys.readouterr()
    code = cli_main(["evidence", "list", "--current"])
    captured = capsys.readouterr()
    assert code == 1
    assert "cannot read runs manifest" in captured.err
    assert "hint: found pre-existing wheel-bundled results under" in captured.err
    assert str(legacy_manifest) in captured.err

    # Explicit --manifest-path still recovers the surviving manifest.
    code_explicit = cli_main(
        ["evidence", "list", "--current", "--manifest-path", str(legacy_manifest)],
    )
    assert code_explicit == 0
    payload = json.loads(capsys.readouterr().out)
    assert [r["run_id"] for r in payload["runs"]] == ["run-legacy-upgrade"]
