"""
scalpel_engine.py - 6-Pass Deterministic Structural & AST Surgery Core.
"""
from __future__ import annotations

import importlib

from nex_init.router import install_parent_proxy

_comp = importlib.import_module(f"{__package__}.scalpel_engine_components" if __package__ else "scalpel_engine_components")

__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)
