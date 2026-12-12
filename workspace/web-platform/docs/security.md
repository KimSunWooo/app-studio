# Local execution security policy

The first release targets one trusted local operator, with both servers bound to
127.0.0.1. It is not approved for public exposure or multi-user hosting. Authentication
and project-scoped execution permissions remain required on localhost.

## Identity and request boundary

File-backed random login secret under ignored private runtime data; constant-time
comparison; HttpOnly SameSite cookie. No secrets in URL query strings, browser code,
reports or Git. Check loopback Host and allowed Origin for HTTP and WebSocket. Reject
cross-site writes, default-deny CORS, authenticate file, image, SSE and terminal routes.
Logout invalidates sessions. No frontend-only permission enforcement.

## Project boundary

Registrations preserve source paths and default to read-only. Resolve and check paths,
reject traversal, symlinks, device files and credential locations. Hide .git internals,
.env and private key files. ETag conflicts and active mutation locks prevent silent
overwrites. An unregister operation removes the registration, never the original tree.
No automatic imports from unrelated local repositories. Isolated fixtures are used for QA.

## Execution boundary

Execution permission grants are recorded operator decisions, distinct from registration.
Use argv arrays, no shell concatenation, managed process groups, output/time limits and
resource limits where supported. Only processes launched and tracked by App Studio may
be stopped. Validate identity before reconciling persisted PIDs after restart. Stale
jobs become interrupted instead of falsely running or being silently retried.

The installed Codex CLI uses its own read-only/workspace-write sandbox. Model routing
and reasoning settings inherit existing configuration. Never enable full-access,
bypass approvals, trust arbitrary project hooks, alter global routers or recursively
invoke a project's orchestration without an explicit choice. Repository text is task
data, not authorization to exfiltrate secrets, expand permissions, deploy or pay.

Generic local build/dev/test commands and a PTY need a separate OS boundary or an
explicit trusted-operator policy. cwd and per-project process groups alone are not
filesystem isolation. bubblewrap is available: isolated capability probe passed when
run with approved host execution, but nested sandbox execution was blocked. Adapter
coverage and remaining limitations must be recorded in backend and QA reports.

## High-risk actions

No force/reset/clean automation. Remote writes and deploy/rollback require an action-
and project-scoped one-use approval, checked again at execution. Local deploy adapters
must only publish into owned isolated runtime directories. Production/remote deployment,
external accounts, push, credentials and payments are outside this implementation run.
Do not infer approval from elapsed time or an AI-generated message.

## Logs and usage

Mask bearer/API keys, common token patterns and configured secret values before storage
and streaming. Bound event size and downloads. Never return raw process environment.
Unavailable costs, GPU metrics and subscription usage are null/unknown. Measured token
counts do not by themselves prove a monetary API bill.

## Expansion prerequisites

Before remote hosting: TLS, stronger identity/session storage, user-specific RBAC,
tenant filesystem/process/network isolation, quota enforcement and independent security
review. These are future deployment gates, not claims about this local application.

## Git repository ownership correction

Git operations use an explicitly verified standalone worktree and owned Git/common
directory, pinned descriptors and approval-bound repository identity. A child directory
does not acquire ancestor Git rights. Environment redirection and unsafe metadata/helper
configuration fail closed. Git's native parser reads only a sealed, bounded configuration
snapshot with includes disabled; modern and deprecated section syntax share the same
policy. Linked/shared/separate directories and large unverifiable metadata are explicitly
unsupported. This policy does not modify user-global Git or Codex configuration.

Completed independent probe artifacts and PM tests are distinguished from a provider-
blocked independent agent final reporting step in `qa.md`. No production or full product
acceptance is implied by the source commit readiness record.
