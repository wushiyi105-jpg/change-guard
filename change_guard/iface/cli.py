"""Command line entrypoint."""

from __future__ import annotations

import argparse
import os

from change_guard.adapters.db import SQLiteReviewStore
from change_guard.adapters.git_cli import GitCLI
from change_guard.app.reviews import ReviewService
from change_guard.domain.errors import DomainError
from change_guard.paths import DATA_ROOT


def _store() -> SQLiteReviewStore:
    store = SQLiteReviewStore(os.environ.get(
        "CHANGE_GUARD_DB", str(DATA_ROOT / "change-guard.db")))
    store.init()
    return store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="change-guard", description="Evidence-first local diff review")
    sub = parser.add_subparsers(dest="command")
    review = sub.add_parser("review", help="create a review from two git revisions")
    review.add_argument("repo_path")
    review.add_argument("base_ref")
    review.add_argument("head_ref")
    review.add_argument("--title", default="")
    sub.add_parser("version", help="print version")
    args = parser.parse_args(argv)
    if args.command == "version":
        print("0.2.2")
        return 0
    if args.command != "review":
        parser.print_help()
        return 2
    try:
        item = ReviewService(GitCLI(), _store()).create(args.repo_path, args.base_ref, args.head_ref, args.title)
    except DomainError as exc:
        print(f"error: {exc}")
        return 1
    print(f"{item.id} {item.risk.upper()} {item.summary['files']} files +{item.summary['additions']}/-{item.summary['deletions']}")
    print(f"impact={item.summary['impacts']} findings={len(item.findings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
