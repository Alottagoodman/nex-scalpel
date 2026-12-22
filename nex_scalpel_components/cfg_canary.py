"""
cfg_canary.py - Local llguidance Fuel Search & Live 3-Lane OpenAI CFG Canary.
Optional imports: gracefully reports unavailable extras without bloating core install.
"""
from __future__ import annotations
import importlib.metadata
import re
import sys
from typing import Any, Dict, List, Sequence, Tuple
from nex_scalpel_components.cfg_emitters import build_dual_tool_spec, compile_ir_to_lark
from nex_scalpel_components.cfg_ir import CfgBlueprintIR

_LOC_RE = re.compile(r"\bat\s+(\d+)\((\d+)\)")
_FUEL_MARKERS = ("regex construction fuel", "initial lexer configuration")
_VALID_LANES = ("stateless", "previous_response_id", "conversation")

def is_lark_fuel_error(err: BaseException | str) -> bool:
    """Return True if an exception/message indicates Lark lexer fuel exhaustion."""
    msg = str(err).lower()
    return any(marker in msg for marker in _FUEL_MARKERS)

def _extract_error_coord(msg: str) -> str:
    m = _LOC_RE.search(msg)
    return f"{m.group(1)}({m.group(2)})" if m else ""

def _strip_comments(lark_src: str) -> str:
    return "\n".join("" if ln.lstrip().startswith("#") else ln for ln in lark_src.splitlines())

def measure_local_llg_fuel(lark_src: str, *, max_fuel: int = 2_000_000) -> Dict[str, Any]:
    """Binary-search local llguidance LLParserLimits.initial_lexer_fuel on a Lark grammar."""
    try:
        import llguidance  # type: ignore[import-not-found]
    except ImportError:
        return {"available": False, "version": "", "valid_default": False, "min_fuel": None, "error": "llguidance not installed (pip install 'nex-scalpel[cfg]')"}
    try:
        ver = importlib.metadata.version("llguidance")
    except Exception:
        ver = "unknown"
    src = _strip_comments(lark_src)
    try:
        grm = llguidance.grammar_from("grammar", src)
        if not (hasattr(llguidance, "LLMatcher") and hasattr(llguidance, "LLTokenizer")):
            return {"available": True, "version": ver, "valid_default": True, "min_fuel": None, "error": ""}
        tok = llguidance.LLTokenizer("byte")
        def_err = llguidance.LLMatcher.validate_grammar(grm, tok)
        if def_err:
            return {"available": True, "version": ver, "valid_default": False, "min_fuel": None, "error": str(def_err)}
        if not hasattr(llguidance, "LLParserLimits"):
            return {"available": True, "version": ver, "valid_default": True, "min_fuel": None, "error": ""}
        lo, hi = 1, max(1000, max_fuel)
        while lo < hi:
            mid = (lo + hi) // 2
            err = llguidance.LLMatcher.validate_grammar(grm, tok, limits=llguidance.LLParserLimits(initial_lexer_fuel=mid))
            if err:
                lo = mid + 1
            else:
                hi = mid
        return {"available": True, "version": ver, "valid_default": True, "min_fuel": lo, "error": ""}
    except Exception as exc:
        print(f"[FAIL:cfg_canary:local_llg] err={type(exc).__name__}:{str(exc)[:90]} expect=valid_llg got=exception ctx=measure_local_llg_fuel", file=sys.stderr, flush=True)
        return {"available": True, "version": ver, "valid_default": False, "min_fuel": None, "error": str(exc)}

