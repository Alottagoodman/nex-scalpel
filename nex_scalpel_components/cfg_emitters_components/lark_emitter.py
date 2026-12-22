"""
lark_emitter.py - Compact ASCII-Safe, Interned-Enum Lark CFG Emitter for CfgBlueprintIR.
"""
from __future__ import annotations
import re
from typing import Any, Dict, List, Tuple
from nex_scalpel_components.cfg_ir import (CfgBlueprintIR, CfgBranchSpec, CfgFieldKind, CfgFieldSpec)

_ASCII_TEXT = r"[\x20-\x7e\t]"

def _safe_id(raw: str, prefix: str, seen: set[str]) -> str:
    cleaned = re.sub(r"[^a-z0-9_]", "_", raw.lower()).strip("_")
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"{prefix}_{cleaned}" if cleaned else prefix
    cand, idx = cleaned, 2
    while cand in seen:
        cand, idx = f"{cleaned}_{idx}", idx + 1
    seen.add(cand)
    return cand

def _digits(count: int) -> str:
    return "" if count <= 0 else ("[0-9]" if count == 1 else f"[0-9]{{{count}}}")

def _eq_len_parts(lo: int, hi: int) -> List[str]:
    if lo == hi:
        return [str(lo)]
    sa, sb = str(lo), str(hi)
    plen = 0
    while plen < len(sa) and sa[plen] == sb[plen]:
        plen += 1
    pref, ra, rb = sa[:plen], sa[plen:], sb[plen:]
    k = len(ra)
    if ra == "0" * k and rb == "9" * k:
        return [pref + _digits(k)]
    da, db = int(ra[0]), int(rb[0])
    if k == 1:
        return [f"{pref}[{da}-{db}]"]
    out: List[str] = []
    mid_lo = da
    if ra[1:] != "0" * (k - 1):
        out.extend(_eq_len_parts(lo, int(pref + str(da) + "9" * (k - 1))))
        mid_lo = da + 1
    mid_hi = db if rb[1:] == "9" * (k - 1) else db - 1
    if mid_lo <= mid_hi:
        head = f"{pref}{mid_lo}" if mid_lo == mid_hi else f"{pref}[{mid_lo}-{mid_hi}]"
        out.append(head + _digits(k - 1))
    if rb[1:] != "9" * (k - 1):
        out.extend(_eq_len_parts(int(pref + str(db) + "0" * (k - 1)), hi))
    return out

def compile_int_range_regex(lo: int, hi: int) -> str:
    lo, hi = (hi, lo) if lo > hi else (lo, hi)
    if lo < -1_000_000 or hi > 1_000_000:
        return "/-?[0-9]{1,18}/"
    parts: List[str] = []
    if lo < 0:
        cur, neg_hi = max(1, -hi), -lo
        while cur <= neg_hi:
            seg = min(neg_hi, 10 ** len(str(cur)) - 1)
            parts.extend(f"-{p}" for p in _eq_len_parts(cur, seg))
            cur = seg + 1
    if hi >= 0:
        cur = max(0, lo)
        while cur <= hi:
            seg = min(hi, 10 ** len(str(cur)) - 1)
            parts.extend(_eq_len_parts(cur, seg))
            cur = seg + 1
    return f"/{parts[0]}/" if len(parts) == 1 else "/(?:" + "|".join(parts) + ")/"

def _intern_term(pref: str, expr: str, seen: set[str], cache: Dict[str, str]) -> Tuple[str, str]:
    if expr in cache:
        return cache[expr], ""
    name, idx = pref, 2
    while name in seen:
        name, idx = f"{pref}_{idx}", idx + 1
    seen.add(name)
    cache[expr] = name
    return name, f"{name}: {expr}"

def _esc_lit(val: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r'["\r\n]+', " ", val)).strip().replace("\\", "\\\\").replace('"', '\\"')

def _branch_sig(br: CfgBranchSpec) -> Tuple[Any, ...]:
    return (br.branch_id, tuple((f.field_id, f.kind.value, f.max_chars, f.int_min, f.int_max, tuple(f.enum_choices)) for f in br.fields))

