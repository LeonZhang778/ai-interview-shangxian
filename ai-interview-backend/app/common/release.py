"""Compatibility alias for the canonical module path."""

from importlib import import_module
import sys

_module = import_module("app.shared.release")
sys.modules[__name__] = _module
