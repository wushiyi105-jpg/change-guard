"""Locations of packaged read-only assets and writable user data."""

from __future__ import annotations

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
RESOURCE_ROOT = PACKAGE_ROOT / "resources"
TEMPLATES_DIR = RESOURCE_ROOT / "templates"
STATIC_DIR = RESOURCE_ROOT / "static"
MIGRATIONS_DIR = RESOURCE_ROOT / "migrations"
DATA_ROOT = Path.cwd() / "data"
