from __future__ import annotations

from change_guard.app.impact import _resolve_relative, imports_for, module_name


def names(path: str, text: str) -> set[str]:
    return {edge.imported for edge in imports_for(path, text)}


def test_absolute_from_import_uses_module_not_current_file():
    assert "service.orders" in names("tests/test_orders.py", "from service.orders import cancel")
    assert "service.orders.cancel" in names("tests/test_orders.py", "from service.orders import cancel")


def test_plain_import_and_parentheses():
    assert "os" in names("app.py", "import os")


def test_package_and_relative_imports():
    assert _resolve_relative("tests", 1, "orders", ["cancel"]) == ["tests.orders", "tests.orders.cancel"]
    assert _resolve_relative("pkg.sub", 2, "shared", ["x"]) == ["pkg.shared", "pkg.shared.x"]
    assert "pkg.sub.orders" in names("pkg/sub/__init__.py", "from .orders import cancel")
    assert "pkg.shared" in names("pkg/sub/mod.py", "from ..shared import x")


def test_import_star_is_not_a_module_name():
    resolved = _resolve_relative("pkg", 0, "orders", ["*"])
    assert resolved == ["orders"]


def test_syntax_error_is_ignored():
    assert imports_for("broken.py", "def x(:\n") == []
    assert module_name("pkg/__init__.py") == "pkg"
