from __future__ import annotations

import subprocess
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def make_repo(tmp_path: Path) -> tuple[Path, str, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.com")
    (repo / "app.py").write_text(
        "def cancel(order_id, reason):\n    return order_id\n\n\ndef helper():\n    return 1\n", encoding="utf-8")
    (repo / "consumer.py").write_text("from app import cancel\n\n\ndef use():\n    return cancel(1, 'x')\n",
                                      encoding="utf-8")
    (repo / "caller.py").write_text("from app import helper\n\n\ndef value():\n    return helper()\n",
                                    encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_app.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "app.py").write_text(
        "def cancel(order_id):\n    return order_id\n\n\ndef helper():\n    return 2\n", encoding="utf-8")
    (repo / "consumer.py").write_text("from app import cancel\n\n\ndef use():\n    return cancel(1)\n",
                                      encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "change signature")
    head = git(repo, "rev-parse", "HEAD")
    return repo, base, head
