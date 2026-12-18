"""Path and identifier guards for repo-scoped operations."""

from __future__ import annotations

import os
import re
import stat
import tempfile
from collections.abc import Sequence
from pathlib import Path

from bencheval.exceptions import BenchEvalError

_INSTANCE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def ensure_resolved_under_root(path: Path, root: Path, *, what: str) -> Path:
    """Return ``path`` if it resolves inside ``root``; otherwise raise."""
    try:
        resolved = path.resolve()
        root_resolved = root.resolve()
    except (OSError, ValueError) as e:
        raise BenchEvalError(f"{what} path is invalid: {path!s}") from e
    try:
        resolved.relative_to(root_resolved)
    except ValueError as e:
        raise BenchEvalError(f"{what} escapes repository root: {resolved}") from e
    return resolved


def validate_control_plane_instance_id(instance_id: str) -> str:
    if not instance_id or not _INSTANCE_ID_PATTERN.fullmatch(instance_id):
        raise BenchEvalError(
            f"invalid instance_id {instance_id!r}: use alphanumeric, dot, underscore, hyphen",
        )
    return instance_id


def symlink_component_in_path(path: Path) -> Path | None:
    """Return the first existing symlink component in ``path`` without resolving it."""
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current /= part
        if current.is_symlink():
            # macOS exposes root-owned compatibility aliases such as
            # /var -> /private/var and /tmp -> /private/tmp.
            if current.parent == Path(absolute.anchor) and os.lstat(current).st_uid == 0:
                continue
            return current
    return None


def ensure_output_does_not_alias_inputs(
    output_path: Path,
    input_paths: Sequence[Path | None],
    *,
    output_role: str = "output",
) -> None:
    """Refuse outputs containing symlinks, targeting directories, or aliasing an input."""
    symlink = symlink_component_in_path(output_path)
    if symlink is not None:
        raise BenchEvalError(f"{output_role} contains a symlink component: {symlink}")

    out_abs = Path(os.path.abspath(output_path))
    out_resolved = output_path.resolve()
    out_lstat: os.stat_result | None = None
    try:
        out_lstat = os.lstat(out_abs)
    except FileNotFoundError:
        out_lstat = None
    except OSError as exc:
        raise BenchEvalError(f"cannot inspect {output_role} {output_path}: {exc}") from exc

    if out_lstat is not None:
        if stat.S_ISLNK(out_lstat.st_mode):
            raise BenchEvalError(f"{output_role} must not be a symlink: {output_path}")
        if stat.S_ISDIR(out_lstat.st_mode):
            raise BenchEvalError(f"{output_role} points to a directory: {output_path}")

    for inp in input_paths:
        if inp is None:
            continue
        inp_abs = Path(os.path.abspath(inp))
        if out_abs == inp_abs or out_resolved == inp.resolve():
            raise BenchEvalError(
                f"{output_role} must not alias input path {inp} (resolved: {out_resolved})",
            )
        if out_lstat is not None:
            try:
                inp_stat = os.stat(inp_abs)
            except OSError:
                inp_stat = None
            if inp_stat is not None and (
                (out_lstat.st_dev, out_lstat.st_ino) == (inp_stat.st_dev, inp_stat.st_ino)
            ):
                raise BenchEvalError(
                    f"{output_role} aliases input file {inp} (same inode); refusing to overwrite",
                )
            try:
                if os.path.samefile(out_abs, inp_abs):
                    raise BenchEvalError(
                        f"{output_role} aliases input file {inp}; refusing to overwrite",
                    )
            except OSError:
                pass


def write_checked_text_output(
    output_path: Path,
    text: str,
    *,
    input_paths: Sequence[Path | None] = (),
    exclusive: bool = False,
    output_role: str = "output",
) -> None:
    """Write UTF-8 text safely without aliasing inputs or corrupting existing targets."""
    ensure_output_does_not_alias_inputs(output_path, input_paths, output_role=output_role)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        try:
            descriptor = os.open(output_path, flags, 0o600)
        except OSError as exc:
            label = (
                f"exclusive output ({output_role})"
                if output_role != "output"
                else "exclusive output"
            )
            raise BenchEvalError(
                f"cannot create {label} {output_path}: {exc}",
            ) from exc
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        return

    tmp_path: Path | None = None
    try:
        fd, raw_tmp = tempfile.mkstemp(
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            dir=output_path.parent,
        )
        tmp_path = Path(raw_tmp)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        ensure_output_does_not_alias_inputs(output_path, input_paths, output_role=output_role)
        os.replace(tmp_path, output_path)
        tmp_path = None
    except OSError as exc:
        raise BenchEvalError(f"cannot write {output_role} {output_path}: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
