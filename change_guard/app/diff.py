"""Parse unified git diffs into file and hunk objects."""

from __future__ import annotations

import re

from change_guard.domain.records import ChangedFile, DiffLine, Hunk

DIFF_HEADER = re.compile(r"^diff --git a/(.*?) b/(.*)$")
HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


def parse_diff(text: str) -> list[ChangedFile]:
    files: list[ChangedFile] = []
    current: dict | None = None
    hunk: dict | None = None

    def flush_hunk() -> None:
        nonlocal hunk
        if current is None or hunk is None:
            hunk = None
            return
        current["hunks"].append(Hunk(
            header=hunk["header"],
            old_start=hunk["old_start"],
            old_count=hunk["old_count"],
            new_start=hunk["new_start"],
            new_count=hunk["new_count"],
            lines=hunk["lines"],
        ))
        hunk = None

    def flush_file() -> None:
        nonlocal current
        flush_hunk()
        if current is None:
            return
        additions = sum(1 for item in current["hunks"] for line in item.lines if line.kind == "add")
        deletions = sum(1 for item in current["hunks"] for line in item.lines if line.kind == "remove")
        files.append(ChangedFile(
            path=current["path"],
            old_path=current["old_path"],
            status=current["status"],
            additions=current["additions"] if current["additions"] is not None else additions,
            deletions=current["deletions"] if current["deletions"] is not None else deletions,
            binary=current["binary"],
            hunks=current["hunks"],
        ))
        current = None

    for line in text.splitlines():
        if line.startswith("diff --git "):
            flush_file()
            match = DIFF_HEADER.match(line)
            path = match.group(2) if match else line.split(" b/")[-1]
            current = {
                "path": path, "old_path": path, "status": "modified", "additions": None,
                "deletions": None, "binary": False, "hunks": [],
            }
            continue
        if current is None:
            continue
        if line.startswith("new file mode"):
            current["status"] = "added"
            current["old_path"] = ""
            continue
        if line.startswith("deleted file mode"):
            current["status"] = "deleted"
            current["path"] = current["old_path"]
            continue
        if line.startswith("rename from "):
            current["old_path"] = line[len("rename from "):]
            current["status"] = "renamed"
            continue
        if line.startswith("rename to "):
            current["path"] = line[len("rename to "):]
            current["status"] = "renamed"
            continue
        if line.startswith("Binary files ") or line == "GIT binary patch":
            current["binary"] = True
            continue
        if line.startswith("--- "):
            value = line[4:]
            if value != "/dev/null":
                current["old_path"] = value[2:] if value.startswith("a/") else value
            continue
        if line.startswith("+++ "):
            value = line[4:]
            if value == "/dev/null":
                current["status"] = "deleted"
            else:
                current["path"] = value[2:] if value.startswith("b/") else value
            continue
        match = HUNK_HEADER.match(line)
        if match:
            flush_hunk()
            hunk = {
                "header": line,
                "old_start": int(match.group(1)),
                "old_count": int(match.group(2) or 1),
                "new_start": int(match.group(3)),
                "new_count": int(match.group(4) or 1),
                "lines": [],
                "old_line": int(match.group(1)),
                "new_line": int(match.group(3)),
            }
            continue
        if hunk is None:
            continue
        if line.startswith("\\"):
            hunk["lines"].append(DiffLine("meta", None, None, line))
            continue
        prefix, body = line[:1], line[1:]
        if prefix == "+":
            hunk["lines"].append(DiffLine("add", None, hunk["new_line"], body))
            hunk["new_line"] += 1
        elif prefix == "-":
            hunk["lines"].append(DiffLine("remove", hunk["old_line"], None, body))
            hunk["old_line"] += 1
        elif prefix == " ":
            hunk["lines"].append(DiffLine("context", hunk["old_line"], hunk["new_line"], body))
            hunk["old_line"] += 1
            hunk["new_line"] += 1
    flush_file()
    return files
