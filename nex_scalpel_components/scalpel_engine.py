"""
scalpel_engine.py - 6-Pass Deterministic Structural & AST Surgery Core.
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple


class PrecisionScalpel:
    """
    Sub-millisecond AST & String Surgery Engine.
    Executes a 6-pass deterministic structural repair pipeline on rejected FSM payloads,
    resolving orphan states, syntax errors, deadlock traps, and unclosed enclosures
    without invoking the LLM or incurring API token latency.
    """

    SAFE_TARGET_KEYWORDS = ("SAFE", "IDLE", "RECOVERY", "FAULT_LOCKOUT", "LOCKOUT", "HOLD", "COMPLETE")

    @classmethod
    def _strip_markdown_and_preamble(cls, payload: str) -> Tuple[str, bool]:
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

    @classmethod
    def _normalize_syntax_and_semicolons(cls, payload: str) -> Tuple[str, List[str]]:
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

    @classmethod
    def _ensure_root_block_enclosure(cls, payload: str, fallback_ident: str) -> Tuple[str, List[str]]:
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

    @classmethod
    def _heal_orphan_states(cls, payload: str, counterexample: str) -> Tuple[str, List[str]]:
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

    @classmethod
    def _heal_deadlock_traps(cls, payload: str, counterexample: str) -> Tuple[str, List[str]]:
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

        # INJECT MISSING STATE DECLARATIONS FOR UNREACHABLE/TRAPPED STATES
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

    @classmethod
    def _deduplicate_statements(cls, payload: str) -> Tuple[str, List[str]]:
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

    def heal(
        self,
        payload: str,
        audit_report: Optional[Dict[str, Any]] = None,
        task_name: str = "SUBSYSTEM",
    ) -> Tuple[str, bool, List[str]]:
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