def compile_ir_to_lark(ir: CfgBlueprintIR, *, share_branch_rules: bool = True) -> str:
    seen_r, seen_t, t_cache, body_cache = set(), set(), {}, {}
    rules: List[str] = []
    terms: List[str] = ['NL: "\\n"']
    def _emit_ml(max_chars: int) -> str:
        bc = max(8, min(2400, max_chars))
        cap, ml = 240, (14 if bc <= 500 else (22 if bc <= 800 else (32 if bc <= 1200 else 96)))
        blk = f"ml_blk_{cap}_{ml}"
        if blk in seen_r:
            return blk
        tn, tl = _intern_term(f"T_ML_{cap}", f"/  {_ASCII_TEXT}{{0,{cap}}}/", seen_t, t_cache)
        if tl:
            terms.append(tl)
        lrule = f"ml_line_{cap}"
        if lrule not in seen_r:
            seen_r.add(lrule)
            rules.append(f"{lrule}: NL {tn}")
        seen_r.add(blk)
        cfg_rep = ml if ml <= 14 else 12  # avoids gpt-6-luna {1,22} server_error (0/3 @22, 3/3 @12..16)
        rules.append(f"{blk}: {lrule}{{1,{cfg_rep}}}")
        return blk
    def _emit_field(scope: str, fld: CfgFieldSpec, override: List[str] | None = None) -> str:
        label = re.sub(r"[^a-z0-9_]", "_", fld.field_id.lower()).strip("_") or "value"
        rname = _safe_id(f"fld_{scope}_{label}", "fld", seen_r)
        tbase = re.sub(r"[^A-Z0-9_]", "_", f"T_{scope}_{label}".upper())
        if fld.kind == CfgFieldKind.ENUM_CHOICE:
            lits = list(dict.fromkeys(f'"{_esc_lit(v)}"' for v in (override if override is not None else fld.enum_choices) if _esc_lit(v)))
            if len(lits) == 1:
                rules.append(f'{rname}: "{label}: " {lits[0]}')
                return rname
            if len(lits) > 1:
                tn, tl = _intern_term(tbase, " | ".join(lits), seen_t, t_cache)
                if tl:
                    terms.append(tl)
                rules.append(f'{rname}: "{label}: " {tn}')
                return rname
        if fld.kind == CfgFieldKind.BOOLEAN:
            rules.append(f'{rname}: "{label}: " ("true" | "false")')
            return rname
        if fld.kind == CfgFieldKind.FREE_TEXT:
            rules.append(f'{rname}: "{label}:" {_emit_ml(fld.max_chars)}')
            return rname
        rex = (
            compile_int_range_regex(fld.int_min, fld.int_max) if fld.kind == CfgFieldKind.INTEGER
            else "/-?[0-9]{1,14}(?:\\.[0-9]{1,6})?/" if fld.kind == CfgFieldKind.DECIMAL
            else "/[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])/" if fld.kind == CfgFieldKind.ISO_DATE
            else f"/{_ASCII_TEXT}{{1,{max(8, min(240, fld.max_chars))}}}/"
        )
        tn, tl = _intern_term(tbase, rex, seen_t, t_cache)
        if tl:
            terms.append(tl)
        rules.append(f'{rname}: "{label}: " {tn}')
        return rname
    def _emit_group(prefix: str, kw: str, branches: List[CfgBranchSpec]) -> List[str]:
        out, seen_tags = [], set()
        for br in branches:
            tag = _safe_id(br.branch_id, prefix, seen_tags)
            bname = _safe_id(f"br_{prefix}_{tag}", "br", seen_r)
            sig = _branch_sig(br)
            if share_branch_rules and sig in body_cache:
                rules.append(f'{bname}: "{kw} {tag}:" NL {body_cache[sig]}')
            elif share_branch_rules:
                body_r = _safe_id(f"body_sh_{tag}", "body", seen_r)
                rules.append(f"{body_r}: " + " NL ".join(_emit_field(f"sh_{tag}", f) for f in br.fields))
                body_cache[sig] = body_r
                rules.append(f'{bname}: "{kw} {tag}:" NL {body_r}')
            else:
                rules.append(f'{bname}: "{kw} {tag}:" NL ' + " NL ".join(_emit_field(f"{prefix}_{tag}", f) for f in br.fields))
            out.append(bname)
        return out
    rules.insert(0, "initial_union: " + " | ".join(_emit_group("init", "CASE", ir.initial_branches)))
    start_parts = ["initial_union"]
    if ir.cycle_loop.enabled and ir.cycle_loop.cycle_branches:
        rules.append("loop_step_union: " + " | ".join(_emit_group("loop", "STEP", ir.cycle_loop.cycle_branches)))
        stop_f = next((f for f in ir.cycle_loop.post_union_fields if f.field_id == ir.cycle_loop.stop_flag_field_id), None)
        post_r = [_emit_field("loop_post", f) for f in ir.cycle_loop.post_union_fields if f.field_id != ir.cycle_loop.stop_flag_field_id]
        rules.append("loop_body: " + " NL ".join(["loop_step_union", *post_r]))
        lo_c, hi_c = min(ir.cycle_loop.min_cycles, ir.cycle_loop.max_cycles), max(ir.cycle_loop.min_cycles, ir.cycle_loop.max_cycles)
        if stop_f is not None:
            rules.extend([f'loop_stop: "{stop_f.field_id}: true"', f'loop_cont: "{stop_f.field_id}: false"'])
            for idx in range(hi_c, 0, -1):
                tail = "(loop_stop | loop_cont)" if idx == hi_c else (f"loop_cont NL loop_step_{idx + 1}" if idx < lo_c else f"(loop_stop | loop_cont NL loop_step_{idx + 1})")
                rules.append(f'loop_step_{idx}: "CYCLE {idx}:" NL loop_body NL {tail}')
            rules.append("cycle_loop: loop_step_1")
            start_parts.append("cycle_loop")
    if ir.enable_audit_gate:
        rules.extend(['correction_reason: "why:" ' + _emit_ml(800), "correction_union: " + " | ".join(_emit_group("corr", "FIX", ir.correction_branches or ir.initial_branches[:1])), "correction_block: correction_reason NL correction_union"])
        pf = [_emit_field("concl_pass", f, ["ACCEPTED_CLEAN"] if f.field_id == "resolution_status" else None) for f in ir.conclusion_fields]
        ff = [_emit_field("concl_fail", f, [c for c in f.enum_choices if c != "ACCEPTED_CLEAN"] or None if f.field_id == "resolution_status" else None) for f in ir.conclusion_fields]
        rules.extend(['conclusion_pass: "CONCLUSION:" NL ' + " NL ".join(pf), 'conclusion_fail: "CONCLUSION:" NL ' + " NL ".join(ff), 'audit_gate: "AUDIT: PASS" NL conclusion_pass\n          | "AUDIT: FAIL" NL correction_block NL conclusion_fail'])
        start_parts.append("audit_gate")
    else:
        rules.append('conclusion_block: "CONCLUSION:" NL ' + " NL ".join(_emit_field("concl", f) for f in ir.conclusion_fields))
        start_parts.append("conclusion_block")
    return "start: " + " NL ".join(start_parts) + "\n\n" + "\n".join(rules) + "\n\n" + "\n".join(terms) + "\n"
