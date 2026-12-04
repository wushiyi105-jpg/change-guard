"""Read-only git adapter with bounded output and resolved commit ids."""

from __future__ import annotations

import subprocess
from pathlib import Path

from change_guard.domain.errors import GitFailure, ValidationFailure

MAX_DIFF_BYTES = 4_000_000
MAX_FILE_BYTES = 1_500_000


class GitCLI:
    def __init__(self, timeout: int = 25) -> None:
        self.timeout = timeout

    @staticmethod
    def _root(repo_path: str) -> str:
        raw = str(repo_path or "").strip()
        if not raw:
            raise ValidationFailure("请填写本机 Git 仓库目录")
        path = Path(raw).expanduser()
        if not path.is_dir():
            raise ValidationFailure("目录不存在或不是文件夹")
        return str(path.resolve())

    def _run(self, repo_path: str, args: list[str], *, limit: int = MAX_DIFF_BYTES) -> bytes:
        try:
            result = subprocess.run(
                ["git", "-C", repo_path, *args],
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitFailure(f"git 命令失败：{type(exc).__name__}") from exc
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", "replace").strip().splitlines()
            raise GitFailure(message[-1] if message else f"git 退出码 {result.returncode}")
        if len(result.stdout) > limit:
            raise ValidationFailure("这次 diff 超过 4 MB，请缩小提交范围后重试")
        return result.stdout

    def resolve(self, repo_path: str, ref: str) -> str:
        root = self._root(repo_path)
        ref = str(ref or "").strip()
        if not ref or ref.startswith("-") or "\n" in ref:
            raise ValidationFailure("起点和终点必须是分支、tag 或提交 SHA")
        try:
            top = self._run(root, ["rev-parse", "--show-toplevel"], limit=4096).decode("utf-8", "replace").strip()
        except GitFailure as exc:
            raise ValidationFailure("请选择 Git 仓库根目录，不要选普通文件夹或子目录") from exc
        if Path(top).resolve() != Path(root):
            raise ValidationFailure("请选择 Git 仓库根目录，不要选子目录")
        try:
            raw = self._run(root, ["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"], limit=4096)
        except GitFailure as exc:
            raise ValidationFailure(f"无法解析修订 {ref}：{exc}") from exc
        sha = raw.decode("ascii", "replace").strip()
        if len(sha) != 40:
            raise ValidationFailure("git 没有返回完整提交 SHA")
        return sha

    def diff(self, repo_path: str, base_sha: str, head_sha: str) -> str:
        root = self._root(repo_path)
        raw = self._run(root, ["diff", "--no-ext-diff", "--no-color", "--unified=3", base_sha, head_sha, "--"])
        return raw.decode("utf-8", "replace")

    def show(self, repo_path: str, sha: str, path: str) -> str | None:
        if path.startswith("-") or "\n" in path:
            return None
        try:
            raw = self._run(self._root(repo_path), ["show", f"{sha}:{path}"], limit=MAX_FILE_BYTES)
        except (GitFailure, ValidationFailure):
            return None
        return raw.decode("utf-8", "replace")

    def python_files(self, repo_path: str, sha: str) -> list[str]:
        raw = self._run(self._root(repo_path), ["ls-tree", "-r", "--name-only", sha], limit=2_000_000)
        names = [line for line in raw.decode("utf-8", "replace").splitlines() if line.endswith(".py")]
        return names[:800]
