"""deduplicate_ops.py - Extracted PrecisionScalpel operations."""
from __future__ import annotations

import re
from typing import List, Set, Tuple

def m_deduplicate_statements(cls, payload: str) -> Tuple[str, List[str]]:
    lines = payload.splitlines()
    seen_states: Set[str] = set()
    seen_transitions: Set[Tuple[str, str]] = set()
    deduped: List[str] = []
    actions: List[str] = []
    for line in lines:
        s_clean = line.strip()
        m_st = re.match(r"^STATE\s+([A-Za-z0-9_]+)\s*;", s_clean, re.IGNORECASE)
        if m_st:
            st_name = m_st.group(1).upper()
            if st_name in seen_states:
                actions.append(f"Deduplicated redundant declaration: '{s_clean}'")
                continue
            seen_states.add(st_name)
        m_tr = re.match(r"^TRANSITION\s+([A-Za-z0-9_]+)\s*->\s*([A-Za-z0-9_]+)\s*;", s_clean, re.IGNORECASE)
        if m_tr:
            tr_pair = (m_tr.group(1).upper(), m_tr.group(2).upper())
            if tr_pair in seen_transitions:
                actions.append(f"Deduplicated redundant transition: '{s_clean}'")
                continue
            seen_transitions.add(tr_pair)
        deduped.append(line)
    return "\n".join(deduped), actions
