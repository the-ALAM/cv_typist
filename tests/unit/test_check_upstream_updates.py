from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "tools" / "check_upstream_updates.py"


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def _write(repo: Path, relative_path: str, content: str) -> None:
    path = repo / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", message)


@dataclass(frozen=True, slots=True)
class Repositories:
    upstream: Path
    local: Path


@pytest.fixture
def repositories(tmp_path: Path) -> Repositories:
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    _git(upstream, "init", "-b", "main")
    _git(upstream, "config", "user.email", "upstream@example.com")
    _git(upstream, "config", "user.name", "Upstream")
    _write(upstream, "CLAUDE.md", "shared profile\n")
    _write(upstream, "src/framework.py", "VERSION = 1\n")
    _write(upstream, "src/localized.py", "BASE = True\n")
    _write(upstream, "src/removed.py", "REMOVE_ME = True\n")
    _commit(upstream, "base")
    _git(upstream, "tag", "v1.0.0")

    local = tmp_path / "local"
    _git(tmp_path, "clone", str(upstream), str(local))
    _git(local, "config", "user.email", "local@example.com")
    _git(local, "config", "user.name", "Local")
    _write(local, "CLAUDE.md", "local profile\n")
    _write(local, "src/localized.py", "LOCAL = True\n")
    _commit(local, "personalize")

    _write(upstream, "CLAUDE.md", "upstream profile\n")
    _write(upstream, "src/framework.py", "VERSION = 2\n")
    _write(upstream, "src/localized.py", "UPSTREAM = True\n")
    (upstream / "src" / "removed.py").unlink()
    _write(upstream, "src/new.py", "NEW = True\n")
    _commit(upstream, "release")
    _git(upstream, "tag", "v2.0.0")
    return Repositories(upstream=upstream, local=local)


def _run(
    repo: Path,
    *args: str,
    stdin: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo,
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def test_preview_reports_expected_statuses(repositories: Repositories) -> None:
    result = _run(repositories.local, "--tag", "v2.0.0", "--dry-run")

    assert result.returncode == 0, result.stderr
    assert "CLAUDE.md" in result.stdout and "conflict" in result.stdout
    assert "src/framework.py" in result.stdout and "modified" in result.stdout
    assert "src/new.py" in result.stdout and "new-upstream" in result.stdout
    assert "src/removed.py" in result.stdout and "deleted-upstream" in result.stdout
    assert "src/localized.py" in result.stdout
    assert "Local hash" in result.stdout and "Upstream hash" in result.stdout


def test_branch_name_is_rejected(repositories: Repositories) -> None:
    result = _run(repositories.local, "--tag", "main", "--dry-run")

    assert result.returncode == 2
    assert "not an available tag" in result.stderr


def test_apply_refuses_dirty_working_tree(repositories: Repositories) -> None:
    _write(repositories.local, "dirty.txt", "not committed\n")

    result = _run(repositories.local, "--tag", "v2.0.0", "--apply", "--yes")

    assert result.returncode == 2
    assert "working tree is not clean" in result.stderr


def test_apply_updates_framework_files_but_keeps_personalized_conflict(
    repositories: Repositories,
) -> None:
    result = _run(repositories.local, "--tag", "v2.0.0", "--apply", "--yes")

    assert result.returncode == 0, result.stderr
    assert (repositories.local / "src/framework.py").read_text() == "VERSION = 2\n"
    assert (repositories.local / "src/localized.py").read_text() == "UPSTREAM = True\n"
    assert (repositories.local / "src/new.py").read_text() == "NEW = True\n"
    assert not (repositories.local / "src/removed.py").exists()
    assert (repositories.local / "CLAUDE.md").read_text() == "local profile\n"
    assert "Files updated: 4" in result.stdout
    assert "Files kept: 1" in result.stdout


@pytest.mark.parametrize(
    ("choice", "expected"),
    [("k\n", "local profile\n"), ("t\n", "upstream profile\n")],
)
def test_interactive_conflict_choice(
    repositories: Repositories, choice: str, expected: str
) -> None:
    result = _run(repositories.local, "--tag", "v2.0.0", "--apply", stdin=choice)

    assert result.returncode == 0, result.stderr
    assert (repositories.local / "CLAUDE.md").read_text() == expected
    assert "--- local/CLAUDE.md" in result.stdout
    assert "+++ upstream/v2.0.0/CLAUDE.md" in result.stdout


def test_manual_merge_writes_reject_file(repositories: Repositories) -> None:
    result = _run(repositories.local, "--tag", "v2.0.0", "--apply", stdin="m\n")

    reject = repositories.local / "CLAUDE.md.rej"
    assert result.returncode == 0, result.stderr
    assert reject.exists()
    assert "local profile" in reject.read_text()
    assert (repositories.local / "CLAUDE.md").read_text() == "local profile\n"
    assert "Needs manual merge: 1" in result.stdout


def test_no_tags_lists_gracefully(tmp_path: Path) -> None:
    upstream = tmp_path / "untagged-upstream"
    upstream.mkdir()
    _git(upstream, "init", "-b", "main")
    _git(upstream, "config", "user.email", "upstream@example.com")
    _git(upstream, "config", "user.name", "Upstream")
    _write(upstream, "README.md", "untagged\n")
    _commit(upstream, "initial")
    local = tmp_path / "untagged-local"
    _git(tmp_path, "clone", str(upstream), str(local))

    result = _run(local, "--dry-run")

    assert result.returncode == 0, result.stderr
    assert "No tags are available" in result.stdout
    assert "Create or fetch a tagged release" in result.stdout
