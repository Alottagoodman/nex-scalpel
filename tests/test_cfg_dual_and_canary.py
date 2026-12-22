from __future__ import annotations

import io
import json
import re
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

import pytest

import nex_scalpel


def _sample_ir_dict() -> dict:
    triggers = ["PROXIMITY_CLOSE", "WAVE", "BLE_ARRIVAL", "CLOSED_FIST"]
    led_branch = {
        "branch_id": "interactive_led_zone",
        "summary": "Drive direct RGB LED output zone safely.",
        "fields": [
            {"field_id": "trigger", "kind": "ENUM_CHOICE", "guidance": "Interaction trigger event.", "max_chars": 24, "int_min": 0, "int_max": 1, "enum_choices": triggers},
            {"field_id": "zone", "kind": "INTEGER", "guidance": "LED zone selector 0 or 1.", "max_chars": 10, "int_min": 0, "int_max": 1, "enum_choices": []},
            {"field_id": "brightness", "kind": "INTEGER", "guidance": "Brightness 0..255 inclusive.", "max_chars": 10, "int_min": 0, "int_max": 255, "enum_choices": []},
        ],
    }
    relay_branch = {
        "branch_id": "relay_stage_safe",
        "summary": "Stage relay tiers honoring dwell floor and wattage cap.",
        "fields": [
            {"field_id": "trigger", "kind": "ENUM_CHOICE", "guidance": "Interaction trigger event.", "max_chars": 24, "int_min": 0, "int_max": 1, "enum_choices": triggers},
            {"field_id": "relay_dwell_s", "kind": "INTEGER", "guidance": "Mechanical dwell seconds 10..3600.", "max_chars": 10, "int_min": 10, "int_max": 3600, "enum_choices": []},
            {"field_id": "est_total_watts", "kind": "INTEGER", "guidance": "Total load watts 0..1440.", "max_chars": 10, "int_min": 0, "int_max": 1440, "enum_choices": []},
        ],
    }
    return {
        "tool_name": "nex_xmas_scene_dsl",
        "tool_purpose": "Compile safe dwell-locked choreography steps.",
        "initial_branches": [led_branch, relay_branch],
        "cycle_loop": {
            "enabled": True,
            "loop_label": "scene_step",
            "min_cycles": 1,
            "max_cycles": 4,
            "stop_flag_field_id": "sequence_complete",
            "cycle_branches": [led_branch, relay_branch],
            "post_union_fields": [
                {"field_id": "sequence_complete", "kind": "BOOLEAN", "guidance": "Set true on final choreography step.", "max_chars": 10, "int_min": 0, "int_max": 1, "enum_choices": []},
            ],
        },
        "enable_audit_gate": True,
        "correction_branches": [relay_branch],
        "conclusion_fields": [
            {"field_id": "resolution_status", "kind": "ENUM_CHOICE", "guidance": "Audit resolution status.", "max_chars": 24, "int_min": 0, "int_max": 1, "enum_choices": ["ACCEPTED_CLEAN", "REPAIRED_AND_SOUND", "UNRESOLVED_DEFECT"]},
            {"field_id": "summary", "kind": "SINGLE_LINE", "guidance": "Concise single-line final summary.", "max_chars": 120, "int_min": 0, "int_max": 1, "enum_choices": []},
        ],
    }


def _walk_schema_keys(node: object, bad_keys: set[str]) -> list[str]:
    found: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in bad_keys:
                found.append(k)
            found.extend(_walk_schema_keys(v, bad_keys))
    elif isinstance(node, list):
        for item in node:
            found.extend(_walk_schema_keys(item, bad_keys))
    return found


def test_cfg_dual_lark_sharing_and_interning() -> None:
    ir = nex_scalpel.ir_from_dict(_sample_ir_dict())
    lark_shared = nex_scalpel.compile_ir_to_lark(ir, share_branch_rules=True)
    lark_unshared = nex_scalpel.compile_ir_to_lark(ir, share_branch_rules=False)
    assert len(lark_shared) < len(lark_unshared)
    assert "ml_line_240: NL T_ML_240" in lark_shared
    assert r"[\x20-\x7e\t]" in lark_shared
    assert lark_shared.count('"PROXIMITY_CLOSE"') == 1
    assert "body_sh_interactive_led_zone:" in lark_shared
    # Verify exact integer range regex semantics for negative & positive bounds
    pat_neg = re.compile(r"^(?:" + nex_scalpel.compile_int_range_regex(-15, 25)[1:-1] + r")$")
    for v in range(-25, 35):
        assert bool(pat_neg.match(str(v))) == (-15 <= v <= 25)


