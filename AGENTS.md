# AGENTS.md — NeoAgent v3.5 AI-Native Repository Schema

> Progressive-disclosure entrypoint (<100 lines). Read this file first; follow `docs/AI-Map.md` for deeper specs and architecture.

## 1. System Identity
- **Name**: NeoAgent Studio v3.5 — Agentic Engineering Platform (Reasoning-Action Harness × Closed-Loop Delivery × Governed Review Protocol × Harness L1-L7)
- **Runtime**: Python >= 3.11 (Zero-dependency control plane & Studio desktop app; optional LangGraph/FastAPI/Docker data plane)
- **Four User Surfaces**:
  - `neo` / `neoagent` — NeoAgent CLI, streaming terminal agent (`neoagent/cli/main.py`)
  - `neo-desktop` — NeoAgent Studio, iOS × Codex style desktop app + Electron shell (`neoagent/desktop/` & `desktop/`)
  - `neo-devops` — Deterministic Closed-Loop DevOps & Harness L1-L7 CLI (`neoagent/cli/devops_cli.py`)
  - `neoagent-mcp` / `neoagent-server` — JSON-RPC 2.0 MCP Server & FastAPI Webhook Server

## 2. Module Topology
- `neoagent/core/` — `<think>` stream splitter, inter-turn CoT folding, parallel tool executor, SmartRouter, 3-tier memory, sandbox
- `neoagent/skills/` — 3-Tier progressive `SKILL.md` registry, dynamic stage/language router, Harness F1-F4 validator, outbound DLP redactor
- `neoagent/devops/` — Closed-loop engine (`INTAKE -> BUILD -> REVIEW <-> FIX -> PIPELINE <-> FIX -> RELEASE -> OBSERVE -> LEARN`), Harness L1-L7 (`harness.py`), DLP (`privacy.py`)
- `neoagent/devops/blueprint/` — Spec-to-Code Blueprint: AST-grounded EARS `spec.md`, multi-option `design.md` with 6-part contracts & `TC-*` table, zero-placeholder `tasks.md` DAG, independent `G1–G15`/`P1–P6`/`S-D-C` phase gates, artifact-state router, and Red/Green isolated subagent TDD controller (see `docs/BLUEPRINT_AND_STANDARDS.md`)
- `neoagent/devops/standards/` — 3-Layer Coding Standards Quality Stack compiler (5D Clean-Code Floor + 7-Rung Minimal-Code Ladder + 9-language guardrails) and deterministic `CleanCodeReviewer`
- `neoagent/devops/review/` — Governed Review Protocol: change attribution (introduced / carried-over / fixed), evidence grounding of LLM findings, rule catalog with public citations, security / scope / contract / test-evidence / S-D-C reviewers, independence attestation, per-round review record (see `docs/REVIEW_PROTOCOL.md`)
- `neoagent/desktop/` — Embedded HTTP/SSE local control-plane + Studio UI (`static/`: sidebar · views · inspector, light/dark tokens) + cross-platform native window launcher
- `desktop/` — Production Electron shell (`main.js`, `preload.js`, `electron-builder` packaging)
- `neoagent/mcp/` — Model Context Protocol stdio server (`16` tools + `3` resources)

## 3. Non-Negotiable Harness Red Lines (L1-L7)
1. **Context Ceiling (<40%)**: Keep active prompt in Smart Zone (`<=30%`); fold completed `<think>` traces and exchange state via `.neoagent-devops/artifacts/` files.
2. **Generator-Evaluator Separation**: Coding agents NEVER mark their own findings fixed; independent reviewers inspect fresh `git diff`. Independence is *attested* per round (inputs digest + sessions), never assumed. A finding the fixer believes wrong is disputed with evidence (`DISPUTE <id>: ...`), not silently ignored; findings needing a business fact or design ruling escalate with a decision brief instead of being guessed at.
3. **Anti-Cheat (`CRITICAL`)**: Never skip/xfail tests, delete assertions, inject `# noqa`, or lower coverage floors.
4. **Zero Confidential Leakage**: Never commit secrets, workstation user paths, or internal organization identifiers (`neo-devops privacy-scan` must return `0`).

## 4. Verification Commands
```bash
python -m ruff check neoagent tests
python -m pytest tests -q
python -m neoagent.cli.devops_cli privacy-scan
python -m neoagent.cli.devops_cli harness-audit
```

## 5. Documentation Map
- Full index: [`docs/AI-Map.md`](docs/AI-Map.md)
