# nex-scalpel ⚡

**Sub-Millisecond Pre-LLM Deterministic AST & FSM Surgery Engine for Autonomous AI Agents.**

[![PyPI version](https://img.shields.io/pypi/v/nex-scalpel.svg)](https://pypi.org/project/nex-scalpel/)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

Eliminate the 7% to 15% execution failure tax in autonomous agent workflows caused by trivial structural fractures: missing semicolons, Markdown fences wrapping executable blocks, broken state machine transition arrows, unclosed delimiters, and schema rejections.

---

## I. The Autonomous AI Failure Tax

When an autonomous agent emits a tool call or state machine with minor structural defects, standard frameworks (LangChain, AutoGen, CrewAI) burn an entire LLM generation turn:
- **Cost Penalty:** $0.03 – $0.20 USD per retry.
- **Latency Penalty:** 3 to 10 seconds of round-trip cloud inference delay.
- **Degradation:** Models frequently repeat or compound the structural hallucination.

**`nex-scalpel` heals these defects deterministically on the local CPU in $< 500\,\mu\text{s}$ (sub-50µs with native extensions), bypassing the LLM entirely.**

---

## II. Multi-Pass Surgery Pipeline

1. **Pass 0 (Preamble & Fences):** Strips markdown backticks and conversational banter (`"Sure, here is the model:"`).
2. **Pass 1 (Syntax & Semicolons):** Normalizes arrows (`-->`, `-TO-`, `==>` $\to$ `->`), canonicalizes keywords, and enforces terminal semicolons.
3. **Pass 2 (Root Enclosure):** Balances braces and encapsulates bare statements into formal `MODEL <NAME> { ... }` blocks.
4. **Pass 3 (Orphan State Injection):** Parses compiler/prover diagnostics and injects missing `STATE <NAME>;` declarations.
5. **Pass 4 (Deadlock Bridging):** Identifies terminal deadlocks and bridges them to safe attractor states (`SAFE`, `IDLE`, `FAULT_LOCKOUT`).
6. **Pass 5 (Deduplication):** Eliminates duplicate state and transition definitions.

---

## III. Installation & Quickstart

```bash
pip install nex-scalpel
