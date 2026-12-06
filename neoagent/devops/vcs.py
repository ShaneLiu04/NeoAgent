"""Git VCS introspection, review-package builder, and Git Worktree isolation.

Supports ``using-git-worktrees`` and ``subagent-driven-development`` workflows:
- Isolated worktrees keep AI coding experiments off the engineer's main branch.
- ``build_review_package`` writes commit log + diffstat + unified diff to an
  artifact file so reviewer sub-agents read one bounded file instead of bloating
  orchestrator context.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

_UNTRACKED_MAX_BYTES = 256 * 1024
_PYCACHE = "__pycache__"
# Untracked *source* files are reviewed (a coder that never stages its new module must not
# bypass review); tool-generated config and docs (devops.toml, scaffold, spec archives) are not.
_UNTRACKED_CODE_SUFFIXES = frozenset(
    {
        ".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".rs", ".java",
        ".kt", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".rb", ".php", ".swift", ".scala",
        ".sql", ".sh", ".ps1",
    }
)
_UNTRACKED_NOISE_PREFIXES = (
    ".neoagent-devops/",
    ".pytest_cache/",
    ".ruff_cache/",
    ".mypy_cache/",
    "node_modules/",
    ".venv/",
)


class VcsError(Exception):
    """Raised when a git command fails."""


def _run_git(root: Path, *args: str, timeout: int = 60) -> str:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VcsError(f"git execution failed: {exc}") from exc
    if proc.returncode != 0:
        raise VcsError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def is_git_repo(root: Path) -> bool:
    try:
        out = _run_git(root, "rev-parse", "--is-inside-work-tree")
        return out.strip() == "true"
    except VcsError:
        return False


def _has_commit(root: Path, rev: str) -> bool:
    try:
        _run_git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{rev}^{{commit}}")
        return True
    except VcsError:
        return False


def _resolve_base(root: Path, base: str) -> str | None:
    """Return a resolvable base revision, or ``None`` when the repository has no commits yet.

    Raises instead of silently diffing against nothing: a wrong base would hide every
    committed change from review.
    """
    if not _has_commit(root, "HEAD"):
        return None
    sibling = {"main": "master", "master": "main"}.get(base)
    for cand in (base, f"origin/{base}", sibling, f"origin/{sibling}" if sibling else None):
        if cand and _has_commit(root, cand):
            return cand
    raise VcsError(f"Base revision {base!r} not found; set [project].base_branch in devops.toml")


def _untracked_files(root: Path) -> list[str]:
    try:
        out = _run_git(root, "ls-files", "--others", "--exclude-standard", "-z")
    except VcsError:
        return []
    paths = (p.replace("\\", "/") for p in out.split("\0") if p)
    return [
        p
        for p in paths
        if Path(p).suffix.lower() in _UNTRACKED_CODE_SUFFIXES
        and not p.startswith(_UNTRACKED_NOISE_PREFIXES)
        and f"/{_PYCACHE}/" not in f"/{p}"
    ]


def _untracked_file_diffs(root: Path) -> str:
    """Synthesize ``new file`` diffs so files the coder created but never staged are reviewed."""
    chunks: list[str] = []
    for rel in _untracked_files(root):
        path = root / rel
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > _UNTRACKED_MAX_BYTES:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\0" in raw:
            continue
        lines = raw.decode("utf-8", errors="replace").splitlines()
        body = "".join(f"+{ln}\n" for ln in lines)
        chunks.append(
            f"diff --git a/{rel} b/{rel}\nnew file mode 100644\n--- /dev/null\n+++ b/{rel}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n{body}"
        )
    return "".join(chunks)


def diff_against(root: Path, base: str = "main", context_lines: int = 3) -> str:
    """Return unified diff combining base...HEAD commits, worktree edits and untracked files."""
    ctx_flag = f"-U{max(0, context_lines)}"
    resolved = _resolve_base(root, base)
    parts: list[str] = []
    if resolved is not None:
        parts.append(_run_git(root, "diff", "--no-color", ctx_flag, f"{resolved}...HEAD", "--"))
        parts.append(_run_git(root, "diff", "--no-color", ctx_flag, "HEAD", "--"))
    else:
        parts.append(_run_git(root, "diff", "--no-color", ctx_flag, "--"))
    parts.append(_untracked_file_diffs(root))
    text = "\n".join(p.rstrip("\n") for p in parts if p.strip())
    return f"{text}\n" if text else ""


def changed_files(root: Path, base: str = "main") -> list[str]:
    resolved = _resolve_base(root, base)
    names: list[str] = []
    if resolved is not None:
        names.extend(_run_git(root, "diff", "--name-only", f"{resolved}...HEAD", "--").splitlines())
        names.extend(_run_git(root, "diff", "--name-only", "HEAD", "--").splitlines())
    else:
        names.extend(_run_git(root, "diff", "--name-only", "--").splitlines())
    names.extend(_untracked_files(root))
    return sorted({n.strip().replace("\\", "/") for n in names if n.strip()})


def count_changed_lines(diff_text: str) -> int:
    count = 0
    for line in diff_text.splitlines():
        if line.startswith(("+++", "---")):
            continue
        if line.startswith(("+", "-")):
            count += 1
    return count


def build_review_package(root: Path, base: str, output_file: Path) -> Path:
    """Create a self-contained review package file (commit log + stat + diff)."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    sections: list[str] = [f"# Review Package (base={base})"]
    if is_git_repo(root):
        try:
            log_out = _run_git(root, "log", "--oneline", f"{base}..HEAD")
            sections.append("## Commits\n```\n" + (log_out.strip() or "(uncommitted working tree)") + "\n```")
        except VcsError:
            pass
        diff_body = diff_against(root, base, context_lines=5)
    else:
        diff_body = ""
    sections.append("## Unified Diff\n```diff\n" + diff_body + "\n```")
    output_file.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    return output_file


def create_isolated_worktree(root: Path, loop_id: str, base: str = "HEAD") -> Path:
    """Create an isolated git worktree under ``.neoagent-devops/worktrees/<loop_id>``."""
    wt_dir = (root / ".neoagent-devops" / "worktrees" / loop_id).resolve()
    branch_name = f"neoagent/{loop_id.lower()}"
    wt_dir.parent.mkdir(parents=True, exist_ok=True)
    _run_git(root, "worktree", "add", "-B", branch_name, str(wt_dir), base)
    return wt_dir


def remove_worktree(root: Path, worktree_path: Path) -> None:
    """Cleanly remove an isolated git worktree."""
    if worktree_path.exists():
        _run_git(root, "worktree", "remove", "--force", str(worktree_path))
