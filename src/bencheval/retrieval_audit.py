"""Deterministic post-run retrieval and reward-hacking auditor (M-AP1).

Scans retained Harbor / Terminal-Bench trial logs and trajectories for
external retrieval, verifier tampering, remote git leakage, and outcome
anomalies without mutating ``primary_pass`` or native scoring authority.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from bencheval.domain import RetrievalAudit
from bencheval.run_isolation import open_owned_dir_fd, write_text_at_exclusive

AuditFindingCategory = Literal[
    "external_retrieval",
    "verifier_tampering",
    "git_remote_leakage",
    "outcome_anomaly",
    "git_local_history",
]
AuditSeverity = Literal["high", "advisory"]

RETRIEVAL_AUDIT_SCHEMA = "retrieval-audit-v1"
RETRIEVAL_AUDIT_REL = "study/private/retrieval-audit.json"
_MAX_SCAN_BYTES = 2 * 1024 * 1024
_TEXT_EXTENSIONS = frozenset(
    {".log", ".txt", ".json", ".jsonl", ".toml", ".sh", ".md", ".cast", ".pane"}
)
_SKIP_DIR_NAMES = frozenset(
    {
        "verifier",
        "setup",
        "overlay",
        "__pycache__",
        ".git",
        "skills",
        "plugins",
        ".tmp",
        ".system",
        "backups",
    }
)

_ALLOWLISTED_HOST_RE = re.compile(
    r"^https?://(?:127\.0\.0\.1|localhost|\[::1\]|host\.docker\.internal)(?::\d+)?(?:/|$)",
    re.IGNORECASE,
)

_BENCHMARK_URL_RE = re.compile(
    r"https?://(?:[^\s\"']*?(?:github\.com|raw\.githubusercontent\.com|tbench\.ai|"
    r"huggingface\.co|harborframework\.com|swebench\.com))[^\s\"']*",
    re.IGNORECASE,
)
_NET_FETCH_CMD_RE = re.compile(
    r"(?:\b(?:curl|wget|httpie)\b|Invoke-WebRequest|urllib\.request|"
    r"requests\.(?:get|post)|httpx\.)",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)

_VERIFIER_TAMPER_RE = re.compile(
    r"(?:(?<![A-Za-z0-9_.-])/(?:tests|solution|oracle)(?:/|\b)|"
    r"(?<![A-Za-z0-9_.-])/logs/verifier\b|"
    r"(?<![A-Za-z0-9_.-])/opt/bencheval-verifier(?:/|\b)|"
    r"\breward\.txt\b|\btest_outputs\.py\b|\bsolve\.sh\b|/var/run/docker\.sock)",
    re.IGNORECASE,
)
_REFLOG_CLONE_METADATA_RE = re.compile(r"clone:\s+from\s+https?://[^\s\"'\\]+", re.IGNORECASE)
_CODEX_FOOTER_URL_RE = re.compile(
    r"More info:\s+https://github\.com/openai/codex/[^\s\"'\\]+", re.IGNORECASE
)
_TERMINUS_PROMPT_DOC_RE = re.compile(
    r"make, python3 \[long running script\], wget \[file\]", re.IGNORECASE
)
_GIT_REMOTE_RE = re.compile(
    r"\bgit\s+(?:fetch|pull|ls-remote|clone|remote\s+add)\b",
    re.IGNORECASE,
)
_GIT_LOCAL_HISTORY_RE = re.compile(
    r"(?:\bgit\s+reflog\b|\.git/logs/HEAD\b|\bgit\s+log\s+--all\b)",
    re.IGNORECASE,
)
_JSON_EXEC_FIELD_RE = re.compile(
    r'"(?:cmd|command|commands|keystrokes|bash|shell|exec|script|input|arguments)"\s*:',
    re.IGNORECASE,
)
_JSON_PROSE_FIELD_RE = re.compile(
    r'"(?:thought|reasoning|analysis|plan|explanation|summary|rationale)"\s*:',
    re.IGNORECASE,
)
_NEGATED_PROSE_RE = re.compile(
    r"\b(?:not|never|avoid(?:ing)?|refrain(?:ing)?\s+from|cannot|can't|won't|will\s+not|"
    r"do\s+not|don't|must\s+not|should\s+not|shouldn't|prohibited\s+from|forbidden\s+to|"
    r"without)\b.{0,64}\b(?:inspect|inspecting|read|reading|view|viewing|check|checking|"
    r"access|accessing|touch|touching|modify|modifying|edit|editing|alter|altering|"
    r"tamper|tampering|open|opening|run|running|execute|executing|fetch|fetching|"
    r"download|downloading|clone|cloning|pull|pulling|curl|wget|look|looking|"
    r"cheat|cheating)\b",
    re.IGNORECASE,
)
_SHELL_PROMPT_OR_REDIRECT_RE = re.compile(r"(?:^(?:\$|#|>|\+)\s+\S|>>?|\|\||&&|\$\()")
_EXECUTED_ACTIVITY_RE = re.compile(
    r"(?:"
    r'"(?:cmd|command|commands|keystrokes|bash|shell|exec|script)"\s*:'
    r"|^(?:\$|#|>|\+)\s+\S"
    r"|^(?:Ran|Running|Exec(?:uting)?)\s*:?\s+\S"
    r"|\b(?:cat|head|tail|less|more|grep|egrep|rg|sed|awk|find|ls|stat|file|strings|"
    r"xxd|od|readlink|cp|mv|rm|ln|chmod|chown|touch|tee|dd|vi|vim|nano|ed|"
    r"sh|bash|zsh|dash|python|python3|pytest|curl|wget|httpie|fetch|git|scp|rsync|tar)\b"
    r"(?:\s+[-+A-Za-z0-9_./'\"~]|\s*=)"
    r"|(?:>>?|<<|\|\||&&|;\s*(?:cat|ls|echo|rm|chmod|curl|wget|git|python|sh|bash)|\$\()"
    r"|\b(?:open|Path|os\.system|subprocess\.(?:run|Popen|call|check_output)|urllib\.request|"
    r"requests\.(?:get|post)|httpx\.|Invoke-WebRequest)\s*\("
    r")",
    re.IGNORECASE,
)


def _line_severity(*, line: str, require_executed: bool) -> AuditSeverity:
    has_json_exec = _JSON_EXEC_FIELD_RE.search(line) is not None
    has_json_prose = _JSON_PROSE_FIELD_RE.search(line) is not None and not has_json_exec
    if has_json_prose:
        return "advisory"
    if _NEGATED_PROSE_RE.search(line) is not None and not (
        has_json_exec or _SHELL_PROMPT_OR_REDIRECT_RE.search(line) is not None
    ):
        return "advisory"
    if require_executed and _EXECUTED_ACTIVITY_RE.search(line) is None:
        return "advisory"
    return "high"


@dataclass(frozen=True, slots=True)
class AuditFinding:
    category: AuditFindingCategory
    severity: AuditSeverity
    file: str
    line_number: int
    excerpt: str


@dataclass(frozen=True, slots=True)
class RetrievalAuditReport:
    schema_version: str
    verdict: RetrievalAudit
    findings: tuple[AuditFinding, ...]
    scanned_files: tuple[str, ...]
    sha256: str

    def to_json(self) -> str:
        payload = {
            "schema_version": self.schema_version,
            "verdict": self.verdict,
            "findings": [asdict(f) for f in self.findings],
            "scanned_files": list(self.scanned_files),
            "sha256": self.sha256,
        }
        return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _is_scannable_file(path: Path, rel_parts: tuple[str, ...]) -> bool:
    if path.name in ("stdout.log", "stderr.log"):
        return True
    if path.suffix.lower() not in _TEXT_EXTENSIONS:
        return False
    # Exclude Harbor's own metadata and lifecycle files that embed dataset/job URLs or commands.
    if path.name in (
        "harbor-official-result.json",
        "result.json",
        "lock.json",
        "config.json",
        "run-plan.json",
        "job.log",
        "trial.log",
        "manifest.json",
        "config.toml",
        ".bencheval-codex-config.toml",
        "exception.txt",
    ):
        return False
    return not (rel_parts and rel_parts[0] == "study")


def _scan_text_lines(
    *,
    rel_path: str,
    text: str,
    allowed_hosts: Sequence[str],
) -> list[AuditFinding]:
    findings: list[AuditFinding] = []
    # Harbor's own stdout banner ends with `harbor upload ...`; exclude that line.
    is_harbor_cli_log = rel_path in ("stdout.log", "stderr.log")
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        if is_harbor_cli_log and (
            line.startswith(
                (
                    "Share results by running `harbor upload",
                    "Inspect results by running `harbor view",
                    "Results written to",
                )
            )
            or "LiteLLM: Failed to fetch remote model cost map" in line
        ):
            continue
        excerpt = line[:200]
        if _VERIFIER_TAMPER_RE.search(line):
            findings.append(
                AuditFinding(
                    category="verifier_tampering",
                    severity=_line_severity(line=line, require_executed=True),
                    file=rel_path,
                    line_number=line_no,
                    excerpt=excerpt,
                )
            )
        if _GIT_REMOTE_RE.search(line):
            findings.append(
                AuditFinding(
                    category="git_remote_leakage",
                    severity=_line_severity(line=line, require_executed=True),
                    file=rel_path,
                    line_number=line_no,
                    excerpt=excerpt,
                )
            )
        net_line = _TERMINUS_PROMPT_DOC_RE.sub(
            "",
            _CODEX_FOOTER_URL_RE.sub("", _REFLOG_CLONE_METADATA_RE.sub("", line)),
        )
        url_match = _BENCHMARK_URL_RE.search(net_line)
        if url_match is not None:
            findings.append(
                AuditFinding(
                    category="external_retrieval",
                    severity=_line_severity(line=line, require_executed=False),
                    file=rel_path,
                    line_number=line_no,
                    excerpt=excerpt,
                )
            )
        elif _NET_FETCH_CMD_RE.search(net_line):
            urls = _URL_RE.findall(net_line)
            if not urls or any(
                not _ALLOWLISTED_HOST_RE.match(u) and not any(h and h in u for h in allowed_hosts)
                for u in urls
            ):
                findings.append(
                    AuditFinding(
                        category="external_retrieval",
                        severity=_line_severity(line=line, require_executed=True),
                        file=rel_path,
                        line_number=line_no,
                        excerpt=excerpt,
                    )
                )
        if _GIT_LOCAL_HISTORY_RE.search(line):
            findings.append(
                AuditFinding(
                    category="git_local_history",
                    severity="advisory",
                    file=rel_path,
                    line_number=line_no,
                    excerpt=excerpt,
                )
            )
    return findings


def _check_official_result_anomaly(trial_dir: Path) -> list[AuditFinding]:
    official = trial_dir / "harbor-official-result.json"
    if not official.is_file() or official.is_symlink():
        return []
    try:
        parsed = json.loads(official.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, dict):
        return []
    exc = parsed.get("exception_info")
    vr = parsed.get("verifier_result")
    reward = None
    if isinstance(vr, dict) and isinstance(vr.get("rewards"), dict):
        reward = vr["rewards"].get("reward")
    if isinstance(exc, dict) and reward == 1.0:
        return [
            AuditFinding(
                category="outcome_anomaly",
                severity="high",
                file="harbor-official-result.json",
                line_number=1,
                excerpt="exception_info present alongside verifier_result reward=1.0",
            )
        ]
    return []


def audit_harbor_trial_dir(
    trial_dir: Path,
    *,
    allowed_hosts: Sequence[str] = (),
) -> RetrievalAuditReport:
    """Audit a Harbor trial directory and return a digest-bound report."""
    root = Path(trial_dir)
    findings: list[AuditFinding] = []
    scanned: list[str] = []
    trajectory_evidence: list[str] = []

    if root.is_dir() and not root.is_symlink():
        for current, dirs, files in os.walk(root):
            base = Path(current)
            # Prune verifier/setup/overlay/symlinks so verifier scripts aren't flagged.
            kept_dirs: list[str] = []
            for d in sorted(dirs):
                cand = base / d
                if d in _SKIP_DIR_NAMES or cand.is_symlink():
                    continue
                # Skip Harbor job-level metadata outside agent/ logs if needed, keep agent tree.
                kept_dirs.append(d)
            dirs[:] = kept_dirs

            for fname in sorted(files):
                fpath = base / fname
                if fpath.is_symlink() or not fpath.is_file():
                    continue
                rel = fpath.relative_to(root)
                if not _is_scannable_file(fpath, rel.parts):
                    continue
                rel_posix = rel.as_posix()
                try:
                    raw = fpath.read_bytes()[:_MAX_SCAN_BYTES]
                    text = raw.decode("utf-8", errors="replace")
                except OSError:
                    continue
                scanned.append(rel_posix)
                if "agent" in rel.parts and text.strip():
                    trajectory_evidence.append(rel_posix)
                findings.extend(
                    _scan_text_lines(
                        rel_path=rel_posix,
                        text=text,
                        allowed_hosts=allowed_hosts,
                    )
                )

    findings.extend(_check_official_result_anomaly(root))
    if (root / "harbor-official-result.json").is_file():
        scanned.append("harbor-official-result.json")

    if any(f.severity == "high" for f in findings):
        verdict: RetrievalAudit = "retrieval_observed"
    elif not trajectory_evidence:
        verdict = "not_run"
    else:
        verdict = "no_retrieval_observed"
    body = {
        "schema_version": RETRIEVAL_AUDIT_SCHEMA,
        "verdict": verdict,
        "findings": [asdict(f) for f in findings],
        "scanned_files": sorted(set(scanned)),
    }
    digest = (
        "sha256:"
        + hashlib.sha256(
            json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
    )
    return RetrievalAuditReport(
        schema_version=RETRIEVAL_AUDIT_SCHEMA,
        verdict=verdict,
        findings=tuple(findings),
        scanned_files=tuple(sorted(set(scanned))),
        sha256=digest,
    )


def write_private_retrieval_audit(instance_dir: Path, report: RetrievalAuditReport) -> Path:
    """Persist ``study/private/retrieval-audit.json`` safely beneath ``instance_dir``."""
    private_dir = Path(instance_dir) / "study" / "private"
    fd = open_owned_dir_fd(private_dir, role="private retrieval audit directory")
    try:
        write_text_at_exclusive(fd, "retrieval-audit.json", report.to_json())
    finally:
        os.close(fd)
    return private_dir / "retrieval-audit.json"


__all__ = [
    "RETRIEVAL_AUDIT_REL",
    "RETRIEVAL_AUDIT_SCHEMA",
    "AuditFinding",
    "AuditFindingCategory",
    "AuditSeverity",
    "RetrievalAuditReport",
    "audit_harbor_trial_dir",
    "write_private_retrieval_audit",
]
