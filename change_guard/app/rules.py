"""Deterministic review rules grounded in diff hunks and AST facts."""

from __future__ import annotations

import ast
import re

from change_guard.domain.records import ChangedFile, Finding, Impact

TEST_PATH = re.compile(r"(^|/)(tests?|__tests__)/|(^|/)test_[^/]+\.py$|_test\.py$")


def _signature(node: ast.AST) -> str:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args = node.args
        parts = [arg.arg for arg in args.posonlyargs + args.args]
        if args.vararg:
            parts.append(f"*{args.vararg.arg}")
        if args.kwarg:
            parts.append(f"**{args.kwarg.arg}")
        return "(" + ", ".join(parts) + ")"
    if isinstance(node, ast.ClassDef):
        bases = []
        for base in node.bases:
            if isinstance(base, ast.Name):
                bases.append(base.id)
            elif isinstance(base, ast.Attribute):
                bases.append(base.attr)
        return "(" + ", ".join(bases) + ")"
    return ""


def public_symbols(text: str | None) -> dict[str, dict]:
    if not text:
        return {}
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    symbols: dict[str, dict] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.startswith("_"):
                continue
            symbols[node.name] = {
                "name": node.name,
                "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                "signature": _signature(node),
                "line": node.lineno,
            }
    return symbols


def build_findings(files: list[ChangedFile], impacts: list[Impact],
                   base_symbols: dict[str, dict[str, dict]],
                   head_symbols: dict[str, dict[str, dict]]) -> list[Finding]:
    findings: list[Finding] = []
    changed_paths = {file.path for file in files}
    test_touched = any(TEST_PATH.search(path) for path in changed_paths)

    for path, old_symbols in base_symbols.items():
        new_symbols = head_symbols.get(path, {})
        for name, old in old_symbols.items():
            new = new_symbols.get(name)
            evidence = [{"path": path, "line": old["line"], "side": "base", "text": f"{old['kind']} {name}{old['signature']}"}]
            if new is None:
                findings.append(Finding(
                    id=f"symbol-removed-{len(findings) + 1}",
                    severity="high",
                    title=f"公开符号被移除：{name}",
                    detail=f"`{path}` 中的公开{old['kind']} `{name}` 在终点提交不存在。调用方可能直接导入或继承它。",
                    evidence=evidence,
                    checklist=[f"检索 `{name}` 的所有调用、导入与反射引用", f"为 {path} 的移除补兼容层或发布说明"],
                ))
            elif new["signature"] != old["signature"]:
                evidence.append({"path": path, "line": new["line"], "side": "head",
                                 "text": f"{new['kind']} {name}{new['signature']}"})
                findings.append(Finding(
                    id=f"signature-{len(findings) + 1}",
                    severity="high" if new["kind"] == "function" else "medium",
                    title=f"公开签名变化：{name}",
                    detail=f"`{path}` 的 `{name}` 从 `{old['signature']}` 变为 `{new['signature']}`；静态导入方可能按旧参数调用。",
                    evidence=evidence,
                    checklist=[f"检查 `{name}` 的调用方是否按旧签名传参", "为该签名变化补兼容测试"],
                ))

    for file in files:
        if file.status == "deleted" and file.path.endswith(".py"):
            findings.append(Finding(
                id=f"deleted-{len(findings) + 1}",
                severity="high",
                title=f"Python 文件被删除：{file.path}",
                detail="删除文件会让静态导入立即失效；动态导入和部署脚本仍可能引用旧路径。",
                evidence=[{"path": file.path, "line": 0, "side": "base", "text": "deleted file"}],
                checklist=[f"检索 `{file.path}` 与模块名的所有引用", "确认部署、入口脚本和文档没有旧路径"],
            ))
        if file.status == "renamed":
            findings.append(Finding(
                id=f"renamed-{len(findings) + 1}",
                severity="medium",
                title=f"文件改名：{file.old_path} → {file.path}",
                detail="路径变化不会自动更新字符串导入、配置和测试夹具。",
                evidence=[{"path": file.path, "line": 0, "side": "head", "text": f"renamed from {file.old_path}"}],
                checklist=[f"检索旧路径 `{file.old_path}`", "确认包内相对导入和打包清单"],
            ))

    py_changed = [file for file in files if file.path.endswith(".py")]
    if py_changed and not test_touched:
        findings.append(Finding(
            id=f"tests-{len(findings) + 1}",
            severity="medium",
            title="Python 变更未伴随测试变更",
            detail="本次 diff 没有修改 tests/、test_*.py 或 *_test.py。现有测试可能覆盖不到新分支。",
            evidence=[{"path": py_changed[0].path, "line": 1, "side": "head", "text": "first changed Python file"}],
            checklist=["为本次行为的成功与失败分支补测试", "运行受影响模块的现有测试"],
        ))

    if impacts:
        findings.append(Finding(
            id=f"impact-{len(findings) + 1}",
            severity="medium",
            title=f"静态反向依赖 {len(impacts)} 个模块",
            detail="这些文件在终点提交静态 import 了变更模块；导入边不等于运行时路径，但需要回归。",
            evidence=[{"path": item.path, "line": item.line, "side": "head", "text": item.evidence}
                      for item in impacts[:6]],
            checklist=[f"回归 {item.path} 的导入与关键路径" for item in impacts[:4]],
        ))

    additions = sum(file.additions for file in files)
    deletions = sum(file.deletions for file in files)
    if len(files) >= 8 or additions + deletions >= 500:
        findings.append(Finding(
            id=f"large-{len(findings) + 1}",
            severity="medium",
            title="变更面较大，需要拆分核对",
            detail=f"共 {len(files)} 个文件、+{additions}/-{deletions} 行；单次评审容易漏掉跨文件契约。",
            evidence=[{"path": file.path, "line": 1, "side": "head", "text": f"+{file.additions}/-{file.deletions}"}
                      for file in files[:5]],
            checklist=["按模块拆分评审并指定每块验证人", "确认没有混入无关格式化改动"],
        ))

    if not findings:
        findings.append(Finding(
            id="baseline-1",
            severity="low",
            title="未发现结构性风险",
            detail="规则未命中公开符号移除、签名变化、测试缺失或反向依赖；这不等同于行为正确。",
            evidence=[{"path": files[0].path, "line": 1, "side": "head", "text": "first changed file"}] if files else [],
            checklist=["人工读 diff", "运行目标仓库测试"],
        ))
    return findings