def test_cfg_strict_json_schema_closure() -> None:
    ir = nex_scalpel.ir_from_dict(_sample_ir_dict())
    schema = nex_scalpel.compile_ir_to_strict_json_schema(ir)
    assert schema["additionalProperties"] is False
    bad = _walk_schema_keys(schema, {"$defs", "definitions", "$ref", "const", "oneOf", "minimum", "maximum", "minLength", "maxLength"})
    assert bad == []
    spec_fn = nex_scalpel.build_dual_tool_spec(ir, transport="json_schema")
    assert spec_fn["type"] == "function" and spec_fn["strict"] is True
    spec_lark = nex_scalpel.build_dual_tool_spec(ir, transport="lark")
    assert spec_lark["type"] == "custom" and spec_lark["format"]["syntax"] == "lark"


def test_shared_verifier_catches_bounds_bool_and_audit_defects() -> None:
    ir = nex_scalpel.ir_from_dict(_sample_ir_dict())
    good = {
        "initial": {"branch_id": "interactive_led_zone", "trigger": "BLE_ARRIVAL", "zone": 0, "brightness": 130},
        "cycles": [{"branch_id": "relay_stage_safe", "trigger": "WAVE", "relay_dwell_s": 12, "est_total_watts": 396, "sequence_complete": True}],
        "audit_status": "PASS",
        "correction": None,
        "conclusion": {"resolution_status": "ACCEPTED_CLEAN", "summary": "All bounds clean."},
    }
    assert nex_scalpel.validate_ir_payload(ir, good).ok is True

    bad = json.loads(json.dumps(good))
    bad["initial"]["zone"] = True  # bool must never pass as int
    bad["cycles"][0]["relay_dwell_s"] = 5  # violates 10s hard floor
    bad["cycles"][0]["est_total_watts"] = 2000  # violates 1440W ceiling
    bad["audit_status"] = "FAIL"
    bad["correction"] = None
    res = nex_scalpel.validate_ir_payload(ir, bad)
    assert res.ok is False
    assert any("zone" in e for e in res.errors)
    assert any("relay_dwell_s" in e for e in res.errors)
    assert any("est_total_watts" in e for e in res.errors)
    assert any("correction" in e for e in res.errors)


def test_canary_helpers_and_transport_routing() -> None:
    assert nex_scalpel.is_lark_fuel_error("Invalid lark grammar. at 85(19): regex construction fuel exhausted") is True
    assert nex_scalpel.is_lark_fuel_error("timeout") is False
    assert nex_scalpel.recommend_transport([{"lane": "conversation", "ok": False}, {"lane": "stateless", "ok": True}, {"lane": "previous_response_id", "ok": True}]) == "lark:previous_response_id"
    assert nex_scalpel.recommend_transport([{"lane": "conversation", "ok": False}, {"lane": "stateless", "ok": True}]) == "lark:stateless"
    assert nex_scalpel.recommend_transport([{"lane": "conversation", "ok": False}, {"lane": "stateless", "ok": False}]) == "json_schema_fallback"


def test_cli_emit_and_probe_local_only() -> None:
    ir = nex_scalpel.ir_from_dict(_sample_ir_dict())
    with tempfile.TemporaryDirectory() as td:
        ir_path = Path(td) / "ir.json"
        lark_path = Path(td) / "out.lark"
        ir_path.write_text(json.dumps(ir.model_dump()), encoding="utf-8")

        rc = nex_scalpel.run_cli(["emit-cfg", str(ir_path), "--format", "lark", "--out", str(lark_path)])
        assert rc == 0 and lark_path.is_file()

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc_probe = nex_scalpel.run_cli(["probe-cfg", str(lark_path), "--local-only", "--json-out"])
        report = json.loads(buf.getvalue())
        if report["local_llg"]["available"]:
            assert rc_probe == 0 and report["local_llg"]["valid_default"] is True
        else:
            assert rc_probe == 1


def test_optional_local_llg_fuel_on_shared_grammar() -> None:
    pytest.importorskip("llguidance")
    ir = nex_scalpel.ir_from_dict(_sample_ir_dict())
    shared = nex_scalpel.measure_local_llg_fuel(nex_scalpel.compile_ir_to_lark(ir, share_branch_rules=True))
    unshared = nex_scalpel.measure_local_llg_fuel(nex_scalpel.compile_ir_to_lark(ir, share_branch_rules=False))
    assert shared["valid_default"] is True and unshared["valid_default"] is True
    assert shared["min_fuel"] is not None and shared["min_fuel"] <= unshared["min_fuel"]
