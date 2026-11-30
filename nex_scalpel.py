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

__version__ = "0.1.0"

# Direct module-level bindings for instant resolution & IDE/type parity
PrecisionScalpel = _comp.PrecisionScalpel
WireCegisInterceptor = _comp.WireCegisInterceptor
sanitize_json_schema_for_openai = _comp.sanitize_json_schema_for_openai
inline_json_schema_refs = _comp.inline_json_schema_refs


def run_cli(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nex-scalpel",
        description="Sub-Millisecond Pre-LLM Deterministic AST & FSM Surgery Engine.",
    )
    parser.add_argument(
        "file",
        nargs="?",
        default=None,
        help="Target source or FSM file to inspect and surgically repair.",
    )
    parser.add_argument(
        "--task-name",
        "-t",
        default="SUBSYSTEM",
        help="Subsystem identifier for root block enclosure (default: SUBSYSTEM).",
    )
    parser.add_argument(
        "--audit-json",
        "-a",
        default=None,
        help="Optional path or inline JSON string of prover/compiler audit report.",
    )
    parser.add_argument(
        "--write",
        "-w",
        action="store_true",
        help="Write healed output back to source file in-place.",
    )
    parser.add_argument(
        "--json-out",
        action="store_true",
        help="Output structured JSON telemetry with repair actions.",
    )
    parser.add_argument(
        "--version",
        "-v",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    args = parser.parse_args(argv)

    raw_payload = ""
    if args.file and args.file != "-":
        p = Path(args.file)
        if not p.is_file():
            sys.stderr.write(f"[FATAL] Target file not found: {args.file}\n")
            return 1
        raw_payload = p.read_text(encoding="utf-8", errors="replace")
    elif not sys.stdin.isatty() or args.file == "-":
        raw_payload = sys.stdin.read()
    else:
        parser.print_help()
        return 0

    audit_report = {}
    if args.audit_json:
        try:
            if Path(args.audit_json).is_file():
                audit_report = json.loads(Path(args.audit_json).read_text(encoding="utf-8"))
            else:
                audit_report = json.loads(args.audit_json)
        except Exception as e:
            sys.stderr.write(f"[WARN] Failed to parse --audit-json: {e}\n")

    scalpel: Any = PrecisionScalpel()
    healed, was_repaired, actions = scalpel.heal(
        raw_payload, audit_report=audit_report, task_name=args.task_name
    )

    if args.write and args.file and args.file != "-":
        Path(args.file).write_text(healed, encoding="utf-8")

    if args.json_out:
        out = {
            "status": "REPAIRED" if was_repaired else "PRISTINE",
            "was_repaired": was_repaired,
            "actions_count": len(actions),
            "actions": actions,
            "healed_code": healed,
        }
        sys.stdout.write(json.dumps(out, indent=2) + "\n")
    else:
        sys.stdout.write(healed + ("\n" if not healed.endswith("\n") else ""))

    return 0


def main() -> None:
    sys.exit(run_cli(sys.argv[1:]))


# Dynamic parent proxy backed by nex_init.router
__getattr__, __dir__, __all__ = install_parent_proxy(globals(), __file__, __name__)

if __name__ == "__main__":
    main()
