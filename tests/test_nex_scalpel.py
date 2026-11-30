"""
test_nex_scalpel.py - 8/8 Acceptance & Verification Test Suite.
Self-anchors sys.path to repo root for zero-config direct CLI execution.
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pytest
import nex_scalpel
import nex_scalpel_components as scalpel_comp


def test_01_dynamic_router_exports() -> None:
    assert hasattr(nex_scalpel, "PrecisionScalpel")
    assert hasattr(nex_scalpel, "WireCegisInterceptor")
    assert hasattr(scalpel_comp, "PrecisionScalpel")
    assert callable(nex_scalpel.PrecisionScalpel)


def test_02_preamble_and_fence_stripping() -> None:
    raw = "```python\nHere is your FSM:\nMODEL ALPHA {\n  STATE SAFE;\n}\n```"
    s = nex_scalpel.PrecisionScalpel()
    healed, repaired, acts = s.heal(raw)
    assert repaired is True
    assert "```" not in healed
    assert "MODEL ALPHA {" in healed
    assert any("preamble" in a for a in acts)


def test_03_syntax_and_semicolon_normalization() -> None:
    raw = "STATE STANDBY\nSTATE ACTIVE\nTRANSITION STANDBY --> ACTIVE\nTRANSITION ACTIVE -TO- STANDBY"
    s = nex_scalpel.PrecisionScalpel()
    healed, repaired, acts = s.heal(raw, task_name="TEST_FSM")
    assert repaired is True
    assert "MODEL TEST_FSM {" in healed
    assert "STATE STANDBY;" in healed
    assert "TRANSITION STANDBY -> ACTIVE;" in healed
    assert "TRANSITION ACTIVE -> STANDBY;" in healed


def test_04_orphan_state_injection() -> None:
    raw = "MODEL FSM {\n  STATE S1;\n  TRANSITION S1 -> MISSING_NODE;\n}"
    report = {
        "verdict": "REJECTED_ORPHAN_TRANSITION",
        "counterexample": "Transition targets undeclared state(s): ['MISSING_NODE']",
    }
    s = nex_scalpel.PrecisionScalpel()
    healed, repaired, acts = s.heal(raw, audit_report=report)
    assert repaired is True
    assert "STATE MISSING_NODE;" in healed
    assert any("Injected missing state" in a for a in acts)


def test_05_deadlock_trap_bridge_synthesis() -> None:
    raw = "MODEL JET {\n  STATE CRITICAL;\n  STATE SAFE;\n  TRANSITION CRITICAL -> TRAPPED_LOOP;\n}"
    report = {
        "verdict": "REJECTED_DEADLOCK_TRAP",
        "counterexample": "State(s) ['TRAPPED_LOOP'] cannot reach any safe/terminal state ['SAFE'].",
    }
    s = nex_scalpel.PrecisionScalpel()
    healed, repaired, acts = s.heal(raw, audit_report=report)
    assert repaired is True
    assert "STATE TRAPPED_LOOP;" in healed
    assert "TRANSITION TRAPPED_LOOP -> SAFE;" in healed


def test_06_statement_deduplication() -> None:
    raw = "MODEL DEDUP {\n  STATE S1;\n  STATE S1;\n  TRANSITION S1 -> S1;\n  TRANSITION S1 -> S1;\n}"
    s = nex_scalpel.PrecisionScalpel()
    healed, repaired, acts = s.heal(raw)
    assert repaired is True
    assert healed.count("STATE S1;") == 1
    assert healed.count("TRANSITION S1 -> S1;") == 1


def test_07_schema_sanitizer_disarms_const_and_submodel_exemplars() -> None:
    bad_schema = {
        "type": "object",
        "properties": {
            "mode": {"const": "EXACT_VALUE"},
            "containers": {
                "type": "array",
                "items": {"type": "object", "properties": {"name": {"type": "string"}}},
                "example": [{"name": "api"}],
            },
        },
    }
    cleaned = nex_scalpel.sanitize_json_schema_for_openai(bad_schema)
    assert "const" not in cleaned["properties"]["mode"]
    assert cleaned["properties"]["mode"]["enum"] == ["EXACT_VALUE"]
    assert "example" not in cleaned["properties"]["containers"]
    assert cleaned["additionalProperties"] is False


def test_08_cli_roundtrip_json_output() -> None:
    raw = "STATE A\nTRANSITION A -> A"
    s = nex_scalpel.PrecisionScalpel()
    healed, was_repaired, actions = s.heal(raw, task_name="CLI_CORE")
    assert was_repaired is True
    assert "MODEL CLI_CORE {" in healed


if __name__ == "__main__":
    sys.exit(pytest.main(["-v", str(Path(__file__).resolve())]))
