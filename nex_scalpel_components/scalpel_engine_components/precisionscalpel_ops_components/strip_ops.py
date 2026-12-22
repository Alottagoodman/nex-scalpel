"""strip_ops.py - Extracted PrecisionScalpel operations."""
from __future__ import annotations

import re
from typing import Tuple

def m_strip_markdown_and_preamble(cls, payload: str) -> Tuple[str, bool]:
    original = payload
    cleaned = payload.strip()
    cleaned = re.sub(r"^```(?:[a-zA-Z0-9_-]+)?\s*\n?", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n?```\s*$", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.strip()
    lines = cleaned.splitlines()
    first_code_idx = 0
    for idx, line in enumerate(lines):
        line_s = line.strip().upper()
        if line_s.startswith("MODEL") or line_s.startswith("STATE") or line_s.startswith("TRANSITION") or "{" in line_s:
            first_code_idx = idx
            break
    if first_code_idx > 0:
        lines = lines[first_code_idx:]
        cleaned = "\n".join(lines).strip()
    return cleaned, cleaned != original
