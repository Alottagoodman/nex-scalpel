"""ensure_ops.py - Extracted PrecisionScalpel operations."""
from __future__ import annotations

import re
from typing import List, Tuple

def m_ensure_root_block_enclosure(cls, payload: str, fallback_ident: str) -> Tuple[str, List[str]]:
    actions: List[str] = []
    has_model_decl = bool(re.search(r"^\s*MODEL\s+[A-Za-z0-9_]+\s*\{", payload, re.MULTILINE))
    if not has_model_decl:
        safe_name = re.sub(r"[^A-Za-z0-9_]", "_", fallback_ident).upper()
        lines = [l for l in payload.splitlines() if l.strip() and l.strip() != "}"]
        indented = ["  " + l.strip() for l in lines]
        healed = f"MODEL {safe_name} {{\n" + "\n".join(indented) + "\n}"
        actions.append(f"Enclosed bare statements in root block 'MODEL {safe_name} {{ ... }}'")
        return healed, actions
    open_count = payload.count("{")
    close_count = payload.count("}")
    if open_count > close_count:
        payload = payload.rstrip() + ("\n}" * (open_count - close_count))
        actions.append(f"Appended {open_count - close_count} missing closing brace(s)")
    return payload, actions
