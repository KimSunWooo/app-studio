# Remaining WEB feature contract — additive v1.1

This continues the user's authorized WEB milestones after core A–E fixture verification.
Existing endpoint shapes and default behavior remain compatible. All additions use the
same auth/Origin/path/approval policy. No real external GitHub/production/Docker action
is authorized by writing this contract. Unknown external validation remains NOT TESTED.

## M7 separate runtime environments

Development preview and a local deployment use independent managed process slots/ports.
Deploying or rolling back never stops/replaces the development preview. Stopping Preview
never stops a deployed version. Add `POST /api/apps/{id}/deployments/{deploymentId}/stop`
(deploy permission, audit; stops only this owned local deployment process).
Deployment GET includes `runtime_status`, `healthy` (current observation),
`last_known_healthy`, `health_checked_at`, `url`, `pid` when owned and verified.
On restart owned-in-memory processes are gone; persisted records become interrupted,
never healthy based only on old observations. All process kinds share port reservations.

## M6 test categories / build profiles

Settings add `test_profiles: Record<unit|integration|e2e|regression|static,string[]>`,
`required_test_profiles: string[]` and `docker_build_command:string[]`, defaults empty.
Existing `test_command` remains the default test profile. JobInput adds `profile?:string`.
For `kind:test`, omitted profile uses test_command; specified profile must be configured.
For `kind:build`, omitted profile uses build_command; `profile:docker` uses configured
docker_build_command and is labeled Docker / NOT TESTED until actual Docker succeeds.
Deploy prerequisites require each configured required test profile at the exact source
and execution config, plus a successful ordinary build and attested independent review.
`GET /api/apps/{id}/tests/compare?left={jobId}&right={jobId}` validates same-project test
jobs and returns exit/status/duration/command/output differences; no invented pass counts.

## M8 project role settings / retry / measured use

Settings add `agent_overrides: Record<role,{model?:string|null,reasoning?:string|null,
fallback_model?:string|null}>`, default `{}`. Any change needs confirm_permissions:true.
These are explicit operator choices for this project only. No global TOML/router writes.
Only real known roles may be configured. Clearing returns to declaration/inherited CLI.
`GET /api/apps/{id}/agents` includes effective settings and `model_source`/role source.
Model names are bounded validated argv strings, never shell text. Reasoning enum is
minimal/low/medium/high/xhigh. Reviewer remains read-only under all settings and retries.
Fallback is never automatic: JobInput adds `retry_of?:jobId`, `use_fallback?:boolean`.
Retry must refer to same-project completed failure, preserve original role/kind/prompt,
and be explicitly requested. Fallback requires a configured fallback_model. Record each
attempt and actual observed usage; do not change model silently or call a second provider
without the operator choosing fallback. Max 2 retry descendants for the same root job.

Each AI phase records its own usage and role. Aggregate only actual reported fields,
keep `usage_complete`/source, do not overwrite prior phase token counts. Usage endpoint
adds per-agent observed totals and retry runs/fraction with defined denominator.
No invented costs or Codex subscription-to-API billing conversion.

## M8 measured resources

Keep global CPU/RAM fields. Add optional actual `gpus` samples via bounded nvidia-smi
when installed/working, otherwise null + unavailable reason. No GPU attribution guesses.
Track managed job/terminal/development/deployment descendants with measured RSS, child
count and CPU delta/time (do not repeatedly reset psutil cpu_percent to produce fake 0).
Bound and persist resource history under each app ID; usage includes current samples,
peak RSS and history/observed timestamps, null when not sampled. Resource limits still
apply separately to each managed process kind. Retain bounded history only.

## M1/M6 Git read integration

`GET /api/apps/{id}/git/branches` → real local/remote tracking branch array.
`GET /api/github/branches?url=...` → bounded real ls-remote heads, strict credential-free
GitHub HTTPS URL, no clone or settings changes. Network/auth failure returns explicit
error and no fake branches.
`GET /api/apps/{id}/git/pulls` → `{available,items,error}` from installed authenticated
GitHub CLI for the project's actual credential-free remote, bounded JSON fields only.
PR creation/merge are outside this additive read contract and must not appear functional
without exact action approval and actual adapter implementation.

## M5 image metadata / Spring adapters

Full uploaded-image decoding must verify allowed raster format, dimensions and pixel/
byte limits, strip metadata and save a normalized image; signature-only acceptance is
partial. Cached images and last-good preservation remain. Separate development and
production custom images via `?environment=development|production` on GET/upload. A
settings `thumbnail_environment` selects the gallery environment; production capture
requires an actual approved/safe target adapter and is not faked by dev capture.
Analyze Spring Maven/Gradle markers and suggest explicit loopback/port-placeholder
argv adapters; discovered commands are never executed during registration.

## UI additions

Tests: profile selector/configuration, actual two-run comparison. Settings: command
profiles and scoped role overrides with explicit before/after confirmation. Agents:
effective model source, fallback choice and explicit retry action. Usage: per-agent
token ledger, real process/GPU/history measurements with timestamps/unknown states.
Deploy: independent local runtime and stop action, live vs historical health. Git:
actual branches and PR read view; registration: explicit remote branch lookup.

Persistent PTY reattachment, external pipelines, remote production screenshot and rich
file snapshot restore remain individually tracked; do not report them complete here.
