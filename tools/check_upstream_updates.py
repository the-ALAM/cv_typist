#!/usr/bin/env python3
"""Preview and safely apply files from an upstream tagged release.

Run with: uv run python tools/check_upstream_updates.py --dry-run
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

PERSONALIZED_FILES: Final = (
    "CLAUDE.md", "skills/01-candidate-profile.md", "skills/02-behavioral-profile.md",
    "skills/03-writing-style.md", "data/master.yaml", "data/config.yaml", "documents/",
    "templates/", "output/", ".env",
)
MISSING_HASH: Final = "-"
Status = Literal[
    "unchanged", "modified", "conflict", "new-upstream", "deleted-upstream", "missing-local"
]


class UpdateError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class FileChange:
    path: str
    local: bytes | None
    upstream: bytes | None
    base: bytes | None
    status: Status
    personalized: bool

    @property
    def local_hash(self) -> str:
        return _short_hash(self.local)

    @property
    def upstream_hash(self) -> str:
        return _short_hash(self.upstream)


@dataclass(frozen=True, slots=True)
class Summary:
    updated: int = 0
    kept: int = 0
    manual: int = 0
    unchanged: int = 0


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[bytes]:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    if check and result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise UpdateError(f"git {' '.join(args)} failed: {detail}")
    return result


def _repo_root() -> Path:
    result = _git(Path.cwd(), "rev-parse", "--show-toplevel")
    return Path(result.stdout.decode().strip())


def _fetch_tags(root: Path, remote: str) -> None:
    print(f"Fetching tags from {remote}...")
    _git(root, "fetch", remote, "--tags")


def _available_tags(root: Path) -> list[str]:
    result = _git(root, "tag", "--list", "--sort=-version:refname")
    return [line for line in result.stdout.decode().splitlines() if line]


def _choose_tag(tags: list[str]) -> str | None:
    if not tags:
        print("No tags are available after fetch.")
        print("Create or fetch a tagged release, then run this command again.")
        return None
    print("Available tags:")
    for index, tag in enumerate(tags, start=1):
        print(f"  {index}. {tag}")
    while True:
        choice = input("Choose a tag by number or exact name: ").strip()
        if choice in tags:
            return choice
        if choice.isdigit() and 1 <= int(choice) <= len(tags):
            return tags[int(choice) - 1]
        print("Choose one of the listed tags.")


def _resolve_tag(root: Path, tag: str, available: list[str]) -> str:
    if tag not in available:
        raise UpdateError(f"{tag!r} is not an available tag; branches are not accepted")
    result = _git(root, "rev-parse", "--verify", f"tags/{tag}^{{commit}}")
    return result.stdout.decode().strip()


def _blob(root: Path, revision: str, path: str) -> bytes | None:
    result = _git(root, "show", f"{revision}:{path}", check=False)
    if result.returncode == 0:
        return result.stdout
    return None


def _changed_paths(root: Path, base: str, revision: str) -> set[str]:
    result = _git(root, "diff", "--name-only", "-z", base, revision)
    return {item.decode("utf-8") for item in result.stdout.split(b"\0") if item}


def _is_personalized(path: str) -> bool:
    return any(
        path == entry or (entry.endswith("/") and path.startswith(entry))
        for entry in PERSONALIZED_FILES
    )


def _classify(
    local: bytes | None, upstream: bytes | None, base: bytes | None, *, personalized: bool
) -> Status:
    if local == upstream:
        return "unchanged"
    if personalized and local != base and upstream != base:
        return "conflict"
    if local is None and base is None and upstream is not None:
        return "new-upstream"
    if local is None and upstream is not None:
        return "missing-local"
    if upstream is None:
        return "deleted-upstream"
    return "modified"


def _collect_changes(root: Path, tag_commit: str) -> list[FileChange]:
    head = _git(root, "rev-parse", "HEAD").stdout.decode().strip()
    base = _git(root, "merge-base", head, tag_commit).stdout.decode().strip()
    paths = _changed_paths(root, base, head) | _changed_paths(root, base, tag_commit)
    changes: list[FileChange] = []
    for path in sorted(paths):
        local = _blob(root, head, path)
        upstream = _blob(root, tag_commit, path)
        base_blob = _blob(root, base, path)
        personalized = _is_personalized(path)
        changes.append(
            FileChange(
                path=path,
                local=local,
                upstream=upstream,
                base=base_blob,
                status=_classify(local, upstream, base_blob, personalized=personalized),
                personalized=personalized,
            )
        )
    return changes


def _short_hash(content: bytes | None) -> str:
    if content is None:
        return MISSING_HASH
    return hashlib.sha256(content).hexdigest()[:8]


def _print_table(changes: list[FileChange]) -> None:
    headers = ("File", "Local hash", "Upstream hash", "Status")
    rows = [(item.path, item.local_hash, item.upstream_hash, item.status) for item in changes]
    widths = [len(header) for header in headers]
    for row in rows:
        widths = [max(width, len(value)) for width, value in zip(widths, row, strict=True)]
    print("  ".join(header.ljust(width) for header, width in zip(headers, widths, strict=True)))
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print("  ".join(value.ljust(width) for value, width in zip(row, widths, strict=True)))
    if not rows:
        print("No files differ between HEAD and the selected tag.")


def _unified_diff(change: FileChange, tag: str) -> str:
    local = (change.local or b"").decode("utf-8", errors="replace").splitlines(keepends=True)
    upstream = (change.upstream or b"").decode("utf-8", errors="replace").splitlines(True)
    return "".join(
        difflib.unified_diff(
            local,
            upstream,
            fromfile=f"local/{change.path}",
            tofile=f"upstream/{tag}/{change.path}",
        )
    )


def _write_upstream(root: Path, change: FileChange) -> None:
    destination = root / change.path
    if change.upstream is None:
        if destination.exists():
            destination.unlink()
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(change.upstream)


def _resolve_conflicts(
    root: Path, changes: list[FileChange], tag: str, *, assume_yes: bool
) -> tuple[set[str], int, int]:
    take_upstream: set[str] = set()
    kept = 0
    manual = 0
    for change in changes:
        if change.status != "conflict":
            continue
        diff = _unified_diff(change, tag)
        print(f"\nConflict: {change.path}\n{diff}", end="")
        if assume_yes:
            print("Keeping local (--yes).")
            kept += 1
            continue
        while True:
            choice = input("[k]eep local / [t]ake upstream / [m]erge manually / [a]bort: ").lower()
            if choice == "k":
                kept += 1
                break
            if choice == "t":
                take_upstream.add(change.path)
                break
            if choice == "m":
                reject = root / f"{change.path}.rej"
                reject.parent.mkdir(parents=True, exist_ok=True)
                reject.write_text(diff, encoding="utf-8")
                print(f"Wrote {reject.relative_to(root)}; local file was kept.")
                manual += 1
                break
            if choice == "a":
                raise UpdateError("aborted by user before framework files were updated")
            print("Enter k, t, m, or a.")
    return take_upstream, kept, manual


def _apply(root: Path, changes: list[FileChange], tag: str, *, assume_yes: bool) -> Summary:
    if _git(root, "status", "--porcelain").stdout:
        raise UpdateError("working tree is not clean; commit or stash changes before --apply")
    selected, kept, manual = _resolve_conflicts(root, changes, tag, assume_yes=assume_yes)
    updated = 0
    unchanged = 0
    for change in changes:
        if change.status == "unchanged":
            unchanged += 1
        elif not change.personalized or change.path in selected:
            _write_upstream(root, change)
            updated += 1
        elif change.status != "conflict":
            kept += 1
    return Summary(updated=updated, kept=kept, manual=manual, unchanged=unchanged)


def _print_summary(summary: Summary) -> None:
    print("\nSummary")
    print(f"Files updated: {summary.updated}")
    print(f"Files kept: {summary.kept}")
    print(f"Needs manual merge: {summary.manual}")
    print(f"Unchanged: {summary.unchanged}")
    print("Review the working tree and commit the changes yourself when ready.")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Preview or apply an upstream tagged release.")
    parser.add_argument("--upstream", default="origin", help="Git remote to fetch (default: origin)")
    parser.add_argument("--tag", help="Tagged release to compare; branches are rejected")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Write safe updates to the working tree")
    mode.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    parser.add_argument(
        "--yes", action="store_true", help="Keep local versions for conflicts without prompting"
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        root = _repo_root()
        _fetch_tags(root, args.upstream)
        tags = _available_tags(root)
        tag = args.tag or _choose_tag(tags)
        if tag is None:
            return 0
        tag_commit = _resolve_tag(root, tag, tags)
        changes = _collect_changes(root, tag_commit)
        _print_table(changes)
        if not args.apply:
            print("\nDry run only; no files were written.")
            return 0
        _print_summary(_apply(root, changes, tag, assume_yes=args.yes))
        return 0
    except (UpdateError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
