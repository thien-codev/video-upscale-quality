# Agent workflow

Agents live in `.claude/agents/`. This is the flow from idea to delivery.

1. **Propose.** `product-owner` writes feature proposals. Thien reviews. Nothing proceeds without approval.
2. **Ticket.** After approval, `product-owner` creates GitHub issues (format below). Thien scans the list.
3. **Implement.** Developer agents pick issues by owner: `backend-engineer`, `frontend-engineer`, `mobile-engineer`, `devops-agent`. One PR into `feat/claude-implement` may cover several related issues; it lists every issue it closes.
4. **Code review.** `code-reviewer` reviews every PR.
5. **Security review.** `security-reviewer` also reviews any PR touching auth, billing, rate limits, uploads, downloads, file access, admin endpoints or dependencies.
6. **QA.** `qa-evidence-agent` runs each issue's acceptance checks and attaches proof (test logs, ffprobe, before/after quality scores, screenshots, GIF where they apply).
7. **Merge.** When review, security (if needed) and QA all pass, the PR merges into `feat/claude-implement`. Issues close only after the merge.
8. **Document.** `product-docs-writer` updates the user guide, API docs and pricing copy, then writes a delivery summary for Thien: what shipped, what is unverified, what needs keys or hardware.
9. **Release.** The merge from `feat/claude-implement` into `main` is Thien's decision and needs the per-issue evidence.

## Failure loop
If code review, security review or QA rejects a PR, it goes back to the developer agent with a numbered fix list. After two rounds that still fail, stop and ask Thien. Never skip or disable a test to pass.

## Ticket format
- Goal: one or two sentences.
- Acceptance checks: commands or steps that show pass or fail.
- Owner agent.
- Dependencies and needs (keys, hardware).
- Out of scope.
