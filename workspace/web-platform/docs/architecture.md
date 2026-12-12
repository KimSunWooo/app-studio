# WEB-M0 architecture and implementation contract

## Evidence and authorization

The 2026-12-13 user request explicitly authorizes this local web platform, backend,
the specified visual design, implementation and isolated verification through WEB-M9.
This infrastructure extension is not a new market-research app selection. No market
or business evidence is fabricated to advance the legacy app-commercialization gates.
`scripts/studio.py status web-platform` remains the state inspection command; its
research→growth gates remain unchanged. `project.json.web_milestone` tracks WEB work.

Repository has no commits (`master` unborn), no ROADMAP, and all existing files are
untracked at baseline. Existing code: `scripts/studio.py` status/gates, nine role TOMLs,
templates and prompts. No existing persistent execution engine/queue is present.
`setup-routing.sh` is a manual router setup utility, not an orchestrator; never run it
as part of this implementation. User-global router/Codex settings remain untouched.

## Components

Next.js App Router + React + TypeScript + Tailwind frontend in `frontend/` communicates
with one FastAPI process in `backend/` through same-origin `/api` rewrites. Backend
binds 127.0.0.1:8765; frontend binds 127.0.0.1:3000. SQLite WAL stores registrations,
settings, durable jobs, events, audit and deployment records under ignored `data/`.
Processes belong to the backend, not HTTP requests or browser tabs. No MSA or paid API.

The backend reads the existing role TOMLs and invokes the installed `codex exec --json`
with role instructions and a project working directory. Model, reasoning and provider
flags are omitted by default: existing routing is inherited. CLI capabilities are
verified with installed `codex-cli 0.177.3 --help`. No shell interpolation for argv
commands; no bypass/trust flags. A successful process exit alone is not independent QA.

Project root paths are registered in SQLite; external projects stay in place. File
access checks canonical containment, rejects symlinks and sensitive paths, and uses
ETags for optimistic writes. Execution permissions default off for registrations.
One mutating task/terminal per project; different project queues remain independent.
On backend restart stale jobs become interrupted; stale PIDs are never blindly killed.
Ports are reserved and checked before launch. Only managed child processes may stop.

## Security boundary

Single local operator; random file-backed login secret, expiring HttpOnly SameSite cookie,
strict loopback Host and allowed Origin checks, no wildcard CORS. API and WebSocket
authenticate server side. Cookies/tokens never appear in URLs or frontend bundles.
Execution permissions, audit records, process groups, wall-clock limits, bounded output,
secret masking, sandbox policy and explicit destructive-action approvals are required.
Trusted local execution is not a multi-tenant sandbox. Browser-visible filesystem APIs
must remain contained even when authenticated. Production/remote deployment is opt-in
and cannot be performed during platform implementation.

## Dependency evidence

Python 3.12.3 and Node 24.22.3 installed. Next.js 16.5.1, React 19.3.1,
Playwright 1.66.0 resolved from the registry on this session. Dependencies are pinned
and locked locally; no paid service. FastAPI 0.168.0, uvicorn 0.56.0, SQLite stdlib.

Official references consulted 2026-12-13:
- https://nextjs.org/docs/app/getting-started/installation
- https://fastapi.tiangolo.com/advanced/events/
- https://learn.chatgpt.com/docs/non-interactive-mode
- https://learn.chatgpt.com/docs/developer-commands

Installed CLI help is authoritative for invocation flags. Framework documentation and
registry versions are verified instead of assuming older CLI flags or framework APIs.

The frontend uses the official Next.js Webpack compiler because the initial Turbopack
CSS transform was blocked by process/port permissions in this environment. This keeps
the same Next.js application and API contract. Python transitive versions are recorded
in `requirements.lock`; npm versions in `frontend/package-lock.json`.

Platform source and runtime data are workspace-scoped. The existing Codex CLI retains
its own normal authentication/session runtime storage; global model/router configuration
is not edited. Project-ID checks prevent selecting another project's stored CLI session
through this web API. CLI authentication/session storage is not a new tenant boundary.

Thumbnail request routing must cover HTTP, WebSocket and service workers. The explicit
WebSocket route and service-worker block follow the installed Playwright API:
https://playwright.dev/python/docs/api/class-browsercontext#browser-context-route-web-socket

## Verification and completion

Use real isolated local Git repositories, executable test/dev/build commands, SQLite
restart checks, Playwright against actual web/API servers, and an actual Codex attempt.
Network/auth/sandbox failures are BLOCKED and cannot be replaced with mock success.
Each WEB milestone lists implemented, partial, missing, PASS/FAIL/BLOCKED/NOT TESTED.
The independent QA role owns the review report and cannot modify implementation.
