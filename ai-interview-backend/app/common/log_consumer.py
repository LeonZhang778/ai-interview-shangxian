"""Compatibility alias for the canonical module path."""

from importlib import import_module
import sys

_module = import_module("app.infrastructure.logging.consumer")
sys.modules[__name__] = _module
