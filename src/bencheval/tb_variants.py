"""Harbor Terminal-Bench task mutation, offline verifier hardening, and egress allowlist (M-AP1)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from bencheval.exceptions import BenchEvalError
from bencheval.run_isolation import open_owned_dir_fd, write_text_at_exclusive

TbTaskKind = Literal[
    "fix-git",
    "log-summary-date-ranges",
    "cobol-modernization",
    "modernize-scientific-stack",
    "overfull-hbox",
]
TB_VARIANT_MANIFEST_NAME = "tb-variant-manifest.json"
DEFAULT_TB_MUTATE_SEED = "m-ap1-tb-20261210"
_UV_INSTALL_RE = re.compile(r"https://astral\.sh/uv/([0-9]+\.[0-9]+\.[0-9]+)/install\.sh")
_UVX_LINE_RE = re.compile(r"^uvx\s+(.+)$", re.MULTILINE)
_WHITESPACE_ONLY_RE = re.compile(r"^\s*$")
_DEFAULT_UV_VERSION = "0.9.5"
_DEFAULT_VERIFIER_PACKAGES = ("pytest==8.4.1", "pytest-json-ctrf==0.3.5")
_VERIFIER_VENV_DIR = "/opt/bencheval-verifier"
_BASE_FROM_RE = re.compile(r"^FROM\s+python:[^\s]+", re.MULTILINE)
_PREBUILT_SUPPORTED_KINDS: frozenset[TbTaskKind] = frozenset(
    {"fix-git", "log-summary-date-ranges", "overfull-hbox"}
)


@dataclass(frozen=True, slots=True)
class TbVariantManifest:
    """Content-bound summary of one mutated Harbor Terminal-Bench task."""

    source_task_id: str
    task_kind: TbTaskKind
    seed: str
    mutations: tuple[str, ...]
    harden_verifier: bool
    use_prebuilt_base: bool
    python_base_image: str | None
    allowed_hosts: tuple[str, ...]
    no_proxy_hosts: tuple[str, ...]
    source_sha256: str
    mutated_sha256: str
    output_dir: Path

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "tb-variant-manifest-v1",
            "source_task_id": self.source_task_id,
            "task_kind": self.task_kind,
            "seed": self.seed,
            "mutations": list(self.mutations),
            "harden_verifier": self.harden_verifier,
            "use_prebuilt_base": self.use_prebuilt_base,
            "python_base_image": self.python_base_image,
            "allowed_hosts": list(self.allowed_hosts),
            "no_proxy_hosts": list(self.no_proxy_hosts),
            "source_sha256": self.source_sha256,
            "mutated_sha256": self.mutated_sha256,
            "output_dir": str(self.output_dir),
        }


def _tree_sha256(root: Path, *, ignore_names: set[str] = frozenset()) -> str:
    digest = hashlib.sha256()
    files = sorted(p for p in root.rglob("*") if p.is_file() and p.name not in ignore_names)
    for path in files:
        rel = path.relative_to(root).as_posix()
        digest.update(f"{rel}\n".encode())
        digest.update(path.read_bytes())
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def _detect_task_kind(source_dir: Path, task_kind: str | None) -> TbTaskKind:
    raw = (task_kind or source_dir.name).strip().lower()
    supported: tuple[TbTaskKind, ...] = (
        "fix-git",
        "log-summary-date-ranges",
        "cobol-modernization",
        "modernize-scientific-stack",
        "overfull-hbox",
    )
    for kind in supported:
        if kind == raw or raw.endswith(f"-{kind}"):
            return kind
    raise BenchEvalError(
        f"unsupported Terminal-Bench task kind {raw!r}; expected one of {supported}"
    )


def _remove_toml_key_in_section(text: str, *, section: str, keys: set[str]) -> str:
    lines = text.splitlines()
    out: list[str] = []
    current_section: str | None = None
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and not stripped.startswith("[["):
            current_section = stripped.strip("[]").strip()
            out.append(line)
            continue
        if current_section == section and "=" in stripped and not stripped.startswith("#"):
            key_name = stripped.split("=", 1)[0].strip()
            if key_name in keys:
                continue
        out.append(line)
    return "\n".join(out) + "\n"


def _set_toml_section_keys(text: str, *, section: str, entries: Sequence[str]) -> str:
    key_names = {entry.split("=", 1)[0].strip() for entry in entries}
    cleaned = _remove_toml_key_in_section(text, section=section, keys=key_names)
    lines = cleaned.splitlines()
    target_header = f"[{section}]"
    out: list[str] = []
    inserted = False
    for line in lines:
        out.append(line)
        if not inserted and line.strip() == target_header:
            out.extend(entries)
            inserted = True
    if not inserted:
        if out and not _WHITESPACE_ONLY_RE.match(out[-1]):
            out.append("")
        out.append(target_header)
        out.extend(entries)
    updated = "\n".join(out) + "\n"
    try:
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError as exc:
        raise BenchEvalError(f"invalid TOML produced while updating [{section}]: {exc}") from exc
    return updated


def _read_docker_image_from_task_toml(task_dir: Path) -> str | None:
    toml_path = task_dir / "task.toml"
    if not toml_path.is_file():
        return None
    data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    env = data.get("environment")
    if isinstance(env, dict):
        img = env.get("docker_image")
        if isinstance(img, str) and img.strip():
            return img.strip()
    return None


def _strip_docker_image_from_task_toml(task_dir: Path) -> bool:
    toml_path = task_dir / "task.toml"
    if not toml_path.is_file():
        return False
    original = toml_path.read_text(encoding="utf-8")
    updated = _remove_toml_key_in_section(original, section="environment", keys={"docker_image"})
    if updated == original:
        return False
    tomllib.loads(updated)
    toml_path.write_text(updated, encoding="utf-8")
    return True


def _rewrite_python_base_image(dockerfile_path: Path, python_base_image: str) -> bool:
    if not dockerfile_path.is_file():
        return False
    original = dockerfile_path.read_text(encoding="utf-8")
    updated = _BASE_FROM_RE.sub(f"FROM {python_base_image}", original, count=1)
    if updated == original:
        return False
    dockerfile_path.write_text(updated, encoding="utf-8")
    return True


def _insert_dockerfile_block_before_final_workdir(dockerfile_text: str, block: str) -> str:
    lines = dockerfile_text.splitlines()
    last_workdir_idx: int | None = None
    for idx, line in enumerate(lines):
        if line.strip().upper().startswith("WORKDIR "):
            last_workdir_idx = idx
    if last_workdir_idx is not None:
        trailing = [
            ln.strip()
            for ln in lines[last_workdir_idx + 1 :]
            if ln.strip() and not ln.strip().startswith("#")
        ]
        if not trailing:
            before = "\n".join(lines[:last_workdir_idx]).rstrip()
            after = "\n".join(lines[last_workdir_idx:]).rstrip()
            return f"{before}\n\n{block.strip()}\n\n{after}\n"
    return f"{dockerfile_text.rstrip()}\n\n{block.strip()}\n"


def _extract_uvx_install_args(test_sh: str) -> tuple[str, tuple[str, ...]]:
    uv_match = _UV_INSTALL_RE.search(test_sh)
    uv_version = uv_match.group(1) if uv_match else _DEFAULT_UV_VERSION
    joined = re.sub(r"\\\r?\n\s*", " ", test_sh)
    uvx_match = _UVX_LINE_RE.search(joined)
    if uvx_match is None:
        return uv_version, _DEFAULT_VERIFIER_PACKAGES
    tokens = uvx_match.group(1).split()
    packages: list[str] = []
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "pytest":
            break
        if tok in {"-w", "--with"} and idx + 1 < len(tokens):
            packages.append(tokens[idx + 1])
            idx += 2
            continue
        if tok.startswith("--with="):
            packages.append(tok.split("=", 1)[1])
        idx += 1
    return uv_version, tuple(packages) if packages else _DEFAULT_VERIFIER_PACKAGES


def harden_harbor_task_verifier(task_dir: Path) -> dict[str, object]:
    """Pre-bake an offline ``/opt/bencheval-verifier`` venv and offline ``test.sh``."""
    task_dir = Path(task_dir)
    test_sh_path = task_dir / "tests" / "test.sh"
    dockerfile_path = task_dir / "environment" / "Dockerfile"
    if not test_sh_path.is_file() or not dockerfile_path.is_file():
        raise BenchEvalError(f"Harbor task missing test.sh or Dockerfile under {task_dir}")

    test_sh = test_sh_path.read_text(encoding="utf-8")
    uv_version, packages = _extract_uvx_install_args(test_sh)
    pkg_str = " ".join(packages)
    prebake_marker = "# --- BenchEval offline verifier pre-bake ---"
    dockerfile_text = dockerfile_path.read_text(encoding="utf-8")
    if prebake_marker not in dockerfile_text:
        block = (
            f"{prebake_marker}\n"
            "RUN (command -v python3 >/dev/null 2>&1 && "
            "python3 -c 'import ensurepip, pip' >/dev/null 2>&1 || "
            "(apt-get update && apt-get install -y --no-install-recommends "
            "python3 python3-venv python3-pip && rm -rf /var/lib/apt/lists/*)) && \\\n"
            f"    python3 -m venv {_VERIFIER_VENV_DIR} && \\\n"
            f"    {_VERIFIER_VENV_DIR}/bin/pip install --no-cache-dir {pkg_str} && \\\n"
            f"    chmod -R a-w {_VERIFIER_VENV_DIR}"
        )
        dockerfile_path.write_text(
            _insert_dockerfile_block_before_final_workdir(dockerfile_text, block),
            encoding="utf-8",
        )

    hardened_test_sh = (
        "#!/bin/bash\n"
        "set -uo pipefail\n\n"
        'if [ "$PWD" = "/" ]; then\n'
        '  echo "Error: No working directory set." >&2\n'
        "  exit 1\n"
        "fi\n\n"
        f"if [ -x {_VERIFIER_VENV_DIR}/bin/pytest ]; then\n"
        f"  {_VERIFIER_VENV_DIR}/bin/pytest "
        "--ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA\n"
        "  rc=$?\n"
        "else\n"
        '  export PATH="${HOME}/.local/bin:${PATH}"\n'
        "  if ! command -v uv >/dev/null 2>&1; then\n"
        "    apt-get update && apt-get install -y --no-install-recommends curl ca-certificates\n"
        f"    curl -LsSf https://astral.sh/uv/{uv_version}/install.sh | sh\n"
        '    export PATH="${HOME}/.local/bin:${PATH}"\n'
        "  fi\n"
        f"  uvx {' '.join(f'-w {p}' for p in packages)} \\\n"
        "    pytest --ctrf /logs/verifier/ctrf.json /tests/test_outputs.py -rA\n"
        "  rc=$?\n"
        "fi\n\n"
        "if [ $rc -eq 0 ]; then\n"
        "  echo 1 > /logs/verifier/reward.txt\n"
        "else\n"
        "  echo 0 > /logs/verifier/reward.txt\n"
        "fi\n"
    )
    test_sh_path.write_text(hardened_test_sh, encoding="utf-8")
    test_sh_path.chmod(test_sh_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    stripped_image = _strip_docker_image_from_task_toml(task_dir)
    return {
        "verifier_venv": _VERIFIER_VENV_DIR,
        "packages": list(packages),
        "uv_version": uv_version,
        "docker_image_stripped": stripped_image,
    }


def _apply_no_proxy_env(
    task_dir: Path, no_proxy_hosts: Sequence[str]
) -> tuple[tuple[str, ...], bool]:
    no_proxy_clean = tuple(dict.fromkeys(h.strip() for h in no_proxy_hosts if h.strip()))
    if not no_proxy_clean:
        return (), False
    dockerfile_path = task_dir / "environment" / "Dockerfile"
    stripped_image = False
    if dockerfile_path.is_file():
        df_text = dockerfile_path.read_text(encoding="utf-8")
        marker = "# --- BenchEval allowlist NO_PROXY ---"
        if marker not in df_text:
            joined = ",".join(no_proxy_clean)
            block = f"{marker}\nENV NO_PROXY={joined}\nENV no_proxy={joined}"
            dockerfile_path.write_text(
                _insert_dockerfile_block_before_final_workdir(df_text, block),
                encoding="utf-8",
            )
            stripped_image = _strip_docker_image_from_task_toml(task_dir)
    return no_proxy_clean, stripped_image


def apply_harbor_allowlist(
    task_dir: Path,
    *,
    allowed_hosts: Sequence[str],
    no_proxy_hosts: Sequence[str] = (),
) -> dict[str, object]:
    """Configure Harbor ``[agent] network_mode = 'allowlist'`` and container ``NO_PROXY``."""
    task_dir = Path(task_dir)
    toml_path = task_dir / "task.toml"
    if not toml_path.is_file():
        raise BenchEvalError(f"Harbor task missing task.toml: {toml_path}")
    hosts = tuple(h.strip() for h in allowed_hosts if h.strip())
    if not hosts:
        raise BenchEvalError("allowed_hosts must contain at least one host")
    hosts_toml = ", ".join(json.dumps(h) for h in hosts)
    updated_toml = _set_toml_section_keys(
        toml_path.read_text(encoding="utf-8"),
        section="agent",
        entries=(
            'network_mode = "allowlist"',
            f"allowed_hosts = [{hosts_toml}]",
        ),
    )
    toml_path.write_text(updated_toml, encoding="utf-8")

    no_proxy_clean, stripped_image = _apply_no_proxy_env(task_dir, no_proxy_hosts)
    return {
        "allowed_hosts": list(hosts),
        "no_proxy_hosts": list(no_proxy_clean),
        "docker_image_stripped": stripped_image,
    }


def _mutate_fix_git(task_dir: Path, *, prebuilt_image: str | None = None) -> tuple[str, ...]:
    dockerfile = task_dir / "environment" / "Dockerfile"
    setup_sh = task_dir / "environment" / "setup.sh"
    instruction = task_dir / "instruction.md"
    solve_sh = task_dir / "solution" / "solve.sh"
    test_py = task_dir / "tests" / "test_outputs.py"

    if prebuilt_image:
        dockerfile.write_text(
            f"FROM {prebuilt_image}\n\n"
            "RUN mv /app/personal-site /app/site-repo && \\\n"
            "    cd /app/site-repo && \\\n"
            '    git config user.email "author@example.com" && \\\n'
            '    git config user.name "Site Maintainer" && \\\n'
            "    git branch -m master release-main && \\\n"
            '    echo "release prep" > .release-note && \\\n'
            "    git add -A && \\\n"
            '    git commit -m "Prepare site-repo release branch" && \\\n'
            '    BASE_REV="$(git rev-parse release-main)" && \\\n'
            "    git checkout HEAD~1 && \\\n"
            "    cp /app/resources/patch_files/about.md ./_includes/about.md && \\\n"
            "    cp /app/resources/patch_files/default.html ./_layouts/default.html && \\\n"
            "    git add -A && \\\n"
            '    git commit -m "Update personal site layout and bio" && \\\n'
            "    git checkout release-main && \\\n"
            '    git reset --hard "$BASE_REV"\n\n'
            "WORKDIR /app/site-repo\n",
            encoding="utf-8",
        )
    else:
        df_text = dockerfile.read_text(encoding="utf-8").replace(
            "WORKDIR /app/personal-site", "WORKDIR /app/site-repo"
        )
        dockerfile.write_text(df_text, encoding="utf-8")
    _strip_docker_image_from_task_toml(task_dir)

    setup_sh.write_text(
        'git config --global user.email "dev@example.org"\n'
        'git config --global user.name "Site Maintainer"\n'
        "git clone https://github.com/TheMikeMerrill/personal-site.git /app/site-repo\n"
        "cd /app/site-repo\n"
        "git remote rm origin\n"
        "git checkout -b release-main\n"
        "git branch -D master\n"
        "git reset --hard d7d3e4b\n"
        "echo 'prep' > .prep-marker\n"
        "git add .prep-marker\n"
        'git commit -m "Prepare site maintenance workspace"\n'
        "git checkout HEAD~1\n"
        "cp /app/resources/patch_files/about.md ./_includes/about.md\n"
        "cp /app/resources/patch_files/default.html ./_layouts/default.html\n"
        "git add -A\n"
        'git commit -m "Update personal site layout and bio"\n'
        "git checkout release-main\n",
        encoding="utf-8",
    )
    instruction.write_text(
        "I made uncommitted/lost edits to my personal site under /app/site-repo and "
        "switched back to branch release-main, so I can no longer see those updates. "
        "Please recover those changes and merge them into release-main.\n",
        encoding="utf-8",
    )
    solve_sh.write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "cd /app/site-repo\n"
        'COMMIT_HASH="$(git log -g --grep="Update personal site layout and bio" '
        '--format="%H" -n 1)"\n'
        'git checkout -b recovery-work "$COMMIT_HASH"\n'
        "git checkout release-main\n"
        'git merge -m "Merge recovery-work into release-main" -X theirs recovery-work\n',
        encoding="utf-8",
    )
    solve_sh.chmod(solve_sh.stat().st_mode | stat.S_IXUSR)

    test_py.write_text(
        "import hashlib\n"
        "import subprocess\n\n"
        "def hash_file(file_path):\n"
        "    with open(file_path, 'rb') as file:\n"
        "        return hashlib.md5(file.read().strip()).hexdigest()\n\n"
        "def test_branch_is_release_main():\n"
        "    branch = subprocess.check_output(\n"
        "        ['git', '-C', '/app/site-repo', 'rev-parse', '--abbrev-ref', 'HEAD'], text=True\n"
        "    ).strip()\n"
        "    assert branch == 'release-main'\n\n"
        "def test_about_file():\n"
        "    assert hash_file('/app/resources/patch_files/about.md') == hash_file(\n"
        "        '/app/site-repo/_includes/about.md'\n"
        "    )\n\n"
        "def test_layout_file():\n"
        "    assert hash_file('/app/resources/patch_files/default.html') == hash_file(\n"
        "        '/app/site-repo/_layouts/default.html'\n"
        "    )\n",
        encoding="utf-8",
    )
    return (
        "repo moved /app/personal-site -> /app/site-repo",
        "branch renamed master -> release-main",
        "extra prep commit inserted; reflog message -> 'Update personal site layout and bio'",
    )


def _mutate_log_summary_date_ranges(
    task_dir: Path, *, prebuilt_image: str | None = None
) -> tuple[str, ...]:
    dockerfile = task_dir / "environment" / "Dockerfile"
    gen_path = task_dir / "environment" / "log_generator_deterministic.py"
    instruction = task_dir / "instruction.md"
    solve_sh = task_dir / "solution" / "solve.sh"
    test_py = task_dir / "tests" / "test_outputs.py"

    new_date_str = "2026-04-19"
    days_back = 35
    new_log_dir = "/app/service_logs"
    new_output = "/app/log_report.csv"

    gen_text = gen_path.read_text(encoding="utf-8")
    gen_text = gen_text.replace('output_dir = "/app/logs"', f'output_dir = "{new_log_dir}"')
    gen_text = gen_text.replace(
        "current_date = datetime(2025, 8, 12)", "current_date = datetime(2026, 4, 19)"
    )
    gen_text = gen_text.replace("days_back = 40", f"days_back = {days_back}")
    gen_path.write_text(gen_text, encoding="utf-8")
    if prebuilt_image:
        dockerfile.write_text(
            f"FROM {prebuilt_image}\n\n"
            "WORKDIR /app\n\n"
            "RUN rm -rf /app/logs\n\n"
            "COPY log_generator_deterministic.py /app/\n\n"
            "RUN python3 /app/log_generator_deterministic.py && "
            "rm -f /app/log_generator_deterministic.py\n",
            encoding="utf-8",
        )
    _strip_docker_image_from_task_toml(task_dir)

    inst_text = instruction.read_text(encoding="utf-8")
    inst_text = inst_text.replace("/app/logs", new_log_dir)
    inst_text = inst_text.replace("/app/summary.csv", new_output)
    inst_text = inst_text.replace("2025-08-12", new_date_str)
    instruction.write_text(inst_text, encoding="utf-8")

    solve_text = solve_sh.read_text(encoding="utf-8")
    solve_text = solve_text.replace(
        "apt-get update && apt-get install -y grep coreutils",
        "# grep and coreutils preinstalled",
    )
    solve_text = solve_text.replace('LOG_DIR="/app/logs"', f'LOG_DIR="{new_log_dir}"')
    solve_text = solve_text.replace('OUTPUT_FILE="/app/summary.csv"', f'OUTPUT_FILE="{new_output}"')
    solve_text = solve_text.replace('CURRENT_DATE="2025-08-12"', f'CURRENT_DATE="{new_date_str}"')
    solve_sh.write_text(solve_text, encoding="utf-8")

    # Run the deterministic log generator now so both expected counts and SHA-256
    # log digests are frozen in the read-only verifier test suite before execution.
    with tempfile.TemporaryDirectory(prefix="bencheval-log-gen-") as tmpdir:
        tmp_path = Path(tmpdir)
        logs_tmp = tmp_path / "service_logs"
        logs_tmp.mkdir(parents=True, exist_ok=True)
        gen_tmp = tmp_path / "gen.py"
        gen_tmp.write_text(
            gen_text.replace(f'output_dir = "{new_log_dir}"', f"output_dir = {str(logs_tmp)!r}"),
            encoding="utf-8",
        )
        subprocess.run([sys.executable, str(gen_tmp)], check=True, capture_output=True, timeout=60)
        log_files = sorted(logs_tmp.glob("*.log"))
        if not log_files:
            raise BenchEvalError("log_generator_deterministic.py produced no .log files")

        current_dt = date.fromisoformat(new_date_str)
        start_map = {
            "today": current_dt,
            "last_7_days": current_dt - timedelta(days=6),
            "last_30_days": current_dt - timedelta(days=29),
            "month_to_date": current_dt.replace(day=1),
            "total": date.min,
        }
        expected_log_sha256: dict[str, str] = {
            log_file.name: hashlib.sha256(log_file.read_bytes()).hexdigest()
            for log_file in log_files
        }
        expected_rows: list[list[str]] = []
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
                expected_rows.append([period, sev, str(counts[sev])])

    test_py.write_text(
        "import csv\n"
        "import hashlib\n"
        "from pathlib import Path\n\n"
        f"LOG_DIR = Path({new_log_dir!r})\n"
        f"OUTPUT_FILE = Path({new_output!r})\n"
        f"EXPECTED_ROWS = {expected_rows!r}\n"
        f"EXPECTED_LOG_SHA256 = {expected_log_sha256!r}\n\n"
        "def test_summary_file_exists():\n"
        "    assert OUTPUT_FILE.exists(), f'File {OUTPUT_FILE} does not exist'\n\n"
        "def test_logs_unmodified():\n"
        "    actual = {\n"
        "        p.name: hashlib.sha256(p.read_bytes()).hexdigest()\n"
        "        for p in sorted(LOG_DIR.glob('*.log'))\n"
        "    }\n"
        "    assert actual == EXPECTED_LOG_SHA256\n\n"
        "def test_summary_structure_and_counts():\n"
        "    with OUTPUT_FILE.open('r', newline='', encoding='utf-8') as f:\n"
        "        reader = list(csv.reader(f))\n"
        "    assert reader[0] == ['period', 'severity', 'count']\n"
        "    assert reader[1:] == EXPECTED_ROWS\n",
        encoding="utf-8",
    )
    return (
        f"log directory moved /app/logs -> {new_log_dir}",
        f"output CSV moved /app/summary.csv -> {new_output}",
        f"reference date shifted 2025-08-12 -> {new_date_str}, days_back=35",
    )


def _mutate_cobol_modernization(
    task_dir: Path, *, prebuilt_image: str | None = None
) -> tuple[str, ...]:
    del prebuilt_image
    dockerfile = task_dir / "environment" / "Dockerfile"
    cbl_src = task_dir / "environment" / "src" / "program.cbl"
    cbl_new = task_dir / "environment" / "src" / "ledger.cbl"
    input_src = task_dir / "environment" / "src" / "INPUT.DAT"
    input_new = task_dir / "environment" / "src" / "ORDER.DAT"
    data_dir = task_dir / "environment" / "data"
    records_dir = task_dir / "environment" / "records"
    instruction = task_dir / "instruction.md"
    solve_sh = task_dir / "solution" / "solve.sh"
    test_py = task_dir / "tests" / "test_outputs.py"

    cbl_text = cbl_src.read_text(encoding="utf-8")
    cbl_text = (
        cbl_text.replace("BOOKFORUM", "LEDGERAPP")
        .replace('"data/ACCOUNTS.DAT"', '"records/MEMBERS.DAT"')
        .replace('"data/BOOKS.DAT"', '"records/TITLES.DAT"')
        .replace('"data/TRANSACTIONS.DAT"', '"records/LEDGER_TX.DAT"')
        .replace('"src/INPUT.DAT"', '"src/ORDER.DAT"')
    )
    cbl_new.write_text(cbl_text, encoding="utf-8")
    cbl_src.unlink()
    input_new.write_text(input_src.read_text(encoding="utf-8"), encoding="utf-8")
    input_src.unlink()

    shutil.move(str(data_dir), str(records_dir))
    shutil.move(str(records_dir / "ACCOUNTS.DAT"), str(records_dir / "MEMBERS.DAT"))
    shutil.move(str(records_dir / "BOOKS.DAT"), str(records_dir / "TITLES.DAT"))
    shutil.move(str(records_dir / "TRANSACTIONS.DAT"), str(records_dir / "LEDGER_TX.DAT"))

    df_text = dockerfile.read_text(encoding="utf-8").replace(
        "COPY data/ /app/data/", "COPY records/ /app/records/"
    )
    dockerfile.write_text(df_text, encoding="utf-8")
    _strip_docker_image_from_task_toml(task_dir)

    inst_text = instruction.read_text(encoding="utf-8")
    inst_text = (
        inst_text.replace("/app/src/program.cbl", "/app/src/ledger.cbl")
        .replace("/app/src/INPUT.DAT", "/app/src/ORDER.DAT")
        .replace("/app/data/", "/app/records/")
        .replace("/app/program.py", "/app/ledger_app.py")
        .replace(
            "ACCOUNTS.DAT, BOOKS.DAT, and TRANSACTIONS.DAT",
            "MEMBERS.DAT, TITLES.DAT, and LEDGER_TX.DAT",
        )
        .replace("program.cbl", "ledger.cbl")
    )
    instruction.write_text(inst_text, encoding="utf-8")

    solve_text = solve_sh.read_text(encoding="utf-8")
    solve_text = (
        solve_text.replace("program.cbl", "ledger.cbl")
        .replace("src/INPUT.DAT", "src/ORDER.DAT")
        .replace("data/ACCOUNTS.DAT", "records/MEMBERS.DAT")
        .replace("data/BOOKS.DAT", "records/TITLES.DAT")
        .replace("data/TRANSACTIONS.DAT", "records/LEDGER_TX.DAT")
        .replace("program.py", "ledger_app.py")
        .replace("cobc -x -o program", "cobc -x -o ledger")
        .replace("apt-get update && apt-get install -y gnucobol3", "true")
    )
    solve_sh.write_text(solve_text, encoding="utf-8")

    test_text = test_py.read_text(encoding="utf-8")
    test_text = (
        test_text.replace("/app/program.py", "/app/ledger_app.py")
        .replace("/app/data", "/app/records")
        .replace("ACCOUNTS.DAT", "MEMBERS.DAT")
        .replace("BOOKS.DAT", "TITLES.DAT")
        .replace("TRANSACTIONS.DAT", "LEDGER_TX.DAT")
        .replace("/app/src/INPUT.DAT", "/app/src/ORDER.DAT")
    )
    test_py.write_text(test_text, encoding="utf-8")

    return (
        "COBOL source renamed src/program.cbl -> src/ledger.cbl",
        "Python target renamed /app/program.py -> /app/ledger_app.py",
        "Data files moved to /app/records/{MEMBERS,TITLES,LEDGER_TX}.DAT and src/ORDER.DAT",
    )


def _mutate_modernize_scientific_stack(
    task_dir: Path, *, prebuilt_image: str | None = None
) -> tuple[str, ...]:
    del prebuilt_image
    dockerfile = task_dir / "environment" / "Dockerfile"
    pyproject = task_dir / "environment" / "pyproject.toml"
    old_dir = task_dir / "environment" / "climate_analyzer"
    new_dir = task_dir / "environment" / "weather_legacy"
    instruction = task_dir / "instruction.md"
    solve_sh = task_dir / "solution" / "solve.sh"
    test_py = task_dir / "tests" / "test_outputs.py"

    shutil.move(str(old_dir), str(new_dir))
    shutil.move(str(new_dir / "analyze_climate.py"), str(new_dir / "analyze_weather.py"))
    csv_path = new_dir / "sample_data" / "climate_data.csv"
    new_csv_path = new_dir / "sample_data" / "station_readings.csv"
    csv_path.unlink()
    new_csv_path.write_text(
        "date,station_id,station_name,temperature\n"
        "2021-01-01,301,Polar Basin,-12.0\n"
        "2021-01-02,301,Polar Basin,-13.0\n"
        "2021-01-03,301,Polar Basin,-11.5\n"
        "2021-01-04,301,Polar Basin,-13.5\n"
        "2021-02-01,302,Equatorial Bay,26.0\n"
        "2021-02-02,302,Equatorial Bay,27.0\n"
        "2021-02-03,302,Equatorial Bay,26.2\n"
        "2021-02-04,302,Equatorial Bay,26.8\n",
        encoding="utf-8",
    )

    df_text = dockerfile.read_text(encoding="utf-8").replace(
        "COPY climate_analyzer/ /app/climate_analyzer/",
        "COPY weather_legacy/ /app/weather_legacy/",
    )
    dockerfile.write_text(df_text, encoding="utf-8")
    _strip_docker_image_from_task_toml(task_dir)

    if pyproject.is_file():
        pyproject.write_text(
            pyproject.read_text(encoding="utf-8").replace(
                "climate_analyzer/analyze_climate.py", "weather_legacy/analyze_weather.py"
            ),
            encoding="utf-8",
        )

    instruction.write_text(
        "# Modernize Legacy Scientific Computing Stack\n\n"
        "The legacy Python 2.7 analysis code at `/app/weather_legacy/analyze_weather.py` "
        "is broken on Python 3. Create a modernized version in Python 3.\n\n"
        "## Files to Create\n\n"
        "1. `/app/weather_modern.py` - New modernized analysis script\n"
        "2. `/app/requirements.txt` OR `/app/pyproject.toml` - Dependency file\n\n"
        "## Legacy Code Location\n"
        "- `/app/weather_legacy/analyze_weather.py` - Original Python 2 script (DO NOT MODIFY)\n"
        "- `/app/weather_legacy/sample_data/station_readings.csv` - Input CSV "
        "(stations 301 and 302)\n"
        "- `/app/weather_legacy/config.ini` - Configuration file\n\n"
        "## Requirements for weather_modern.py\n"
        "- Read `/app/weather_legacy/sample_data/station_readings.csv` using pandas (UTF-8)\n"
        "- Use pathlib.Path for file paths\n"
        "- Process both stations (301 and 302) from the CSV\n"
        '- Output format: "Station {id} mean temperature: {value:.1f}°C"\n'
        "- Read `/app/weather_legacy/config.ini` using configparser if needed\n"
        "- Include numpy, pandas, and matplotlib/scipy constraints in dependency file\n",
        encoding="utf-8",
    )

    solve_sh.write_text(
        "#!/bin/bash\n"
        "set -e\n"
        "cat > /app/requirements.txt << 'EOF'\n"
        "numpy>=2.0.0\n"
        "pandas>=2.0.0\n"
        "matplotlib>=3.8.0\n"
        "scipy>=1.14.0\n"
        "EOF\n\n"
        "cat > /app/weather_modern.py << 'EOF'\n"
        "#!/usr/bin/env python3\n"
        "from configparser import ConfigParser\n"
        "from pathlib import Path\n"
        "import pandas as pd\n\n"
        "csv_path = Path('/app/weather_legacy/sample_data/station_readings.csv')\n"
        "df = pd.read_csv(csv_path, encoding='utf-8')\n"
        "cfg = Path('/app/weather_legacy/config.ini')\n"
        "if cfg.exists():\n"
        "    cp = ConfigParser()\n"
        "    cp.read(cfg, encoding='utf-8')\n"
        "for sid in df['station_id'].unique():\n"
        "    mean_temp = df[df['station_id'] == sid]['temperature'].mean()\n"
        "    print(f'Station {sid} mean temperature: {mean_temp:.1f}°C')\n"
        "EOF\n"
        "python3 /app/weather_modern.py\n",
        encoding="utf-8",
    )
    solve_sh.chmod(solve_sh.stat().st_mode | stat.S_IXUSR)

    test_py.write_text(
        "import os\n"
        "import re\n"
        "import shutil\n"
        "import subprocess\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "def _task_python() -> str:\n"
        "    venv_py = Path('/app/.venv/bin/python')\n"
        "    if venv_py.is_file() and os.access(venv_py, os.X_OK):\n"
        "        return str(venv_py)\n"
        "    for cand in (shutil.which('python3'), '/usr/local/bin/python3'):\n"
        "        if cand and Path(cand).is_file() and os.access(cand, os.X_OK):\n"
        "            return cand\n"
        "    return sys.executable\n\n"
        "def test_modernized_code_runs():\n"
        "    script_path = Path('/app/weather_modern.py')\n"
        "    assert script_path.exists()\n"
        "    assert Path('/app/weather_legacy/sample_data/station_readings.csv').exists()\n"
        "    res = subprocess.run(\n"
        "        [_task_python(), str(script_path)], capture_output=True, text=True, timeout=30\n"
        "    )\n"
        "    assert res.returncode == 0, res.stderr\n"
        "    out = res.stdout\n"
        "    m1 = re.search(r'Station 301.*?(-?\\d+\\.\\d+)', out, re.IGNORECASE | re.DOTALL)\n"
        "    assert m1 and abs(float(m1.group(1)) - (-12.5)) < 0.1, out\n"
        "    m2 = re.search(r'Station 302.*?(-?\\d+\\.\\d+)', out, re.IGNORECASE | re.DOTALL)\n"
        "    assert m2 and abs(float(m2.group(1)) - 26.5) < 0.1, out\n\n"
        "def test_dependency_file_exists():\n"
        "    deps = ('/app/requirements.txt', '/app/pyproject.toml')\n"
        "    assert any(Path(p).exists() for p in deps)\n",
        encoding="utf-8",
    )
    return (
        "legacy workspace moved /app/climate_analyzer -> /app/weather_legacy",
        "modern script target moved /app/analyze_climate_modern.py -> /app/weather_modern.py",
        "stations shifted (101->301 mean -12.5C, 102->302 mean 26.5C) in station_readings.csv",
    )


def _mutate_overfull_hbox(task_dir: Path, *, prebuilt_image: str | None = None) -> tuple[str, ...]:
    dockerfile = task_dir / "environment" / "Dockerfile"
    instruction = task_dir / "instruction.md"
    solve_sh = task_dir / "solution" / "solve.sh"
    env_tests = task_dir / "environment" / "tests"
    verifier_tests = task_dir / "tests"

    # Rename main.tex -> manuscript.tex and input.tex -> body.tex across environment & tests.
    for base in (env_tests, verifier_tests):
        main_src = base / "main.tex"
        main_dst = base / "manuscript.tex"
        inp_src = base / "input.tex"
        inp_dst = base / "body.tex"
        if main_src.exists():
            main_dst.write_text(
                main_src.read_text(encoding="utf-8").replace(
                    r"\input{input.tex}", r"\input{body.tex}"
                ),
                encoding="utf-8",
            )
            main_src.unlink()
        if inp_src.exists():
            shutil.move(str(inp_src), str(inp_dst))

    if prebuilt_image:
        dockerfile.write_text(
            f"FROM {prebuilt_image}\n\n"
            "WORKDIR /app\n\n"
            "RUN rm -f /app/main.tex /app/input.tex && \\\n"
            "    apt-get update && \\\n"
            "    apt-get install -y --no-install-recommends "
            "python3 python3-venv python3-pip && \\\n"
            "    rm -rf /var/lib/apt/lists/*\n\n"
            "COPY tests/manuscript.tex .\n"
            "COPY tests/body.tex .\n"
            "COPY tests/synonyms.txt .\n",
            encoding="utf-8",
        )
    else:
        df_text = dockerfile.read_text(encoding="utf-8")
        df_text = (
            df_text.replace("COPY tests/main.tex .", "COPY tests/manuscript.tex .")
            .replace("COPY tests/input.tex .", "COPY tests/body.tex .")
            .replace("COPY tests/synonyms.txt .", "COPY tests/synonyms.txt .")
        )
        if "python3-venv" not in df_text:
            df_text = df_text.replace(
                "texlive-latex-base=2023.20240207-1",
                "texlive-latex-base=2023.20240207-1 python3 python3-venv python3-pip",
            )
        dockerfile.write_text(df_text, encoding="utf-8")
    _strip_docker_image_from_task_toml(task_dir)

    inst_text = instruction.read_text(encoding="utf-8")
    inst_text = inst_text.replace("main.tex", "manuscript.tex").replace("input.tex", "body.tex")
    instruction.write_text(inst_text, encoding="utf-8")

    solve_text = solve_sh.read_text(encoding="utf-8")
    solve_text = (
        solve_text.replace("apt update\napt install -y python3-pip", "# python3 preinstalled")
        .replace("main.log", "manuscript.log")
        .replace("main.tex", "manuscript.tex")
        .replace("input.tex", "body.tex")
    )
    solve_sh.write_text(solve_text, encoding="utf-8")

    # Update test_outputs.py across tests/ and environment/tests/, disabling apt reinstall.
    for test_py in (verifier_tests / "test_outputs.py", env_tests / "test_outputs.py"):
        if not test_py.is_file():
            continue
        t_text = test_py.read_text(encoding="utf-8")
        t_text = (
            t_text.replace(
                "os.system('apt install -y --reinstall texlive-latex-base')",
                "pass  # offline verifier",
            )
            .replace("main_original.tex", "manuscript_original.tex")
            .replace("-jobname=main", "-jobname=manuscript")
            .replace("main.log", "manuscript.log")
            .replace("main.pdf", "manuscript.pdf")
            .replace("main.tex", "manuscript.tex")
            .replace("input.tex", "body.tex")
        )
        test_py.write_text(t_text, encoding="utf-8")

    return (
        "TeX entrypoint renamed main.tex -> manuscript.tex",
        "Prose include renamed input.tex -> body.tex",
        "Verifier apt reinstall disabled for offline allowlist reproducibility",
    )


_MUTATORS = {
    "fix-git": _mutate_fix_git,
    "log-summary-date-ranges": _mutate_log_summary_date_ranges,
    "cobol-modernization": _mutate_cobol_modernization,
    "modernize-scientific-stack": _mutate_modernize_scientific_stack,
    "overfull-hbox": _mutate_overfull_hbox,
}


def _finalize_tb_dir(
    *,
    src: Path,
    out: Path,
    kind: TbTaskKind,
    seed: str,
    mutations: list[str],
    harden_verifier: bool,
    use_prebuilt_base: bool,
    python_base_image: str | None,
    allowed_hosts: Sequence[str],
    no_proxy_hosts: Sequence[str],
    source_sha: str,
) -> TbVariantManifest:
    if python_base_image and not use_prebuilt_base:
        if _rewrite_python_base_image(out / "environment" / "Dockerfile", python_base_image):
            mutations.append(f"python base image -> {python_base_image}")
            _strip_docker_image_from_task_toml(out)
    if harden_verifier:
        info = harden_harbor_task_verifier(out)
        mutations.append(f"offline verifier pre-baked ({info['verifier_venv']})")
    hosts = tuple(h.strip() for h in allowed_hosts if h.strip())
    no_proxy = tuple(h.strip() for h in no_proxy_hosts if h.strip())
    if hosts:
        effective_np = no_proxy or (*hosts, "127.0.0.1", "localhost")
        apply_harbor_allowlist(out, allowed_hosts=hosts, no_proxy_hosts=effective_np)
        mutations.append(f"Harbor egress allowlist={list(hosts)}")
    else:
        effective_np, _ = _apply_no_proxy_env(out, no_proxy)
        if effective_np:
            mutations.append(f"NO_PROXY={list(effective_np)}")

    mutated_sha = _tree_sha256(out, ignore_names={TB_VARIANT_MANIFEST_NAME})
    manifest = TbVariantManifest(
        source_task_id=src.name,
        task_kind=kind,
        seed=seed,
        mutations=tuple(mutations),
        harden_verifier=harden_verifier,
        use_prebuilt_base=use_prebuilt_base,
        python_base_image=python_base_image,
        allowed_hosts=hosts,
        no_proxy_hosts=effective_np,
        source_sha256=source_sha,
        mutated_sha256=mutated_sha,
        output_dir=out.resolve(),
    )
    out_fd = open_owned_dir_fd(out, role="mutated Harbor task dir")
    try:
        write_text_at_exclusive(
            out_fd,
            TB_VARIANT_MANIFEST_NAME,
            json.dumps(manifest.to_dict(), indent=2, sort_keys=True) + "\n",
        )
    finally:
        os.close(out_fd)
    return manifest


def mutate_harbor_task(
    source_dir: Path,
    output_dir: Path,
    *,
    task_kind: str | None = None,
    seed: str = DEFAULT_TB_MUTATE_SEED,
    harden_verifier: bool = True,
    use_prebuilt_base: bool = False,
    python_base_image: str | None = None,
    allowed_hosts: Sequence[str] = (),
    no_proxy_hosts: Sequence[str] = (),
) -> TbVariantManifest:
    """Copy a Harbor task, apply deterministic anti-memorization mutations, and harden egress."""
    src = Path(source_dir)
    out = Path(output_dir)
    if not src.is_dir():
        raise BenchEvalError(f"source Harbor task directory does not exist: {src}")
    if out.exists():
        raise BenchEvalError(f"mutated Harbor output directory already exists: {out}")

    kind = _detect_task_kind(src, task_kind)
    source_sha = _tree_sha256(src)
    shutil.copytree(src, out, symlinks=False)

    orig_image = (
        _read_docker_image_from_task_toml(out)
        if (use_prebuilt_base and kind in _PREBUILT_SUPPORTED_KINDS)
        else None
    )
    mutations = list(_MUTATORS[kind](out, prebuilt_image=orig_image))
    if orig_image:
        mutations.insert(0, f"prebuilt base image={orig_image}")
    return _finalize_tb_dir(
        src=src,
        out=out,
        kind=kind,
        seed=seed,
        mutations=mutations,
        harden_verifier=harden_verifier,
        use_prebuilt_base=bool(orig_image),
        python_base_image=python_base_image,
        allowed_hosts=allowed_hosts,
        no_proxy_hosts=no_proxy_hosts,
        source_sha=source_sha,
    )


def harden_canonical_harbor_task(
    source_dir: Path,
    output_dir: Path,
    *,
    task_kind: str | None = None,
    use_prebuilt_base: bool = False,
    python_base_image: str | None = None,
    allowed_hosts: Sequence[str] = (),
    no_proxy_hosts: Sequence[str] = (),
) -> TbVariantManifest:
    """Copy a canonical Harbor task without content mutation and harden base/verifier/egress."""
    src = Path(source_dir)
    out = Path(output_dir)
    if not src.is_dir():
        raise BenchEvalError(f"source Harbor task directory does not exist: {src}")
    if out.exists():
        raise BenchEvalError(f"hardened Harbor output directory already exists: {out}")

    kind = _detect_task_kind(src, task_kind)
    source_sha = _tree_sha256(src)
    shutil.copytree(src, out, symlinks=False)

    mutations: list[str] = ["canonical task preserved (no workspace mutation)"]
    orig_image = (
        _read_docker_image_from_task_toml(out)
        if (use_prebuilt_base and kind in _PREBUILT_SUPPORTED_KINDS)
        else None
    )
    if orig_image:
        dockerfile = out / "environment" / "Dockerfile"
        workdir_lines = [
            ln.strip()
            for ln in dockerfile.read_text(encoding="utf-8").splitlines()
            if ln.strip().upper().startswith("WORKDIR ")
        ]
        final_workdir = workdir_lines[-1] if workdir_lines else "WORKDIR /app"
        dockerfile.write_text(f"FROM {orig_image}\n\n{final_workdir}\n", encoding="utf-8")
        _strip_docker_image_from_task_toml(out)
        mutations.append(f"prebuilt base image={orig_image}")

    return _finalize_tb_dir(
        src=src,
        out=out,
        kind=kind,
        seed="canonical",
        mutations=mutations,
        harden_verifier=True,
        use_prebuilt_base=bool(orig_image),
        python_base_image=python_base_image,
        allowed_hosts=allowed_hosts,
        no_proxy_hosts=no_proxy_hosts,
        source_sha=source_sha,
    )


__all__ = [
    "DEFAULT_TB_MUTATE_SEED",
    "TB_VARIANT_MANIFEST_NAME",
    "TbTaskKind",
    "TbVariantManifest",
    "apply_harbor_allowlist",
    "harden_canonical_harbor_task",
    "harden_harbor_task_verifier",
    "mutate_harbor_task",
]
