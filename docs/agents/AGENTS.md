# Docs/Agents — Agent Context Layer

> generated_by: init-deep
> generated_at: 2026-05-11

## Overview

Agent-facing documentation for this meta project.

## Files

| File | Purpose |
|------|---------|
| `domain.md` | Multi-context layout for this project |
| `harness-principles.md` | AI-first / contract-first principles (source of truth for outputs) |
| `issue-tracker.md` | Issue tracker configuration |
| `triage-labels.md` | Matt Pocock triage label vocabulary |

## Key Principles (from harness-principles.md)

- **AI-first**: Stage outputs primarily for next AI agent, human reading is secondary
- **Contract-first**: Stage output = structured JSON/YAML contract, not Markdown narrative
- **Minimal handoff**: Only fields the next stage must consume go in main output
- **Structured source of truth**: If natural language conflicts with structured output, structured wins
- **Machine-parseable**: JSON preferred, YAML must pass parse validation
- **Evidence-linked decisions**: Every decision must cite `evidence_refs`
- **Side-effect separation**: Local report vs external (Gitea/state/OpenCode) side effects

## Notes

- These files define how agents should behave, not implementation details
- `harness-principles.md` is the most critical — referenced by AGENTS.md Entry Rule