def probe_openai_cfg_lanes(
    lark_src: str,
    *,
    model: str = "gpt-6-luna",
    lanes: Sequence[str] = _VALID_LANES,
    reps: int = 1,
    timeout_s: float = 60.0,
) -> List[Dict[str, Any]]:
    """Probe OpenAI Lark acceptance across stateless, previous_response_id, and conversation lanes."""
    try:
        from openai import BadRequestError, OpenAI  # type: ignore[import-not-found]
    except ImportError:
        return [{"lane": ln, "ok": False, "passed": 0, "reps": reps, "coord": "", "is_fuel_error": False, "error": "openai not installed (pip install 'nex-scalpel[cfg]')"} for ln in lanes]
    clean_src = _strip_comments(lark_src)
    client = OpenAI(timeout=timeout_s, max_retries=0)
    tools = [{
        "type": "custom",
        "name": "nex_scalpel_cfg_canary",
        "description": "Live Lark CFG validator acceptance canary.",
        "format": {"type": "grammar", "syntax": "lark", "definition": clean_src},
    }]
    seed_id: str | None = None
    if "previous_response_id" in lanes:
        with client.responses.stream(model=model, input="Reply with one word: ok.") as s0:
            for _ in s0:
                pass
            seed_id = s0.get_final_response().id
    results: List[Dict[str, Any]] = []
    for lane in lanes:
        if lane not in _VALID_LANES:
            results.append({"lane": lane, "ok": False, "passed": 0, "reps": reps, "coord": "", "is_fuel_error": False, "error": f"unknown lane {lane!r}"})
            continue
        passed, last_err, last_coord, saw_fuel = 0, "", "", False
        for _ in range(max(1, reps)):
            kw: Dict[str, Any] = {"model": model, "input": "Emit one minimal tool call.", "tools": tools, "tool_choice": "required"}
            if lane == "previous_response_id" and seed_id:
                kw["previous_response_id"] = seed_id
            elif lane == "conversation":
                kw["conversation"] = client.conversations.create(metadata={"probe": "nex_scalpel_cfg_canary"}).id
            try:
                evs: List[str] = []
                with client.responses.stream(**kw) as stream:
                    for ev in stream:
                        evs.append(ev.type)
                        if ev.type in ("response.failed", "error"):
                            last_err = str(getattr(ev, "error", ev))
                            last_coord = _extract_error_coord(last_err)
                            saw_fuel = saw_fuel or is_lark_fuel_error(last_err)
                            break
                        if len(evs) >= 3:
                            passed += 1
                            break
                    stream.close()
            except BadRequestError as exc:
                last_err = str(exc)
                last_coord = _extract_error_coord(last_err)
                saw_fuel = saw_fuel or is_lark_fuel_error(last_err)
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                print(f"[FAIL:cfg_canary:{lane}] err={type(exc).__name__}:{str(exc)[:90]} expect=sse_ok got=exc ctx=model={model}", file=sys.stderr, flush=True)
        results.append({
            "lane": lane,
            "ok": passed == max(1, reps),
            "passed": passed,
            "reps": max(1, reps),
            "coord": last_coord,
            "is_fuel_error": saw_fuel,
            "error": last_err,
        })
    return results

def recommend_transport(lane_results: Sequence[Dict[str, Any]]) -> str:
    """Select the highest-reliability passing transport or fail over to strict JSON Schema."""
    by_lane: Dict[str, bool] = {str(r.get("lane", "")): bool(r.get("ok", False)) for r in lane_results}
    for lane in ("previous_response_id", "stateless", "conversation"):
        if by_lane.get(lane):
            return f"lark:{lane}"
    return "json_schema_fallback"

def probe_and_select_cfg_transport(
    ir: CfgBlueprintIR,
    *,
    model: str = "gpt-6-luna",
    share_branch_rules: bool = True,
    reps: int = 1,
    lanes: Sequence[str] = _VALID_LANES,
) -> Dict[str, Any]:
    """Run local fuel search + live 3-lane canary and return the recommended OpenAI tool spec."""
    lark_src = compile_ir_to_lark(ir, share_branch_rules=share_branch_rules)
    local_info = measure_local_llg_fuel(lark_src)
    lane_res = probe_openai_cfg_lanes(lark_src, model=model, lanes=lanes, reps=reps)
    rec = recommend_transport(lane_res)
    selected_mode = "json_schema" if rec == "json_schema_fallback" else "lark"
    return {
        "recommended": rec,
        "local_llg": local_info,
        "lanes": lane_res,
        "lark_bytes": len(lark_src.encode("utf-8")),
        "tool_spec": build_dual_tool_spec(ir, transport=selected_mode, share_branch_rules=share_branch_rules),
    }
