"""precisionscalpel_ops.py - Auto-partitioned RCTI v3.0 leaf module."""
from __future__ import annotations

import importlib

from nex_init.router import install_parent_proxy

from typing import Any, Dict, List, Optional, Tuple

_comp = importlib.import_module(f"{__package__}.precisionscalpel_ops_components" if __package__ else "precisionscalpel_ops_components")

class PrecisionScalpel:
    SAFE_TARGET_KEYWORDS = ("SAFE", "IDLE", "RECOVERY", "FAULT_LOCKOUT", "LOCKOUT", "HOLD", "COMPLETE")
    @classmethod
    def _strip_markdown_and_preamble(cls, payload: str) -> Tuple[str, bool]:
        return _comp.m_strip_markdown_and_preamble(cls, payload)

    @classmethod
    def _normalize_syntax_and_semicolons(cls, payload: str) -> Tuple[str, List[str]]:
        return _comp.m_normalize_syntax_and_semicolons(cls, payload)

    @classmethod
    def _ensure_root_block_enclosure(cls, payload: str, fallback_ident: str) -> Tuple[str, List[str]]:
        return _comp.m_ensure_root_block_enclosure(cls, payload, fallback_ident)

    @classmethod
    def _heal_orphan_states(cls, payload: str, counterexample: str) -> Tuple[str, List[str]]:
        return _comp.m_heal_orphan_states(cls, payload, counterexample)

    @classmethod
    def _heal_deadlock_traps(cls, payload: str, counterexample: str) -> Tuple[str, List[str]]:
        return _comp.m_heal_deadlock_traps(cls, payload, counterexample)

    @classmethod
    def _deduplicate_statements(cls, payload: str) -> Tuple[str, List[str]]:
        return _comp.m_deduplicate_statements(cls, payload)

    def heal(self, payload: str, audit_report: Optional[Dict[str, Any]] = None, task_name: str = "SUBSYSTEM") -> Tuple[str, bool, List[str]]:
        return _comp.m_heal(self, payload, audit_report, task_name)

__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)
