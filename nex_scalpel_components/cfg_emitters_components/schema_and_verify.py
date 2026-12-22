"""
schema_and_verify.py - Strict JSON Schema Emitter, Dual Tool Builder & Shared Verifier.
"""
from __future__ import annotations
import datetime
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List
from nex_scalpel_components.cfg_emitters_components.lark_emitter import compile_ir_to_lark
from nex_scalpel_components.cfg_ir import (
    CfgBlueprintIR,
    CfgBranchSpec,
    CfgFieldKind,
    CfgFieldSpec,
    CfgGateResult,
)
from nex_scalpel_components.wire_interceptor import sanitize_json_schema_for_openai

_DECIMAL_RE = re.compile(r"^-?[0-9]{1,14}(?:\.[0-9]{1,6})?$")

def _field_json_schema(fld: CfgFieldSpec) -> Dict[str, Any]:
    desc = fld.guidance
    if fld.kind == CfgFieldKind.ENUM_CHOICE:
        return {"type": "string", "enum": list(fld.enum_choices), "description": desc} if fld.enum_choices else {"type": "string", "description": desc}
    if fld.kind == CfgFieldKind.INTEGER:
        return {"type": "integer", "description": f"{desc} Bounds: [{fld.int_min}..{fld.int_max}] inclusive."}
    if fld.kind == CfgFieldKind.DECIMAL:
        return {"type": "string", "pattern": r"^-?[0-9]{1,14}(?:\.[0-9]{1,6})?$", "description": desc}
    if fld.kind == CfgFieldKind.BOOLEAN:
        return {"type": "boolean", "description": desc}
    if fld.kind == CfgFieldKind.ISO_DATE:
        return {"type": "string", "pattern": r"^[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])$", "description": desc}
    return {"type": "string", "description": f"{desc} Max chars: {fld.max_chars}."}

def _branch_json_schema(br: CfgBranchSpec, extra_fields: List[CfgFieldSpec] | None = None) -> Dict[str, Any]:
    props: Dict[str, Any] = {"branch_id": {"type": "string", "enum": [br.branch_id], "description": br.summary}}
    for f in [*br.fields, *(extra_fields or [])]:
        props[f.field_id] = _field_json_schema(f)
    return {"type": "object", "properties": props, "required": list(props.keys()), "additionalProperties": False}

def compile_ir_to_strict_json_schema(ir: CfgBlueprintIR) -> Dict[str, Any]:
    props: Dict[str, Any] = {"initial": {"anyOf": [_branch_json_schema(b) for b in ir.initial_branches]}}
    if ir.cycle_loop.enabled and ir.cycle_loop.cycle_branches:
        cyc_items = [_branch_json_schema(b, ir.cycle_loop.post_union_fields) for b in ir.cycle_loop.cycle_branches]
        props["cycles"] = {"type": "array", "items": {"anyOf": cyc_items}, "description": f"{ir.cycle_loop.loop_label} steps [{ir.cycle_loop.min_cycles}..{ir.cycle_loop.max_cycles}]."}
    if ir.enable_audit_gate:
        props["audit_status"] = {"type": "string", "enum": ["PASS", "FAIL"], "description": "Audit gate verdict."}
        corr_src = ir.correction_branches or ir.initial_branches[:1]
        corr_obj = {"type": "object", "properties": {"reason": {"type": "string", "description": "Defect explanation."}, "fix": {"anyOf": [_branch_json_schema(b) for b in corr_src]}}, "required": ["reason", "fix"], "additionalProperties": False}
        props["correction"] = {"anyOf": [corr_obj, {"type": "null"}]}
    concl_props = {f.field_id: _field_json_schema(f) for f in ir.conclusion_fields}
    props["conclusion"] = {"type": "object", "properties": concl_props, "required": list(concl_props.keys()), "additionalProperties": False}
    return sanitize_json_schema_for_openai({"type": "object", "properties": props, "required": list(props.keys()), "additionalProperties": False})

def build_dual_tool_spec(ir: CfgBlueprintIR, *, transport: str = "lark", share_branch_rules: bool = True) -> Dict[str, Any]:
    if transport == "json_schema":
        return {"type": "function", "name": ir.tool_name, "description": ir.tool_purpose, "strict": True, "parameters": compile_ir_to_strict_json_schema(ir)}
    return {"type": "custom", "name": ir.tool_name, "description": ir.tool_purpose, "format": {"type": "grammar", "syntax": "lark", "definition": compile_ir_to_lark(ir, share_branch_rules=share_branch_rules)}}

