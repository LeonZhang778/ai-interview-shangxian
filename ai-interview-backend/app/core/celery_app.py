"""Compatibility alias for the canonical module path."""

from importlib import import_module
import sys

_module = import_module("app.workers.celery_app")
sys.modules[__name__] = _module
