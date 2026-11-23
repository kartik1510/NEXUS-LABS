"""Smoke test: the package layout from the plan is importable."""

import importlib

import pytest

LAYERS = ["api", "schemas", "services", "ml", "parsing", "db", "core"]


def test_import_app() -> None:
    import app

    # A namespace package (directory without __init__.py) has __file__ None.
    assert app.__file__ is not None


@pytest.mark.parametrize("layer", LAYERS)
def test_layer_packages_are_regular_packages(layer: str) -> None:
    assert importlib.import_module(f"app.{layer}").__file__ is not None
