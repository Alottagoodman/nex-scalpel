"""heal_ops.py - Extracted PrecisionScalpel operations."""
from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

def m_heal_orphan_states(cls, payload: str, counterexample: str) -> Tuple[str, List[str]]:
    actions: List[str] = []
    missing_states = re.findall(r"['\"]([A-Za-z0-9_]+)['\"]", counterexample)
    if not missing_states:
        m = re.search(r"undeclared state\(s\):\s*\[(.*?)\]", counterexample)
        if m:
            missing_states = [s.strip().strip("'\"") for s in m.group(1).split(",") if s.strip()]
    if not missing_states:
        return payload, actions
    lines = payload.splitlines()
    insert_idx = next((i for i, l in enumerate(lines) if "{" in l), -1)
    if insert_idx == -1:
        return payload, actions
    existing_states = set(re.findall(r"\bSTATE\s+([A-Za-z0-9_]+)", payload, re.IGNORECASE))
    patch_lines: List[str] = []
    for st in missing_states:
        clean_st = st.strip()
        if clean_st and clean_st not in existing_states:
            state_decl = f"  STATE {clean_st};"
            patch_lines.append(state_decl)
            existing_states.add(clean_st)
            actions.append(f"Injected missing state declaration: '{state_decl.strip()}'")
    if patch_lines:
        lines[insert_idx + 1:insert_idx + 1] = patch_lines
        return "\n".join(lines), actions
    return payload, actions

def m_heal_deadlock_traps(cls, payload: str, counterexample: str) -> Tuple[str, List[str]]:
    actions: List[str] = []
    deadlocked_matches = re.findall(r"State\(s\)\s*\[(.*?)\]\s*cannot reach", counterexample)
    if not deadlocked_matches:
        return payload, actions
    unreachable_states = [s.strip().strip("'\"") for s in deadlocked_matches[0].split(",") if s.strip()]
    declared_states = set(re.findall(r"\bSTATE\s+([A-Za-z0-9_]+)", payload, re.IGNORECASE))
    safe_target: Optional[str] = None
    for cand in cls.SAFE_TARGET_KEYWORDS:
        for ds in declared_states:
            if cand in ds.upper():
                safe_target = ds
                break
        if safe_target:
            break
    lines = payload.splitlines()
    close_idx = next((i for i in range(len(lines) - 1, -1, -1) if "}" in lines[i]), len(lines))
    if not safe_target:
        safe_target = "SAFE"
        if "SAFE" not in declared_states:
            insert_idx = next((i for i, l in enumerate(lines) if "{" in l), 0)
            lines.insert(insert_idx + 1, "  STATE SAFE;")
            close_idx += 1
            declared_states.add("SAFE")
            actions.append("Injected canonical safe state 'STATE SAFE;'")
    insert_idx = next((i for i, l in enumerate(lines) if "{" in l), 0)
    for u_state in unreachable_states:
        if u_state not in declared_states:
            state_decl = f"  STATE {u_state};"
            lines.insert(insert_idx + 1, state_decl)
            close_idx += 1
            declared_states.add(u_state)
            actions.append(f"Injected missing state declaration: '{state_decl.strip()}'")
    existing_transitions = set(re.findall(
        r"\bTRANSITION\s+([A-Za-z0-9_]+)\s*->\s*([A-Za-z0-9_]+)", "\n".join(lines), re.IGNORECASE
    ))
    patch_lines: List[str] = []
    for u_state in unreachable_states:
        if u_state == safe_target:
            continue
        if (u_state, safe_target) not in existing_transitions:
            rec_trans = f"  TRANSITION {u_state} -> {safe_target};"
            patch_lines.append(rec_trans)
            actions.append(f"Injected deadlock escape transition: '{rec_trans.strip()}'")
    if patch_lines:
        lines[close_idx:close_idx] = patch_lines
    return "\n".join(lines), actions

def m_heal(self, payload: str, audit_report: Optional[Dict[str, Any]] = None, task_name: str = "SUBSYSTEM") -> Tuple[str, bool, List[str]]:
    t0 = time.perf_counter()
    audit_report = audit_report or {}
    verdict = str(audit_report.get("verdict", ""))
    counterexample = str(audit_report.get("counterexample", ""))
    all_actions: List[str] = []
    current = payload
    current, stripped = self._strip_markdown_and_preamble(current)
    if stripped:
        all_actions.append("Stripped markdown code fences and conversational preamble")
    current, acts1 = self._normalize_syntax_and_semicolons(current)
    all_actions.extend(acts1)
    current, acts2 = self._ensure_root_block_enclosure(current, fallback_ident=task_name)
    all_actions.extend(acts2)
    if verdict == "REJECTED_ORPHAN_TRANSITION" or "undeclared state" in counterexample.lower():
        current, acts3 = self._heal_orphan_states(current, counterexample)
        all_actions.extend(acts3)
    if verdict == "REJECTED_DEADLOCK_TRAP" or "deadlock" in counterexample.lower():
        current, acts4 = self._heal_deadlock_traps(current, counterexample)
        all_actions.extend(acts4)
    current, acts5 = self._deduplicate_statements(current)
    all_actions.extend(acts5)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    has_mutated = current != payload and bool(all_actions)
    if has_mutated:
        all_actions.append(f"Completed in {elapsed_ms:.2f}ms")
    return current, has_mutated, all_actions
