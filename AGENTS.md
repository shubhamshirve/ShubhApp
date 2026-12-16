# Agent Instructions — E-Bill Platform

## Token & Context Efficiency
1. **Graph First (when `code-review-graph` MCP is loaded):** Use `semantic_search_nodes`, `query_graph`, `get_impact_radius`, or `get_review_context` before file reads.
2. **Targeted Fallback:** Locate symbols with `Select-String`/`rg -n` and read `<=120`-line ranges; never scan or read inside `backend/venv/`, `node_modules/`, `backups/`, or `uploads/`.
3. **Parallelism:** Batch independent searches, reads, and edits together; avoid re-reading unchanged lines.
4. **Module Shortcuts:** Edit domain modules directly instead of large facades:
   - Operator backend: `backend/routers/operator_modules/*`
   - Admin backend: `backend/routers/admin_modules/*`
   - Split frontend: `frontend/src/components/admin/settings/*`, `frontend/src/components/operator/invoices/*`
   - Code Map & open backlog: `memory/PENDING_TASKS.md`
   - Verification & Test Cleanup: run tests via `backend/venv/Scripts/pytest.exe` + `@babel/parser` for JSX; once a test passes, **remove the passed test file/code from `backend/tests/` and log it in `memory/passed_tests.md` with date (`YYYY-MM-DD`) and short description**.

## Pre-Push & Version Control Checklist (MANDATORY)
1. Update `memory/PENDING_TASKS.md`, `memory/CHANGELOG.md`, `memory/agent-handoff.md`, `memory/ROADMAP.md`, and `README.md` before any `git push`.
2. **Do NOT ask about pending tasks on every push.** Check `**Last Weekly Reminder:**` in `memory/PENDING_TASKS.md`; only include a brief non-blocking reminder of open Critical/High items if `>= 7` days have elapsed since that date (and update `**Last Weekly Reminder:**` to today when reminded).
