"""normalize_ops.py - Extracted PrecisionScalpel operations."""
from __future__ import annotations

import re
from typing import List, Tuple

def m_normalize_syntax_and_semicolons(cls, payload: str) -> Tuple[str, List[str]]:
    lines = payload.splitlines()
    patched: List[str] = []
    actions: List[str] = []
    for line in lines:
        trimmed = line.rstrip()
        stripped = trimmed.strip()
        if not stripped:
            continue
        if stripped.startswith("//") or stripped.startswith("#"):
            patched.append(trimmed)
            continue
        if re.match(r"^[-*+]\s+", stripped):
            stripped = re.sub(r"^[-*+]\s+", "", stripped)
            actions.append(f"Stripped markdown bullet: '{trimmed}'")
        if re.search(r"\bTRANSITION\b", stripped, re.IGNORECASE):
            re_arrow = re.sub(r"\s+(?:TO|-TO-|-->|==>)\s+", " -> ", stripped, flags=re.IGNORECASE)
            if re_arrow != stripped:
                actions.append(f"Normalized transition arrow in: '{stripped}'")
                stripped = re_arrow
        stripped = re.sub(r"^\bstate\b", "STATE", stripped)
        stripped = re.sub(r"^\btransition\b", "TRANSITION", stripped)
        stripped = re.sub(r"^\bmodel\b", "MODEL", stripped)
        if not stripped.endswith(";") and not stripped.endswith("{") and not stripped.endswith("}"):
            stripped += ";"
            actions.append(f"Appended terminal semicolon to: '{stripped}'")
        if not stripped.startswith("MODEL") and not stripped.startswith("}") and not stripped.endswith("{"):
            line_to_add = f"  {stripped}" if not trimmed.startswith("  ") else trimmed
            if not line_to_add.endswith(";"):
                line_to_add += ";"
            patched.append(line_to_add)
        else:
            patched.append(stripped)
    return "\n".join(patched), actions
