#!/usr/bin/env python3
"""
nex_scalpel.py - Master Orchestrator Shell & CLI Entrypoint (<= 150 LOC).
Binds dynamically to nex_scalpel_components via nex_init.router parent proxy.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from typing import Any, List
import nex_scalpel_components as _comp
from nex_init.router import install_parent_proxy

__version__ = "0.3.0"

PrecisionScalpel = _comp.PrecisionScalpel
WireCegisInterceptor = _comp.WireCegisInterceptor
sanitize_json_schema_for_openai = _comp.sanitize_json_schema_for_openai
inline_json_schema_refs = _comp.inline_json_schema_refs

def _fail(op: str, err: str, expect: str, got: str) -> int:
    sys.stderr.write(f"[FAIL:nex_scalpel:{op}] err={err[:120]} expect={expect} got={got[:120]}\n")
    sys.stderr.flush()
    return 1

def _run_probe_cfg(argv: List[str]) -> int:
    p = argparse.ArgumentParser(prog="nex-scalpel probe-cfg", description="Probe Lark CFG local llguidance fuel & live OpenAI lane parity.")
    p.add_argument("file", help="Path to .lark grammar file (or '-' for stdin).")
    p.add_argument("--model", default="gpt-6-luna", help="Target OpenAI model identifier.")
    p.add_argument("--lanes", default="stateless,previous_response_id,conversation", help="Comma-separated OpenAI lanes to probe.")
    p.add_argument("--reps", type=int, default=1, help="Probe repetitions per lane.")
    p.add_argument("--local-only", action="store_true", help="Skip live OpenAI API calls; measure local llguidance fuel only.")
    p.add_argument("--json-out", action="store_true", help="Emit JSON report.")
    args = p.parse_args(argv)
    if args.file == "-":
        lark_src = sys.stdin.read()
    else:
        fp = Path(args.file)
        if not fp.is_file():
            return _fail("probe_cfg", f"FileNotFound:{args.file}", "existing_lark_file", "missing")
        lark_src = fp.read_text(encoding="utf-8", errors="replace")
    local_info = _comp.measure_local_llg_fuel(lark_src)
    lane_res = [] if args.local_only else _comp.probe_openai_cfg_lanes(
        lark_src, model=args.model, lanes=[x.strip() for x in args.lanes.split(",") if x.strip()], reps=max(1, args.reps),
    )
    rec = ("local_ok" if local_info.get("valid_default") else "local_invalid") if args.local_only else _comp.recommend_transport(lane_res)
    payload = {"lark_bytes": len(lark_src.encode("utf-8")), "recommended": rec, "local_llg": local_info, "lanes": lane_res}
    sys.stdout.write(json.dumps(payload, indent=2) + "\n" if args.json_out else f"recommended={rec} bytes={payload['lark_bytes']} local_min_fuel={local_info.get('min_fuel')}\n")
    return 0 if (local_info.get("valid_default") if args.local_only else rec != "json_schema_fallback") else 1

def _run_emit_cfg(argv: List[str]) -> int:
    p = argparse.ArgumentParser(prog="nex-scalpel emit-cfg", description="Emit Lark CFG and/or Strict JSON Schema from CfgBlueprintIR JSON.")
    p.add_argument("file", help="Path to CfgBlueprintIR JSON file (or '-' for stdin).")
    p.add_argument("--format", dest="fmt", choices=("lark", "json_schema", "both"), default="both", help="Output format.")
    p.add_argument("--no-share-branches", action="store_true", help="Disable shared branch-body rule deduplication.")
    p.add_argument("--out", default=None, help="Optional destination path for single-format output.")
    args = p.parse_args(argv)
    try:
        raw_txt = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        ir = _comp.ir_from_dict(json.loads(raw_txt))
    except Exception as exc:
        return _fail("emit_cfg", f"{type(exc).__name__}:{exc}", "valid_cfg_ir_json", type(exc).__name__)
    share = not args.no_share_branches
    lark_src = _comp.compile_ir_to_lark(ir, share_branch_rules=share) if args.fmt in ("lark", "both") else ""
    schema = _comp.compile_ir_to_strict_json_schema(ir) if args.fmt in ("json_schema", "both") else {}
    rendered = lark_src if args.fmt == "lark" else (json.dumps(schema, indent=2) + "\n" if args.fmt == "json_schema" else json.dumps({"tool_name": ir.tool_name, "lark_bytes": len(lark_src.encode("utf-8")), "lark": lark_src, "json_schema": schema}, indent=2) + "\n")
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0

def run_cli(argv: List[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "probe-cfg":
        return _run_probe_cfg(args_list[1:])
    if args_list and args_list[0] == "emit-cfg":
        return _run_emit_cfg(args_list[1:])
    parser = argparse.ArgumentParser(prog="nex-scalpel", description="Sub-Millisecond Pre-LLM Deterministic AST & FSM Surgery Engine.")
    parser.add_argument("file", nargs="?", default=None, help="Target source or FSM file to inspect and repair.")
    parser.add_argument("--task-name", "-t", default="SUBSYSTEM", help="Subsystem identifier for root block.")
    parser.add_argument("--audit-json", "-a", default=None, help="Path or inline JSON of prover audit report.")
    parser.add_argument("--write", "-w", action="store_true", help="Write healed output back in-place.")
    parser.add_argument("--json-out", action="store_true", help="Output structured JSON telemetry.")
    parser.add_argument("--version", "-v", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(args_list)
    if args.file and args.file != "-":
        p = Path(args.file)
        if not p.is_file():
            return _fail("cli", f"Target file not found: {args.file}", "existing_file", "missing")
        raw_payload = p.read_text(encoding="utf-8", errors="replace")
    elif not sys.stdin.isatty() or args.file == "-":
        raw_payload = sys.stdin.read()
    else:
        parser.print_help()
        return 0
    audit_report: dict[str, Any] = {}
    if args.audit_json:
        try:
            ap = Path(args.audit_json)
            audit_report = json.loads(ap.read_text(encoding="utf-8") if ap.is_file() else args.audit_json)
        except Exception as exc:
            sys.stderr.write(f"[WARN] Failed to parse --audit-json: {exc}\n")

    healed, was_repaired, actions = PrecisionScalpel().heal(raw_payload, audit_report=audit_report, task_name=args.task_name)
    if args.write and args.file and args.file != "-":
        Path(args.file).write_text(healed, encoding="utf-8")
    if args.json_out:
        sys.stdout.write(json.dumps({"status": "REPAIRED" if was_repaired else "PRISTINE", "was_repaired": was_repaired, "actions_count": len(actions), "actions": actions, "healed_code": healed}, indent=2) + "\n")
    else:
        sys.stdout.write(healed + ("\n" if not healed.endswith("\n") else ""))
    return 0


def main() -> None:
    sys.exit(run_cli(sys.argv[1:]))


__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)

if __name__ == "__main__":
    main()