def risk_level(findings: list[Finding]) -> str:
    if any(item.severity == "high" for item in findings):
        return "high"
    if any(item.severity == "medium" for item in findings):
        return "medium"
    return "low"


def build_checklist(findings: list[Finding]) -> list[dict]:
    base = [
        {"text": "逐文件读完 diff，确认没有无关改动", "reason": "规则只覆盖可静态识别的风险", "done": False},
        {"text": "运行目标仓库自己的测试命令", "reason": "本工具不执行目标代码", "done": False},
        {"text": "对受影响模块做一次导入 smoke", "reason": "静态导入图不等于运行时路径", "done": False},
    ]
    seen = {item["text"] for item in base}
    for finding in findings:
        for text in finding.checklist:
            if text not in seen:
                seen.add(text)
                base.append({"text": text, "reason": finding.title, "done": False})
    return base[:16]


def base_and_head_symbols(files: list[ChangedFile], base_texts: dict[str, str | None],
                          head_texts: dict[str, str | None]) -> tuple[dict, dict]:
    base: dict[str, dict[str, dict]] = {}
    head: dict[str, dict[str, dict]] = {}
    for file in files:
        if not file.path.endswith(".py"):
            continue
        old_path = file.old_path or file.path
        base[old_path] = public_symbols(base_texts.get(old_path))
        head[file.path] = public_symbols(head_texts.get(file.path))
    return base, head
