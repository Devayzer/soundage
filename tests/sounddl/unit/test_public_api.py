"""Public package API and foundation scope boundaries."""

from __future__ import annotations

import ast
from pathlib import Path

import modules.sounddl as sounddl
from modules.sounddl import RuntimeState, SoundDLRuntime, create_runtime, register


def test_public_api_exports_foundation_entrypoints() -> None:
    assert callable(register)
    assert callable(create_runtime)
    assert isinstance(SoundDLRuntime, type)
    assert RuntimeState.CREATED.value == "created"
    assert sounddl.__version__ == "0.1.0"
    assert {
        "RuntimeState",
        "SoundDLRuntime",
        "create_runtime",
        "register",
    }.issubset(set(sounddl.__all__))


def test_foundation_does_not_import_out_of_scope_runtime_stack() -> None:
    package_root = Path(sounddl.__file__).resolve().parent
    # httpx became an approved runtime dependency for the Spotify HTTP client
    # in Stage 4; the remaining packages still belong to future phases.
    forbidden = {
        "alembic",
        "celery",
        "fastapi",
        "mutagen",
        "redis",
        "sqlalchemy",
        "starlette",
        "uvicorn",
        "websockets",
        "yt_dlp",
    }
    imported_roots: set[str] = set()
    for file_path in package_root.rglob("*.py"):
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported_roots.add(node.module.split(".")[0])

    assert not (imported_roots & forbidden)


def test_foundation_has_no_placeholder_statements() -> None:
    package_root = Path(sounddl.__file__).resolve().parent
    for file_path in package_root.rglob("*.py"):
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Pass):
                raise AssertionError(f"pass found in {file_path}")
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                if isinstance(node.exc.func, ast.Name) and node.exc.func.id == "NotImplementedError":
                    raise AssertionError(f"NotImplementedError found in {file_path}")
