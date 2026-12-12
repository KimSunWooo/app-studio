# App Studio Web ROADMAP

Existing CLI commercialization stages remain unchanged. WEB milestones are a separate
infrastructure delivery track authorized by the user on 2026-12-13.

| Milestone | Scope | Implementation | Verification / independent review |
| --- | --- | --- | --- |
| WEB-M0 | Repository inventory, PRD, UX, architecture, API/security contracts | Implemented | PASS: direct inventory/CLI and independent review |
| WEB-M1 | Gallery, local/new/GitHub registration, source-preserving analysis | Implemented local/public-GitHub flow; complete legacy gate UI partial | PASS actual browser registration/gallery and public branch/clone/PR read |
| WEB-M2 | Project workspace, SQLite persistence, permissions and isolation | Core implemented | PASS actual multi-project/restart and independent API boundaries; forced power-loss NOT TESTED |
| WEB-M3 | Actual existing Codex CLI and role integration, durable queue | Implemented inherited execution/scoped settings/retry | PASS actual edit/test/readonly review/resume/disconnect/full multi-phase orchestration; alternate fallback provider NOT TESTED |
| WEB-M4 | Streams, code editor, terminal, conflict control | Implemented current session lifecycle | PASS actual local Monaco save/ETag/PTY/SSE/history; PTY reattachment missing |
| WEB-M5 | Managed preview lifecycle, ports, real thumbnails | Development/env custom images/normalization implemented | PASS actual two servers/capture/ports/restart/full raster decode; remote production capture missing |
| WEB-M6 | Git, configured tests, independent review evidence | Profiles/compare/branches/PR reads implemented; Git scope corrected for supported standalone repositories | PASS actual commands/reviewer/public reads; ancestor Git boundary reproduction blocked; remote writes NOT TESTED |
| WEB-M7 | Build, isolated local deployment, approvals and rollback | Local static and independent development runtime implemented; external adapters missing | PASS final v2 two versions/HTTP rollback/dev independence and actual FROM-scratch Docker build; remote deployment NOT TESTED |
| WEB-M8 | Actual usage/resource metrics, unknown-cost handling | Phase/agent usage and measured process resources implemented | PASS actual phase aggregation/CPU-RSS/profile/model UI; hardware GPU/alternate provider not established; costs unavailable |
| WEB-M9 | Security review, real integration/browser tests, docs | Two automatic loops plus user-authorized Git correction implemented; final agent reporting limited | PASS developer/PM70 tests, type/build, core/additional and Git-boundary browser flows; completed independent Git artifacts retained; provider final-report step BLOCKED and full scope incomplete |

No milestone is reported fully complete solely because its UI exists. Each final row
must link concrete test evidence and independent QA before receiving completion status.
Known unavailable functionality stays partial/BLOCKED rather than silently removed.

Source evidence: `docs/m0-inventory.md`, `docs/prd.md`, `docs/design.md`,
`docs/architecture.md`, `docs/api-contract.md`, `docs/security.md`,
`docs/integration.md`, `docs/qa.md`, `docs/api-additions.md`.

## Recovery

Read `project.json`, `STATE.md`, this file and `docs/qa.md` (when available), then inspect
Git status. All platform files live in this workspace. No original repository files,
router configuration or external application sources have been changed by the PM.