def _check_field(scope: str, fld: CfgFieldSpec, val: Any, errs: List[str]) -> None:
    if fld.kind == CfgFieldKind.BOOLEAN:
        if not isinstance(val, bool):
            errs.append(f"{scope}.{fld.field_id}: expected bool, got {type(val).__name__}")
    elif fld.kind == CfgFieldKind.INTEGER:
        if isinstance(val, bool) or not isinstance(val, int) or not (fld.int_min <= val <= fld.int_max):
            errs.append(f"{scope}.{fld.field_id}: int {val!r} outside [{fld.int_min}..{fld.int_max}]")
    elif fld.kind == CfgFieldKind.DECIMAL:
        s = str(val) if not isinstance(val, bool) else ""
        try:
            d = Decimal(s)
            if not _DECIMAL_RE.match(s) or not d.is_finite():
                raise InvalidOperation()
        except InvalidOperation:
            errs.append(f"{scope}.{fld.field_id}: invalid finite decimal {val!r}")
    elif fld.kind == CfgFieldKind.ENUM_CHOICE:
        if not isinstance(val, str) or (fld.enum_choices and val not in fld.enum_choices):
            errs.append(f"{scope}.{fld.field_id}: {val!r} not in allowed enum")
    elif fld.kind == CfgFieldKind.ISO_DATE:
        try:
            if not isinstance(val, str):
                raise ValueError("not str")
            datetime.date.fromisoformat(val)
        except ValueError:
            errs.append(f"{scope}.{fld.field_id}: invalid ISO date {val!r}")
    elif not isinstance(val, str) or not val.strip() or len(val) > fld.max_chars:
        errs.append(f"{scope}.{fld.field_id}: text length invalid (max={fld.max_chars})")

def validate_ir_payload(ir: CfgBlueprintIR, payload: Dict[str, Any], *, transport: str = "json_schema") -> CfgGateResult:
    errs: List[str] = []
    init_map = {b.branch_id: b for b in ir.initial_branches}
    init = payload.get("initial")
    if not isinstance(init, dict) or init.get("branch_id") not in init_map:
        errs.append("initial.branch_id missing or unknown")
    else:
        for f in init_map[init["branch_id"]].fields:
            _check_field("initial", f, init.get(f.field_id), errs)
    cycles_checked = 0
    if ir.cycle_loop.enabled and ir.cycle_loop.cycle_branches:
        cycs = payload.get("cycles")
        cyc_map = {b.branch_id: b for b in ir.cycle_loop.cycle_branches}
        if not isinstance(cycs, list) or not (ir.cycle_loop.min_cycles <= len(cycs) <= ir.cycle_loop.max_cycles):
            errs.append(f"cycles count outside [{ir.cycle_loop.min_cycles}..{ir.cycle_loop.max_cycles}]")
        else:
            stop_id = ir.cycle_loop.stop_flag_field_id
            for idx, item in enumerate(cycs, 1):
                cycles_checked += 1
                if not isinstance(item, dict) or item.get("branch_id") not in cyc_map:
                    errs.append(f"cycles[{idx}].branch_id invalid")
                    continue
                for f in [*cyc_map[item["branch_id"]].fields, *ir.cycle_loop.post_union_fields]:
                    _check_field(f"cycles[{idx}]", f, item.get(f.field_id), errs)
                if idx < len(cycs) and item.get(stop_id) is True:
                    errs.append(f"cycles[{idx}].{stop_id}=True before final cycle")
    concl = payload.get("conclusion") if isinstance(payload.get("conclusion"), dict) else {}
    for f in ir.conclusion_fields:
        _check_field("conclusion", f, concl.get(f.field_id), errs)
    if ir.enable_audit_gate:
        status, corr = payload.get("audit_status"), payload.get("correction")
        if status == "PASS":
            if corr is not None:
                errs.append("audit_status=PASS forbids non-null correction")
            if "resolution_status" in concl and concl["resolution_status"] != "ACCEPTED_CLEAN":
                errs.append("audit_status=PASS requires resolution_status=ACCEPTED_CLEAN")
        elif status == "FAIL":
            corr_map = {b.branch_id: b for b in (ir.correction_branches or ir.initial_branches[:1])}
            if not isinstance(corr, dict) or not str(corr.get("reason", "")).strip() or not isinstance(corr.get("fix"), dict) or corr["fix"].get("branch_id") not in corr_map:
                errs.append("audit_status=FAIL requires correction.reason and valid correction.fix branch")
            else:
                for f in corr_map[corr["fix"]["branch_id"]].fields:
                    _check_field("correction.fix", f, corr["fix"].get(f.field_id), errs)
            if concl.get("resolution_status") == "ACCEPTED_CLEAN":
                errs.append("audit_status=FAIL forbids resolution_status=ACCEPTED_CLEAN")
        else:
            errs.append(f"invalid audit_status {status!r}")
    return CfgGateResult(ok=not errs, transport=transport, cycles_checked=cycles_checked, errors=errs[:32])
