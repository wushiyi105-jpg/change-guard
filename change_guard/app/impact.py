"""Static Python import impact, explicitly limited to the selected commit."""

from __future__ import annotations

import ast
from dataclasses import dataclass

from change_guard.domain.records import Impact

MAX_FILES = 800
MAX_IMPACTS = 80


@dataclass(frozen=True)
class ImportEdge:
    importer: str
    imported: str
    line: int
    text: str


def module_name(path: str) -> str:
    clean = path[:-3] if path.endswith(".py") else path
    parts = clean.split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(part for part in parts if part)


def _resolve_relative(package: str, level: int, module: str | None, names: list[str]) -> list[str]:
    if level > 0:
        parts = package.split(".") if package else []
        keep = max(0, len(parts) - level + 1)
        base = ".".join(parts[:keep])
        if module:
            base = f"{base}.{module}" if base else module
    else:
        base = module or ""
    resolved: list[str] = []
    if base:
        resolved.append(base)
    for name in names:
        if name == "*":
            continue
        resolved.append(f"{base}.{name}" if base else name)
    return resolved


def imports_for(path: str, text: str) -> list[ImportEdge]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    source_lines = text.splitlines()
    current = module_name(path)
    is_package = path.endswith("/__init__.py") or path == "__init__.py"
    package = current if is_package else ".".join(current.split(".")[:-1])
    edges: list[ImportEdge] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                edges.append(ImportEdge(path, alias.name, node.lineno,
                                        source_lines[node.lineno - 1].strip() if node.lineno <= len(source_lines) else ""))
        elif isinstance(node, ast.ImportFrom):
            names = [alias.name for alias in node.names]
            for imported in _resolve_relative(package, node.level, node.module, names):
                edges.append(ImportEdge(path, imported, node.lineno,
                                        source_lines[node.lineno - 1].strip() if node.lineno <= len(source_lines) else ""))
    return edges


def build_edges(python_files: list[str], texts: dict[str, str]) -> list[ImportEdge]:
    edges: list[ImportEdge] = []
    for path in python_files[:MAX_FILES]:
        text = texts.get(path)
        if text:
            edges.extend(imports_for(path, text))
    return edges


def _matches(imported: str, target: str) -> bool:
    return imported == target or imported.startswith(f"{target}.") or target.startswith(f"{imported}.")


def impact_chain(changed_paths: list[str], edges: list[ImportEdge], depth: int = 2) -> list[Impact]:
    changed = set(changed_paths)
    targets = {module_name(path) for path in changed if path.endswith(".py")}
    found: dict[str, Impact] = {}
    frontier = set(targets)
    visited = set(targets)
    for distance in range(1, depth + 1):
        next_frontier: set[str] = set()
        for edge in edges:
            if edge.importer in changed:
                continue
            if not any(_matches(edge.imported, target) for target in frontier):
                continue
            current = found.get(edge.importer)
            candidate = Impact(edge.importer, distance, edge.imported, edge.line, edge.text)
            if current is None or distance < current.distance:
                found[edge.importer] = candidate
            module = module_name(edge.importer)
            if module not in visited:
                next_frontier.add(module)
                visited.add(module)
        frontier = next_frontier
        if not frontier or len(found) >= MAX_IMPACTS:
            break
    return sorted(found.values(), key=lambda item: (item.distance, item.path))[:MAX_IMPACTS]
