"""
models.py - DPv2-IS Pydantic Schemas, Enums & Typed Contracts for Surgery Engine.
"""
from __future__ import annotations

from enum import Enum
from typing import Annotated, List, Union
from pydantic import BaseModel, ConfigDict, Field

OPENAI_STRICT_CONFIG = ConfigDict(
    extra="forbid",
    populate_by_name=True,
    validate_assignment=True,
    json_schema_extra={"additionalProperties": False},
)


class SurgeryStatusTag(str, Enum):
    STATUS_PRISTINE = "PRISTINE"
    STATUS_HEALED = "HEALED"
    STATUS_FAILED = "FAILED"


class FsmDefectKind(str, Enum):
    MARKDOWN_PREAMBLE = "MARKDOWN_PREAMBLE"
    SYNTAX_SEMICOLON = "SYNTAX_SEMICOLON"
    ARROW_CANONICALIZATION = "ARROW_CANONICALIZATION"
    ROOT_ENCLOSURE = "ROOT_ENCLOSURE"
    ORPHAN_STATE = "ORPHAN_STATE"
    DEADLOCK_TRAP = "DEADLOCK_TRAP"
    STATEMENT_DUPLICATION = "STATEMENT_DUPLICATION"


class SurgeryActionReceipt(BaseModel):
    model_config = OPENAI_STRICT_CONFIG
    defect_kind: Annotated[FsmDefectKind, Field(..., description="Classification of the repaired structural defect.")]
    description: Annotated[str, Field(..., min_length=10, max_length=500, description="Verbatim statement of surgical modification executed.", json_schema_extra={"example": "Injected missing state declaration: 'STATE RECOVERY;'"})]
    line_affected: Annotated[Union[int, None], Field(..., description="Physical line index repaired or null if global.", json_schema_extra={"example": 12})]


class ScalpelSurgeryReceipt(BaseModel):
    model_config = OPENAI_STRICT_CONFIG
    status: Annotated[SurgeryStatusTag, Field(..., description="Terminal operational status of surgery run.")]
    task_name: Annotated[str, Field(..., pattern=r"^[A-Z0-9_]{3,64}$", description="Normalized target subsystem identifier.", json_schema_extra={"example": "ROCKET_PROPULSION"})]
    actions_performed: Annotated[List[SurgeryActionReceipt], Field(..., description="Ordered array of deterministic mutations applied to payload.")]
    duration_ms: Annotated[float, Field(..., ge=0.0, le=1000.0, description="Total execution duration in milliseconds on physical CPU.", json_schema_extra={"example": 0.42})]
    healed_code: Annotated[str, Field(..., min_length=1, max_length=100000, description="Cleaned, compilable, and closed formal code payload.", json_schema_extra={"example": "MODEL TEST {\n  STATE SAFE;\n}"})]


SurgeryActionReceipt.model_rebuild()
ScalpelSurgeryReceipt.model_rebuild()
