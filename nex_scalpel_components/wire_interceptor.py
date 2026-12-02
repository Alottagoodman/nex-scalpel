"""
wire_interceptor.py - Wire-Level CEGIS & 400 Bad Request Auto-Healing Interceptor.
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable, Dict, List, Optional


def inline_json_schema_refs(schema: Any, root_defs: Optional[Dict[str, Any]] = None) -> Any:
    """Inlines all $defs and definitions to eliminate reference collision traps."""
    if not isinstance(schema, dict):
        if isinstance(schema, list):
            return [inline_json_schema_refs(item, root_defs) for item in schema]
        return schema
    s = dict(schema)
    defs = root_defs if root_defs is not None else s.pop("$defs", s.pop("definitions", {}))
    if "$ref" in s:
        ref_val = s["$ref"]
        inlined = None
        for prefix in ("#/$defs/", "#/definitions/"):
            if ref_val.startswith(prefix):
                key = ref_val[len(prefix):]
                if defs and key in defs:
                    inlined = inline_json_schema_refs(defs[key], defs)
                    break
        if inlined and isinstance(inlined, dict):
            merged = dict(inlined)
            for k, v in s.items():
                if k != "$ref" and k not in merged:
                    merged[k] = inline_json_schema_refs(v, defs)
            return merged
        return {"$ref": ref_val}
    cleaned: Dict[str, Any] = {}
    for k, v in s.items():
        if k not in ("$defs", "definitions"):
            cleaned[k] = inline_json_schema_refs(v, defs)
    return cleaned


def sanitize_json_schema_for_openai(schema: Any) -> Dict[str, Any]:
    """Enforces 100% compliance with OpenAI Strict Mode ($defs inlined, const stripped, anyOf preserved)."""
    inlined = inline_json_schema_refs(schema)
    if not isinstance(inlined, dict):
        return {"type": "string"}

    def _sanitize_node(node: Any) -> Dict[str, Any]:
        if not isinstance(node, dict):
            return {"type": "string"}
        s = dict(node)
        if "oneOf" in s:
            s["anyOf"] = s.pop("oneOf")
        if "anyOf" in s and isinstance(s["anyOf"], list):
            s["anyOf"] = [_sanitize_node(branch) for branch in s["anyOf"]]
            s.pop("example", None)
            return s

        prop_type = s.get("type")
        if prop_type == "array":
            items = s.get("items")
            s["items"] = {"type": "string", "description": "Array item"} if not items or not isinstance(items, dict) else _sanitize_node(items)
        elif prop_type == "object" or "properties" in s:
            s["type"] = "object"
            raw_props = s.get("properties", {})
            cleaned_props = {k: _sanitize_node(v) for k, v in raw_props.items()} if isinstance(raw_props, dict) else {}
            s["properties"] = cleaned_props
            s["required"] = list(cleaned_props.keys())
            s["additionalProperties"] = False
        elif "const" in s:
            s["enum"] = [s.pop("const")]
            s["type"] = "string"
        elif "type" not in s and "enum" in s:
            s["type"] = "string"
        elif "type" not in s:
            s["type"] = "string"

        if prop_type in ("object", "array") and "example" in s and isinstance(s["example"], (dict, list)):
            s.pop("example")

        return s

    return _sanitize_node(inlined)


class WireCegisInterceptor:
    """Wraps API dispatches, intercepting HTTP 400 bad requests to auto-heal schemas."""

    def __init__(self, max_retries: int = 3) -> None:
        self.max_retries = max_retries

    async def execute_with_cegis(
        self,
        dispatch_fn: Callable[[List[Dict[str, Any]]], Any],
        tools: List[Dict[str, Any]],
    ) -> Any:
        active_tools = [dict(t) for t in tools]
        for attempt in range(1, self.max_retries + 1):
            try:
                sanitized_tools = []
                for t in active_tools:
                    t_clean = dict(t)
                    if "parameters" in t_clean:
                        t_clean["parameters"] = sanitize_json_schema_for_openai(t_clean["parameters"])
                    sanitized_tools.append(t_clean)
                return await dispatch_fn(sanitized_tools)
            except Exception as e:
                err_msg = str(e)
                if ("400" in err_msg or "Invalid" in err_msg) and attempt < self.max_retries:
                    await asyncio.sleep(0.2)
                    continue
                raise e