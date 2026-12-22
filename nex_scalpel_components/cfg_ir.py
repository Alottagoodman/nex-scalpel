"""
cfg_ir.py - Provider-neutral DPv2-IS IR for Dual Lark CFG / Strict JSON Schema Emission.
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Dict, List

from pydantic import BaseModel, ConfigDict, Field


class _StrictIrModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        validate_assignment=True,
        json_schema_extra={"additionalProperties": False},
    )


class CfgFieldKind(str, Enum):
    ENUM_CHOICE = "ENUM_CHOICE"
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    ISO_DATE = "ISO_DATE"
    SINGLE_LINE = "SINGLE_LINE"
    FREE_TEXT = "FREE_TEXT"


class CfgFieldSpec(_StrictIrModel):
    field_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$", description="Snake-case identifier for this emitted field.", json_schema_extra={"example": "relay_dwell_s"})]
    kind: Annotated[CfgFieldKind, Field(description="Primitive or bounded text type emitted for this field.", json_schema_extra={"example": "INTEGER"})]
    guidance: Annotated[str, Field(min_length=8, max_length=320, description="Operational constraint description rendered in tool schemas.", json_schema_extra={"example": "Mechanical relay dwell in seconds (10..3600)."})]
    max_chars: Annotated[int, Field(ge=8, le=2400, description="Maximum character ceiling enforced on text fields.", json_schema_extra={"example": 120})]
    int_min: Annotated[int, Field(ge=-1_000_000, le=1_000_000, description="Inclusive integer floor for INTEGER fields.", json_schema_extra={"example": 10})]
    int_max: Annotated[int, Field(ge=-1_000_000, le=1_000_000, description="Inclusive integer ceiling for INTEGER fields.", json_schema_extra={"example": 3600})]
    enum_choices: Annotated[List[str], Field(min_length=0, max_length=24, description="Allowed literals for ENUM_CHOICE fields; empty otherwise.", json_schema_extra={"example": ["WAVE", "BLE_ARRIVAL"]})]


class CfgBranchSpec(_StrictIrModel):
    branch_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$", description="Unique discriminator tag for this mutually exclusive branch.", json_schema_extra={"example": "relay_stage_safe"})]
    summary: Annotated[str, Field(min_length=8, max_length=320, description="When to select this branch over sibling alternatives.", json_schema_extra={"example": "Stage relay tiers with dwell and wattage caps."})]
    fields: Annotated[List[CfgFieldSpec], Field(min_length=1, max_length=12, description="Ordered fields emitted inside this branch payload.")]


class CfgCycleSpec(_StrictIrModel):
    enabled: Annotated[bool, Field(description="Whether bounded iterative cycle steps follow initial draft.", json_schema_extra={"example": True})]
    loop_label: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,31}$", description="Semantic label for one iterative cycle record.", json_schema_extra={"example": "scene_step"})]
    min_cycles: Annotated[int, Field(ge=1, le=12, description="Minimum cycle count required when loop is enabled.", json_schema_extra={"example": 1})]
    max_cycles: Annotated[int, Field(ge=1, le=12, description="Maximum cycle count allowed when loop is enabled.", json_schema_extra={"example": 8})]
    stop_flag_field_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$", description="Boolean post-union field that terminates the loop when true.", json_schema_extra={"example": "sequence_complete"})]
    cycle_branches: Annotated[List[CfgBranchSpec], Field(min_length=0, max_length=12, description="Mutually exclusive branches allowed inside each cycle step.")]
    post_union_fields: Annotated[List[CfgFieldSpec], Field(min_length=0, max_length=4, description="Fields emitted after the chosen cycle branch on every step.")]


class CfgBlueprintIR(_StrictIrModel):
    tool_name: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{2,47}$", description="Canonical snake-case tool identifier exposed to the model.", json_schema_extra={"example": "nex_xmas_scene_dsl"})]
    tool_purpose: Annotated[str, Field(min_length=12, max_length=320, description="Concise purpose rendered into tool description metadata.", json_schema_extra={"example": "Compile safe dwell-locked choreography steps."})]
    initial_branches: Annotated[List[CfgBranchSpec], Field(min_length=1, max_length=12, description="Mutually exclusive branches available for the initial record.")]
    cycle_loop: Annotated[CfgCycleSpec, Field(description="Bounded iterative cycle-loop specification for multi-step traces.")]
    enable_audit_gate: Annotated[bool, Field(description="Whether AUDIT PASS/FAIL gate splits clean vs repaired conclusions.", json_schema_extra={"example": True})]
    correction_branches: Annotated[List[CfgBranchSpec], Field(min_length=0, max_length=12, description="Replacement branches permitted after AUDIT FAIL.")]
    conclusion_fields: Annotated[List[CfgFieldSpec], Field(min_length=1, max_length=8, description="Final conclusion fields emitted after audit gate resolution.")]


class CfgGateResult(_StrictIrModel):
    ok: Annotated[bool, Field(description="True when every structural and bound invariant passed.", json_schema_extra={"example": True})]
    transport: Annotated[str, Field(min_length=2, max_length=48, description="Transport that produced the verified payload.", json_schema_extra={"example": "json_schema"})]
    cycles_checked: Annotated[int, Field(ge=0, le=64, description="Total cycle records validated against IR bounds.", json_schema_extra={"example": 7})]
    errors: Annotated[List[str], Field(min_length=0, max_length=32, description="Ordered list of invariant failures; empty when ok is true.", json_schema_extra={"example": []})]


def ir_from_dict(raw: Dict[str, object]) -> CfgBlueprintIR:
    """Validate and normalize a plain dictionary (or GrammarBlueprint dump) into CfgBlueprintIR."""
    return CfgBlueprintIR.model_validate(raw)


CfgFieldSpec.model_rebuild()
CfgBranchSpec.model_rebuild()
CfgCycleSpec.model_rebuild()
CfgBlueprintIR.model_rebuild()
CfgGateResult.model_rebuild()
