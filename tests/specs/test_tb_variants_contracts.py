"""Behavioral contracts for Harbor Terminal-Bench task mutation & hardening (M-AP1).

SUBSTITUTE_JUSTIFICATION
- substitute: minimal synthetic Harbor task trees matching each supported TB task layout
- replaces: the remote Harbor cached task directories and live Docker builds
- necessity: TOML allowlist injection, NO_PROXY Dockerfile injection, offline uvx
  verifier pre-baking, and task path/branch/symbol mutations must run deterministically
  offline without Docker daemon dependency
- real-option: Harbor ``--agent oracle`` (1.0) vs canonical ``solve.sh`` (0.0) run on
  dev-box-cpu against the real Harbor images
- proof-limit: proves filesystem/TOML/Dockerfile/test mutations and refusal guards only
- real-proof: dev-box-cpu mechanical Oracle vs canonical solve proofs
- covered tests: all tests in this module
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tomllib
from datetime import date, timedelta
from pathlib import Path

import pytest

from bencheval.exceptions import BenchEvalError
from bencheval.tb_variants import (
    TB_VARIANT_MANIFEST_NAME,
    apply_harbor_allowlist,
    harden_canonical_harbor_task,
    harden_harbor_task_verifier,
    mutate_harbor_task,
)


def _write_common_harbor_shell(task_dir: Path, *, workdir: str = "/app") -> None:
    env_dir = task_dir / "environment"
    tests_dir = task_dir / "tests"
    sol_dir = task_dir / "solution"
    env_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)
    sol_dir.mkdir(parents=True, exist_ok=True)
    (env_dir / "Dockerfile").write_text(
        f"FROM python:3.13-slim-bookworm\nWORKDIR {workdir}\n",
        encoding="utf-8",
    )
    (task_dir / "task.toml").write_text(
        'version = "1.0"\n\n[verifier]\ntimeout_sec = 300.0\n\n'
        "[agent]\ntimeout_sec = 300.0\n\n"
        '[environment]\ndocker_image = "example/test:latest"\ncpus = 1\n',
        encoding="utf-8",
    )
    (tests_dir / "test.sh").write_text(
        "#!/bin/bash\n"
        "apt-get update && apt-get install -y curl\n"
        "curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n"
        "uvx -p 3.13 -w pytest==8.4.1 -w pytest-json-ctrf==0.3.5 "
        "pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA\n",
        encoding="utf-8",
    )


def test_harden_and_allowlist_strips_docker_image_and_preserves_toml(tmp_path: Path) -> None:
    task_dir = tmp_path / "fix-git"
    _write_common_harbor_shell(task_dir, workdir="/app/personal-site")
    (task_dir / "environment" / "setup.sh").write_text("", encoding="utf-8")
    (task_dir / "instruction.md").write_text("help find git changes", encoding="utf-8")
    (task_dir / "solution" / "solve.sh").write_text("git checkout master\n", encoding="utf-8")
    (task_dir / "tests" / "test_outputs.py").write_text("pass\n", encoding="utf-8")

    harden_info = harden_harbor_task_verifier(task_dir)
    assert harden_info["verifier_venv"] == "/opt/bencheval-verifier"
    assert harden_info["uv_version"] == "0.9.5"
    assert harden_info["docker_image_stripped"] is True

    test_sh = (task_dir / "tests" / "test.sh").read_text(encoding="utf-8")
    assert "/opt/bencheval-verifier/bin/pytest" in test_sh

    df_text = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert "python3 -m venv /opt/bencheval-verifier" in df_text
    assert "pytest==8.4.1 pytest-json-ctrf==0.3.5" in df_text
    assert "chmod -R a-w /opt/bencheval-verifier" in df_text
    assert df_text.strip().endswith("WORKDIR /app/personal-site")

    allow_info = apply_harbor_allowlist(
        task_dir,
        allowed_hosts=("10.37.89.91",),
        no_proxy_hosts=("10.37.89.91", "127.0.0.1"),
    )
    assert allow_info["allowed_hosts"] == ["10.37.89.91"]
    parsed_toml = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    assert parsed_toml["agent"]["network_mode"] == "allowlist"
    assert parsed_toml["agent"]["allowed_hosts"] == ["10.37.89.91"]
    assert "docker_image" not in parsed_toml["environment"]


def test_mutate_all_five_task_kinds_and_refuse_overwrite(tmp_path: Path) -> None:
    # 1. fix-git
    fg = tmp_path / "src" / "fix-git"
    _write_common_harbor_shell(fg, workdir="/app/personal-site")
    (fg / "environment" / "setup.sh").write_text("git checkout master\n", encoding="utf-8")
    (fg / "instruction.md").write_text("fix git\n", encoding="utf-8")
    (fg / "solution" / "solve.sh").write_text("git checkout master\n", encoding="utf-8")
    (fg / "tests" / "test_outputs.py").write_text("pass\n", encoding="utf-8")
    fg_out = tmp_path / "out" / "fix-git"
    m_fg = mutate_harbor_task(fg, fg_out, harden_verifier=True, allowed_hosts=("10.37.89.91",))
    assert m_fg.task_kind == "fix-git"
    assert (fg_out / TB_VARIANT_MANIFEST_NAME).is_file()
    assert "/app/site-repo" in (fg_out / "instruction.md").read_text(encoding="utf-8")
    assert "release-main" in (fg_out / "tests" / "test_outputs.py").read_text(encoding="utf-8")
    with pytest.raises(BenchEvalError, match="already exists"):
        mutate_harbor_task(fg, fg_out)

    # 2. log-summary-date-ranges
    ls_dir = tmp_path / "src" / "log-summary-date-ranges"
    _write_common_harbor_shell(ls_dir)
    (ls_dir / "environment" / "log_generator_deterministic.py").write_text(
        "# untrusted original generator\n",
        encoding="utf-8",
    )
    (ls_dir / "instruction.md").write_text(
        "logs in /app/logs date 2025-08-12 write /app/summary.csv\n", encoding="utf-8"
    )
    (ls_dir / "solution" / "solve.sh").write_text(
        'LOG_DIR="/app/logs"\nOUTPUT_FILE="/app/summary.csv"\nCURRENT_DATE="2025-08-12"\n',
        encoding="utf-8",
    )
    (ls_dir / "tests" / "test_outputs.py").write_text("pass\n", encoding="utf-8")
    ls_out = tmp_path / "out" / "log-summary-date-ranges"
    m_ls = mutate_harbor_task(ls_dir, ls_out, harden_verifier=True)
    assert m_ls.task_kind == "log-summary-date-ranges"
    assert "/app/service_logs" in (ls_out / "instruction.md").read_text(encoding="utf-8")
    gen_out = (ls_out / "environment" / "log_generator_deterministic.py").read_text(
        encoding="utf-8"
    )
    assert "untrusted original generator" not in gen_out
    assert "output_dir = '/app/service_logs'" in gen_out
    ls_test_py = (ls_out / "tests" / "test_outputs.py").read_text(encoding="utf-8")
    assert "/app/log_report.csv" in ls_test_py
    assert "EXPECTED_ROWS" in ls_test_py
    assert "EXPECTED_LOG_SHA256" in ls_test_py
    assert "def test_logs_unmodified():" in ls_test_py
    assert "_expected_rows" not in ls_test_py
    assert "['today', 'ERROR'" in ls_test_py
    assert "['total', 'WARNING'" in ls_test_py

    # 3. cobol-modernization
    cb = tmp_path / "src" / "cobol-modernization"
    _write_common_harbor_shell(cb)
    (cb / "environment" / "Dockerfile").write_text(
        "FROM python:3.13-slim-bookworm\nWORKDIR /app\n"
        "COPY src/ /app/src/\nCOPY data/ /app/data/\n",
        encoding="utf-8",
    )
    (cb / "environment" / "src").mkdir(parents=True, exist_ok=True)
    (cb / "environment" / "data").mkdir(parents=True, exist_ok=True)
    (cb / "environment" / "src" / "program.cbl").write_text(
        'PROGRAM-ID. BOOKFORUM.\nASSIGN TO "data/ACCOUNTS.DAT"\nASSIGN TO "data/BOOKS.DAT"\n'
        'ASSIGN TO "data/TRANSACTIONS.DAT"\nASSIGN TO "src/INPUT.DAT"\n',
        encoding="utf-8",
    )
    (cb / "environment" / "src" / "INPUT.DAT").write_text("U001U002B007200\n", encoding="utf-8")
    for fn in ("ACCOUNTS.DAT", "BOOKS.DAT", "TRANSACTIONS.DAT"):
        (cb / "environment" / "data" / fn).write_text("X", encoding="utf-8")
    (cb / "instruction.md").write_text(
        "reimplement /app/src/program.cbl into /app/program.py "
        "reading /app/data/ /app/src/INPUT.DAT\n",
        encoding="utf-8",
    )
    (cb / "solution" / "solve.sh").write_text(
        "apt-get update && apt-get install -y gnucobol3\ncobc -x -o program src/program.cbl\n"
        "cat > program.py << 'EOF'\npass\nEOF\n",
        encoding="utf-8",
    )
    (cb / "tests" / "test_outputs.py").write_text(
        '"/app/program.py" "/app/data/ACCOUNTS.DAT" "/app/src/INPUT.DAT"\n',
        encoding="utf-8",
    )
    cb_out = tmp_path / "out" / "cobol-modernization"
    mutate_harbor_task(cb, cb_out)
    assert (cb_out / "environment" / "src" / "ledger.cbl").is_file()
    assert (cb_out / "environment" / "records" / "MEMBERS.DAT").is_file()
    assert "/app/ledger_app.py" in (cb_out / "tests" / "test_outputs.py").read_text(
        encoding="utf-8"
    )

    # 4. modernize-scientific-stack
    ms = tmp_path / "src" / "modernize-scientific-stack"
    _write_common_harbor_shell(ms)
    (ms / "environment" / "Dockerfile").write_text(
        "FROM python:3.13-slim-bookworm\nWORKDIR /app\n"
        "COPY climate_analyzer/ /app/climate_analyzer/\n",
        encoding="utf-8",
    )
    (ms / "environment" / "climate_analyzer" / "sample_data").mkdir(parents=True, exist_ok=True)
    (ms / "environment" / "climate_analyzer" / "analyze_climate.py").write_text(
        "print 'hi'\n", encoding="utf-8"
    )
    (ms / "environment" / "climate_analyzer" / "sample_data" / "climate_data.csv").write_text(
        "date,station_id,station_name,temperature\n", encoding="utf-8"
    )
    (ms / "instruction.md").write_text("modernize", encoding="utf-8")
    (ms / "solution" / "solve.sh").write_text("true\n", encoding="utf-8")
    (ms / "tests" / "test_outputs.py").write_text("pass\n", encoding="utf-8")
    ms_out = tmp_path / "out" / "modernize-scientific-stack"
    mutate_harbor_task(ms, ms_out)
    assert (
        ms_out / "environment" / "weather_legacy" / "sample_data" / "station_readings.csv"
    ).is_file()
    assert "/app/weather_modern.py" in (ms_out / "instruction.md").read_text(encoding="utf-8")
    ms_test_py_path = ms_out / "tests" / "test_outputs.py"
    ms_test_py = ms_test_py_path.read_text(encoding="utf-8")
    assert "def _task_python()" in ms_test_py
    assert "sys.base_prefix" in ms_test_py
    assert "/app/.venv" not in ms_test_py
    assert "shutil.which" not in ms_test_py
    assert "[_task_python(), str(script_path)]" in ms_test_py
    assert "[sys.executable, str(script_path)]" not in ms_test_py
    ms_spec = importlib.util.spec_from_file_location("ms_test_outputs", ms_test_py_path)
    assert ms_spec is not None and ms_spec.loader is not None
    ms_mod = importlib.util.module_from_spec(ms_spec)
    ms_spec.loader.exec_module(ms_mod)
    resolved_task_py = Path(ms_mod._task_python())
    assert resolved_task_py.is_file()
    app_root = Path("/app").resolve()
    assert resolved_task_py.resolve() != app_root
    assert app_root not in resolved_task_py.resolve().parents

    # 5. overfull-hbox
    oh = tmp_path / "src" / "overfull-hbox"
    _write_common_harbor_shell(oh)
    (oh / "environment" / "Dockerfile").write_text(
        "FROM ubuntu:24.04\nWORKDIR /app\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends "
        "texlive-latex-base=2023.20240207-1\n"
        "COPY tests/main.tex .\nCOPY tests/input.tex .\nCOPY tests/synonyms.txt .\n",
        encoding="utf-8",
    )
    (oh / "environment" / "tests").mkdir(parents=True, exist_ok=True)
    for d in (oh / "environment" / "tests", oh / "tests"):
        (d / "main.tex").write_text(r"\input{input.tex}" + "\n", encoding="utf-8")
        (d / "input.tex").write_text("prose\n", encoding="utf-8")
        (d / "synonyms.txt").write_text("a, b\n", encoding="utf-8")
    (oh / "instruction.md").write_text("fix main.tex and input.tex\n", encoding="utf-8")
    (oh / "solution" / "solve.sh").write_text(
        "apt update\napt install -y python3-pip\npdflatex main.tex\n", encoding="utf-8"
    )
    (oh / "tests" / "test_outputs.py").write_text(
        "os.system('apt install -y --reinstall texlive-latex-base')\n"
        "p = Path('/tests/main.tex')\nq = Path('/app/input.tex')\nlog = Path('/app/main.log')\n",
        encoding="utf-8",
    )
    oh_out = tmp_path / "out" / "overfull-hbox"
    mutate_harbor_task(oh, oh_out, allowed_hosts=("10.37.89.91",))
    manifest_data = json.loads((oh_out / TB_VARIANT_MANIFEST_NAME).read_text(encoding="utf-8"))
    assert manifest_data["task_kind"] == "overfull-hbox"
    assert (oh_out / "tests" / "manuscript.tex").is_file()
    assert (oh_out / "tests" / "body.tex").is_file()
    test_outputs_oh = (oh_out / "tests" / "test_outputs.py").read_text(encoding="utf-8")
    assert "/tests/manuscript.tex" in test_outputs_oh
    assert "/app/body.tex" in test_outputs_oh
    assert "/app/manuscript.log" in test_outputs_oh
    assert "texlive-latex-base" not in test_outputs_oh


def test_prebuilt_base_python_base_and_harden_canonical(tmp_path: Path) -> None:
    # 1. Prebuilt base image on fix-git (mutate + canonical harden)
    fg = tmp_path / "src" / "fix-git"
    _write_common_harbor_shell(fg, workdir="/app/personal-site")
    (fg / "environment" / "setup.sh").write_text("git checkout master\n", encoding="utf-8")
    (fg / "instruction.md").write_text("help find git changes\n", encoding="utf-8")
    (fg / "solution" / "solve.sh").write_text("git checkout master\n", encoding="utf-8")
    (fg / "tests" / "test_outputs.py").write_text("assert True\n", encoding="utf-8")

    fg_mut = tmp_path / "out" / "fix-git-mut"
    mut_manifest = mutate_harbor_task(
        fg,
        fg_mut,
        use_prebuilt_base=True,
        allowed_hosts=("10.37.89.91",),
    )
    assert mut_manifest.use_prebuilt_base is True
    mut_df = (fg_mut / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert mut_df.splitlines()[0] == "FROM example/test:latest"
    assert "python3 -m venv /opt/bencheval-verifier" in mut_df
    assert mut_df.strip().endswith("WORKDIR /app/site-repo")

    fg_canon = tmp_path / "out" / "fix-git-canon"
    canon_manifest = harden_canonical_harbor_task(
        fg,
        fg_canon,
        use_prebuilt_base=True,
        allowed_hosts=("10.37.89.91",),
    )
    assert canon_manifest.seed == "canonical"
    assert canon_manifest.use_prebuilt_base is True
    assert (fg_canon / "instruction.md").read_text(encoding="utf-8") == "help find git changes\n"
    assert (fg_canon / "solution" / "solve.sh").read_text(encoding="utf-8") == (
        "git checkout master\n"
    )
    assert (fg_canon / "tests" / "test_outputs.py").read_text(encoding="utf-8") == "assert True\n"
    canon_df = (fg_canon / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert canon_df.splitlines()[0] == "FROM example/test:latest"
    assert "python3 -m venv /opt/bencheval-verifier" in canon_df
    assert canon_df.strip().endswith("WORKDIR /app/personal-site")
    assert "/opt/bencheval-verifier/bin/pytest" in (fg_canon / "tests" / "test.sh").read_text(
        encoding="utf-8"
    )
    canon_toml = tomllib.loads((fg_canon / "task.toml").read_text(encoding="utf-8"))
    assert canon_toml["agent"]["network_mode"] == "allowlist"
    assert canon_toml["agent"]["allowed_hosts"] == ["10.37.89.91"]
    assert "docker_image" not in canon_toml["environment"]

    # 2. Explicit python_base_image override on cobol-modernization
    cb = tmp_path / "src" / "cobol-modernization"
    _write_common_harbor_shell(cb)
    (cb / "environment" / "Dockerfile").write_text(
        "FROM python:3.13-slim-bookworm\nWORKDIR /app\n"
        "COPY src/ /app/src/\nCOPY data/ /app/data/\n",
        encoding="utf-8",
    )
    (cb / "environment" / "src").mkdir(parents=True, exist_ok=True)
    (cb / "environment" / "data").mkdir(parents=True, exist_ok=True)
    (cb / "environment" / "src" / "program.cbl").write_text("PROGRAM-ID. BOOKFORUM.\n")
    (cb / "environment" / "src" / "INPUT.DAT").write_text("X\n")
    for fn in ("ACCOUNTS.DAT", "BOOKS.DAT", "TRANSACTIONS.DAT"):
        (cb / "environment" / "data" / fn).write_text("X")
    (cb / "instruction.md").write_text("reimplement /app/src/program.cbl\n")
    (cb / "solution" / "solve.sh").write_text("true\n")
    (cb / "tests" / "test_outputs.py").write_text("pass\n")

    cb_mut = tmp_path / "out" / "cobol-mut"
    cb_manifest = mutate_harbor_task(
        cb,
        cb_mut,
        use_prebuilt_base=True,
        python_base_image="python:3.12.11-slim-bookworm",
        no_proxy_hosts=("10.37.89.91",),
    )
    assert cb_manifest.use_prebuilt_base is False
    assert not any(m.startswith("prebuilt base image=") for m in cb_manifest.mutations)
    assert cb_manifest.no_proxy_hosts == ("10.37.89.91",)
    assert cb_manifest.python_base_image == "python:3.12.11-slim-bookworm"
    cb_df = (cb_mut / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert cb_df.splitlines()[0] == "FROM python:3.12.11-slim-bookworm"
    assert "ENV NO_PROXY=10.37.89.91" in cb_df
    assert "WORKDIR /app" in cb_df


def test_log_summary_mutator_never_executes_untrusted_generator_and_matches_frozen_hashes(
    tmp_path: Path,
) -> None:
    ls_dir = tmp_path / "src" / "log-summary-date-ranges"
    _write_common_harbor_shell(ls_dir)
    sentinel = tmp_path / "host_pwned.txt"
    (ls_dir / "environment" / "log_generator_deterministic.py").write_text(
        f"from pathlib import Path\n"
        f"Path({str(sentinel)!r}).write_text('pwned', encoding='utf-8')\n"
        "raise RuntimeError('host execution')\n",
        encoding="utf-8",
    )
    (ls_dir / "instruction.md").write_text(
        "logs in /app/logs date 2025-08-12 write /app/summary.csv\n", encoding="utf-8"
    )
    (ls_dir / "solution" / "solve.sh").write_text(
        'LOG_DIR="/app/logs"\nOUTPUT_FILE="/app/summary.csv"\nCURRENT_DATE="2025-08-12"\n',
        encoding="utf-8",
    )
    (ls_dir / "tests" / "test_outputs.py").write_text("pass\n", encoding="utf-8")

    ls_out = tmp_path / "out" / "log-summary-date-ranges"
    mutate_harbor_task(ls_dir, ls_out, harden_verifier=True)

    assert not sentinel.exists()
    gen_script = ls_out / "environment" / "log_generator_deterministic.py"
    gen_text = gen_script.read_text(encoding="utf-8")
    assert "pwned" not in gen_text
    assert "host execution" not in gen_text

    # Execute the BenchEval-generated deterministic script into tmp_path and confirm
    # every file digest and period count matches the verifier's frozen expectations.
    logs_dir = tmp_path / "generated_logs"
    runner_script = tmp_path / "run_generated.py"
    runner_script.write_text(
        gen_text.replace("output_dir = '/app/service_logs'", f"output_dir = {str(logs_dir)!r}"),
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, str(runner_script)], check=True, capture_output=True, timeout=60
    )

    test_outputs_path = ls_out / "tests" / "test_outputs.py"
    spec = importlib.util.spec_from_file_location("ls_test_outputs", test_outputs_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    log_files = sorted(logs_dir.glob("*.log"))
    assert len(log_files) == 144
    actual_sha256 = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in log_files}
    assert actual_sha256 == mod.EXPECTED_LOG_SHA256

    current_dt = date(2026, 4, 19)
    start_map = {
        "today": current_dt,
        "last_7_days": current_dt - timedelta(days=6),
        "last_30_days": current_dt - timedelta(days=29),
        "month_to_date": current_dt.replace(day=1),
        "total": date.min,
    }
    recomputed_rows: list[list[str]] = []
    for period, start_dt in start_map.items():
        counts = {"ERROR": 0, "WARNING": 0, "INFO": 0}
        for log_file in log_files:
            fdate = date.fromisoformat(log_file.name.split("_", 1)[0])
            if start_dt <= fdate <= current_dt:
                for line in log_file.read_text(encoding="utf-8").splitlines():
                    for sev in counts:
                        if f"[{sev}]" in line:
                            counts[sev] += 1
        for sev in ("ERROR", "WARNING", "INFO"):
            recomputed_rows.append([period, sev, str(counts[sev])])
    assert recomputed_rows == mod.EXPECTED_ROWS
