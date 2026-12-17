# Backend implementation and developer verification

Owner: backend_developer. Scope: `backend/`, `tests/test_backend.py`,
`requirements.txt`, this document. No router, global configuration, external source,
root CLI, role TOML, `STATE.md` or `project.json` was modified by this developer.
This report is developer evidence, not independent QA or a release approval.

## Run and authentication

From `workspace/web-platform`:

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

One worker only. `STUDIO_DATA_DIR` selects the private data directory (default `data/`).
`STUDIO_BACKEND_PORT` defaults to `8765`, `STUDIO_FRONTEND_ORIGIN` to
`http://127.0.0.1:3000`; the platform launcher supplies these. SQLite and auth files
are created privately. Operator reads `data/admin-token` locally and enters it in
the login UI; the backend never prints the token. Do not commit/copy that file.
Every modifying HTTP request, including login, requires a trusted `Origin` header.
Authentication uses an opaque expiring HttpOnly SameSite=Strict cookie; SQLite stores
only session hashes, logout revokes it. Host and Origin checks reject public hosts
and cross-origin requests; no wildcard CORS. WebSocket performs its own checks.

API contract: `docs/api-contract.md`. Authenticated machine-readable runtime spec:
`GET /api/openapi.json`. Public `/docs`, `/redoc`, `/openapi.json` are disabled.
Only `/health` and the Origin-checked login endpoint are unauthenticated.
No frontend mock service or fabricated completion data exists in the backend.

## Implemented backend paths

| Area | Actual behavior |
| --- | --- |
| Registry | SQLite registrations, real source analysis, unique/nonoverlapping canonical roots, favorite/archive/unregister; source is never deleted by unregister. App card values derive from real jobs, Git and roadmap checkboxes. Unknown progress/cost/model remains null. |
| New project | Owned directory, actual Git init, requirements, policy and unchecked roadmap. It is a draft; no planning/implementation approval or agent execution is fabricated. |
| GitHub | Credential-free HTTPS GitHub clone with timeout, hooks/submodules/file protocol disabled; CLI auth-status result only, token/output hidden. No clone/remote mutation was performed by this developer. |
| Workspace | Per-ID data, overview with actual documents/commits/next tasks, project-scoped `/agents` metadata matches actual role precedence, real legacy `scripts/studio.py status` for its managed roots. SQLite WAL preserves apps/jobs/events/settings/approvals/deployments. |
| Jobs | Two global jobs, per-project serialization, queue cap 20; browser lifetime independent. Cancel and timeout terminate managed process groups and observed descendants. Restart marks stale queued/running jobs interrupted and historical active deployments interrupted/healthy=false; never signals an unverified PID. |
| Codex | Installed CLI subprocess, JSONL events, actual role instructions, explicit registered cwd, sandbox `workspace-write` or review `read-only`, model/provider inherited by default. An existing selected role's declared model/reasoning is preserved. Resume accepts only a completed session recorded for this project. No trust/bypass/global configuration writes. Legacy manifests outside build reject ordinary implementation jobs. |
| Orchestration | Explicit sequential planning-analysis → implementation → configured real test → independent read-only reviewer. Project-local orchestration requires opt-in; no recursive delegation. Review process exit zero yields NEEDS_REVIEW, never automatic PASS. Findings require explicit human attestation bound to unchanged source during the review phase; preceding implementation changes are expected and permitted. `qa_reviewer` always receives a read-only CLI sandbox regardless of job kind or project TOML override. |
| Editor | No-follow openat walk checks every root and relative component; traversal, symlinks, hard links, secret/private names and special files rejected. Existing text files only; ETag conflict and queued/running AI lock prevent overwrite. Save history stores hashes/metadata. Bounded search and file tree. |
| Changes | Before/after safe per-file hashes identify actual job changes independently of existing dirty files. Job diff compares its baseline; `observed_dirty_files` and `observed_git_diff` separately preserve full observed Git evidence. Snapshot truncation is explicit. |
| Terminal | Authenticated/Origin-checked project PTY with input/resize, execution+terminal permissions, timeout/resource checks, process cleanup. Raw terminal output is streamed but never retained in durable logs (byte counts only) to avoid split-secret persistence. |
| Preview | Configured argv with explicit `{port}`/`{host}`, known npm Next/Vite, uvicorn and http.server adapters, loopback health, managed-only start/stop/restart, concurrent startup reservations and port conflict rejection. No pre-existing service is stopped. |
| Images | Actual Python Playwright capture of a healthy managed loopback preview, HTTP interception limited to that preview, **all WebSocket connections blocked before page creation**, Service Workers blocked, best-effort automatic/manual capture, private caching/default type SVG, custom PNG/JPEG/WebP signatures, last-good preservation. Capture failure is isolated from gallery success. |
| Git | Actual status/branch/log/remotes/diff/conflicts; gated branch/switch/commit/pull/push without force/reset/clean. Dirty-tree switch/pull rejected. Commit uses already-staged files and never stages secrets implicitly. |
| Tests/build | Real configured argv only, actual exit code/output/duration; no ad-hoc command override. Output cap 4 MiB per job; persisted tail 200KB. Secret values/patterns redacted. |
| Local deployment | Static `index.html` artifact snapshot only. Exact-source test/build/reviewer PASS attestation, unchanged execution config and artifact fingerprint required. One-use operator approval. Bound artifact copy, dedicated loopback server/health, actual snapshot history and rollback. `/usr/bin/python3` avoids exposing platform virtualenv through sandbox. |
| Usage | Real reported Codex token fields when present, measured elapsed time, actual counts/failure fraction, global OS CPU/RAM sample. Unknown API cost is null and never inferred from subscription. |
| Audit | Auth/settings/files/jobs/terminal/Git/deployment/approval events, exact approval parameters/project/source/branch, single consumption. Write-only environment values stored only in 0600 SQLite under 0700 data, excluded from responses/logs. |

Permission increases, trusted-host execution and network grants require
`PATCH {settings:..., confirm_permissions:true}`. Approvals bind `parameters`:
branch/checkout `{branch}`, commit `{message}`, rollback `{deployment_id}`, other
actions `{}`. Approve with `{confirmed:true}`, then pass `approval_id` to the action.

Completed read-only review jobs can be attested with
`POST /api/apps/{id}/jobs/{jobId}/verification` and
`{status:"PASS"|"FAIL",evidence:"review evidence reference/reason",confirmed:true}`.
The source must match the entire review interval. This records operator evidence;
the backend does not judge textual AI findings as PASS automatically.

## Isolation and limits

Default configured-command/terminal execution uses bubblewrap: host filesystem
read-only, HOME/root/run/tmp hidden, project alone writable, network namespace off
unless explicitly allowed; preview shares network to expose its loopback port.
The installed Node executable directory may be exposed read-only for npm tooling.
Codex uses its own built-in sandbox and existing authentication/model routing.
The backend deliberately has no unrestricted model-generated shell execution path.

Bubblewrap failure/missing binary produces BLOCKED job evidence. An operator can
explicitly opt into `isolation:"trusted"`; that is host-user execution with cwd,
permissions, audit and resource limits, **not** a filesystem sandbox. This is a
single local operator tool, not a multi-tenant isolation guarantee. Sandbox preview
shares host networking; future hostile-project or remote use requires stronger
container/network boundaries. A terminal can display project secrets by explicit
operator command; durable logs retain only terminal byte-count metadata.

Wall-clock settings, CPU-independent RSS/process-count monitoring, disabled core
dumps, FD limit, bounded request bodies (including chunked), regular-file/output
limits and child cleanup are implemented. No cgroup CPU quota or disk quota is
claimed. Data environment storage is permission-protected, not encrypted at rest.

## Developer verification

Executed 2026-12-13 KST from `workspace/web-platform`:

| Result | Command / observation |
| --- | --- |
| PASS | `.venv/bin/python -m compileall -q backend` — exit 0. Imported FastAPI app with 46 routes before later additive verification/history/audit endpoints. |
| BLOCKED | Initial sandbox `pytest` attempts stalled in TestClient thread event-loop setup; faulthandler located the wait in `TestClient.__enter__`. Both attempts stopped (130), no success claimed. |
| PASS | Approved host execution `timeout 90s .venv/bin/python -m pytest tests/test_backend.py -q` — initial 18 passed; after independent-QA rework loop 1, final exit 0, **26 passed in 4.75s**. Integration commands are explicitly configured trusted-host fixture executions; they do not prove bubblewrap itself. |
| FAIL → corrected | One intermediate added test had its second WebSocket assertion appended into the wrong test, yielding NameError (16 pass/1 fail). Assertion moved and full suite rerun successfully. No production behavior was weakened. |
| PASS | Tests cover auth/login/logout/Origin/Host, real Git/roadmap/source preservation, duplicate/nested roots, path traversal/symlink/hardlink/private names, ETag and task locks, permission acknowledgement, write-only env/redaction, real command exit 7, timeout 124/cancel, per-project histories/session rejection, real HTTP preview/health/port/start/stop/restart, exact one-use Git approval, deployment prerequisites/remote refusal, new draft/unregister, SQLite restart/stale interruption, default images, denied WebSockets, Codex argv inheritance, and job changes excluding pre-existing Git dirt. |

The suite uses real temporary directories, actual Git, Python commands and HTTP
servers. One orchestration state-machine regression test replaces only Codex execution
at the subprocess boundary to verify review-phase attestation after implementation;
it is explicitly a test double and **not** evidence of successful model/independent
review/deployment execution. Parent PM separately runs actual A–E and browser
checks; their results belong in the integration report, not invented here.
Starlette emits one deprecation warning recommending httpx2 for TestClient; current
pinned httpx 0.29.0 test transport remains functional. No test skip hides that warning.

## Explicit partial / missing / unverified requirements

| Requirement | Status and next work |
| --- | --- |
| Full WEB-M0..M9 milestone acceptance | NOT TESTED by this developer; requires PM evidence and independent QA. This document does not declare all milestones complete. |
| Actual Codex edit/review, browser scenarios, bubblewrap host execution | Parent PM verifying separately; see integration/QA evidence. CLI argv unit verification alone is not engine validation. |
| Github branch discovery/selection UI, PR management and real remote auth/clone/push/pull | Partial backend clone/auth adapter; repository branch discovery/PR management missing; remote operations NOT TESTED. |
| Existing CLI design/implementation human gate UI | Legacy CLI preserved/read and ordinary non-build implementation guarded. Full web commercialization-gate workflow is missing; new project remains draft. |
| Role model/reasoning/fallback configuration API | Existing declarations displayed/preserved; no editable model/fallback settings API, no invented fallback execution or router reconfiguration. |
| Long-lived/reconnectable terminal sessions | Current PTY is tied to its authenticated WebSocket; disconnect cleans it up. Persisted terminal reattachment is missing. Job/session persistence is separate and implemented. |
| Image validation/production environment | Upload verifies size/type/signature, not complete image decoding; production screenshot adapter and environment-separated gallery selection missing. Development and last-good capture implemented. |
| Test categories/comparison | One configured test argv plus history; dedicated unit/integration/E2E/static command profiles and rich historical comparison missing. |
| Spring Boot adapter | Generic explicit argv placeholders available; Spring-specific adapter/auto-port discovery unimplemented. |
| Docker build and deployment pipeline adapters | Generic configured build can invoke approved argv, but dedicated Docker image lifecycle is unimplemented/NOT TESTED. Only local static-artifact deployment; Development/Staging/Production/existing remote pipeline adapters missing and explicitly rejected. |
| GPU/VRAM and per-project resource samples | Unavailable/null; only global measured CPU/RAM and process resource enforcement. Per-project historical CPU/RAM, GPU/VRAM metrics missing. |
| API billing/retry fraction | No authoritative billing source; cost and retry_rate null. Per-agent observed usage is recorded per job but there is no cost estimator or inferred subscription price. |
| Remote/multi-user security | Out of local authorization scope; no tenant identity/RBAC/TLS/container/cgroup quota claims. Requires independent security review before exposure. |

Next: PM reloads backend for the final hash-diff/approval/interpreter fixes, finishes
actual isolated A–E evidence and browser checks, then independent qa_reviewer reviews
without implementation edits. Findings return through the bounded rework policy.

## Independent QA rework loop 1

Independent reviewer found real defects; these were not accepted as completed/security
PASS before correction. Developer changed only the assigned backend/tests/report.

| Finding | Correction and meaningful regression evidence |
| --- | --- |
| HIGH FIFO source fingerprint could hang event loop | Replaced every fingerprint/snapshot/artifact tree path with shared fd-based `bounded_tree` and `read_bytes`. Uses root-to-leaf O_NOFOLLOW, O_NONBLOCK, regular-file/nlink checks before reading, stable pre/post fstat, 20MiB/file, 100MiB total, 10,000 files/directories, 20,000 entries, five-second traversal deadline. No raw source `Path.open` or weaker second-pass copy remains. Tree inability returns None/incomplete, jobs become BLOCKED before command, approvals/verification/deploy reject. Hash/snapshot/copy work runs off the event loop. A separate subprocess test has a three-second external timeout, FIFO in source/artifact, and asserts all three routines return unverifiable without hanging. API verifies blocked command and healthy server. |
| Boundary/size extensions of fingerprint defect | Tests exercise symlink, hard link, sparse >20MiB file, total-byte budget, and replacement of an ancestor with a symlink. All fail closed. Artifact copies use the same bounded reader and digest must match the verified build. Ordinary regular-file digest algorithm remains compatible with previous records. |
| MEDIUM qa_reviewer requested as kind=ai got write sandbox | Role identity forces read-only at both phase dispatch and CLI argv construction, even when project TOML replaces its instructions. Test includes an untrusted same-name project-role override and verifies read-only policy and actual project-scoped metadata. |
| MEDIUM orchestrate attestation rejected its own implementation changes | Per-review-phase start/end fingerprints now bind attestation; test phase records its own source interval too. Earlier expected implementation changes do not invalidate independent review; a later source mutation still returns 409. Test double is confined to unit boundary, not model acceptance claims. |
| HIGH username-only PAT remote URL leaked | Redaction removes all URL userinfo, including username-only/synthetic PAT and username:password forms. Actual temporary Git remote flows through `/git`, `/analysis`, `/overview` tests without the sentinel appearing. |
| HIGH screenshot page could open a cross-port WebSocket despite HTTP route | Context now installs `route_web_socket('**/*', block_websocket)` before page creation. Every screenshot WebSocket is closed with policy code 1008; capture does not require HMR. Service Workers were already blocked. Parent independent reviewer reruns actual listener probe; developer does not substitute a mock capture result. |
| MEDIUM deployment remained active/healthy after restart | Backend startup reconciles historical deployment records to interrupted/stopped/healthy=false and retains last_known_healthy separately. Superseded records also no longer claim current health. Interrupted snapshots remain available for explicit approved rollback. Restart regression proves persisted history is retained without false liveness. |

Developer final loop-1 checks: `compileall` exit 0; backend suite 26 PASS, exit 0,
one disclosed dependency deprecation warning. Independent recheck and actual thumbnail
WebSocket listener probe remain PM/qa_reviewer evidence. This is fix loop 1 of at most 2.

## Additional WEB implementation batch (after core QA)

The sections above record the earlier core implementation and first QA rework history.
This additive batch implements the remaining contract in `docs/api-additions.md`;
the current status below supersedes earlier entries that called these features missing.
It does not claim all WEB milestones, remote integration or release readiness complete.

| Addition | Actual implementation and developer evidence |
| --- | --- |
| Independent development/deployment runtimes | Separate managed process dictionaries/slots, shared port reservation, separate child cleanup/reader/RSS monitor. Deploy/rollback never stop development; Preview stop never stops deployment. GET deployments reports current `runtime_status/healthy/pid/health_checked_at` separately from `last_known_healthy`. Dedicated permission-checked `/deployments/{id}/stop`. Test uses real simultaneously reachable development and deployment HTTP servers, stops either, verifies the other remains reachable, rolls back a real snapshot while development PID remains unchanged. Only Codex review is doubled at the unit boundary; PM's independent actual workflow evidence is separate. |
| Test categories and comparison | Configured argv profiles unit/integration/e2e/regression/static, required profile validation, actual per-job `profile`/command, two-run comparison with real status/exit/duration/output/diff. Required profile evidence binds to source and execution configuration. Existing default `test_command` and ordinary build remain compatible. Orchestration runs required profiles sequentially when configured. Docker has a separate configured argv build profile; no actual Docker daemon/image was invoked or verified in this batch. |
| Project role configuration | SQLite `settings.agent_overrides` affects only the registered project, explicit before/after acknowledgement required, known roles/bounded safe model identifiers/reasoning enum. Agents endpoint includes effective model/reasoning/fallback, declared fields, role source and model_source. Global TOML/router/config untouched. Clear/null restores declared/inherited settings. All reviewer paths remain read-only. |
| Explicit retries and fallback | Same-project completed failure required, original role/kind/prompt/profile preserved, max two descendants per root, explicit fallback selection requires a configured fallback for each selected AI role. No automatic provider/model fallback. Original and retry records/attempt numbers retained. Tests exercise wrong project, changed instruction, third retry rejection, requested primary/fallback CLI argv and read-only reviewer. Model calls in those tests are explicit doubles; no external model override/fallback request was made. |
| Measured usage ledger | Each AI phase keeps its actual completion-event usage reports; totals sum reports instead of overwriting preceding phases. Unknown token fields stay null/absent, `usage_complete` and source disclosed. Per-agent totals/runs/reported phases, retry count/fraction (denominator all project jobs). A real Python JSONL subprocess tests parsing/report aggregation with synthetic token fixtures, explicitly not real model-usage evidence. Cost remains null. |
| Managed resources | SQLite retains bounded 360 samples per project (API exposes latest 180), measured RSS/descendant count/CPU seconds and CPU deltas for managed jobs/PTY/development/deployment. Initial CPU percentage and process-set transition interval are null, never fake zero. Current and historical samples separate; peak is maximum retained history, not an invented all-time high. Actual CPU-bound Python test verifies positive RSS, later CPU delta, timestamps and empty current after completion. Optional bounded nvidia-smi query returns real GPU/VRAM fields or null with reason, never guessed project attribution. |
| Git read integrations | Real local/tracking branch listing. Strict credential-free GitHub HTTPS ls-remote and authenticated gh PR list adapters, bounded argv/output/time, sanitized fields. Local Git branches verified against actual temporary repository; invalid credential URL and missing remote validated without network calls. Real GitHub auth/ls-remote/PR results remain NOT TESTED; PR create/merge not implemented. |
| Spring discovery | pom.xml/build.gradle(.kts) Spring Boot markers suggest Maven/Gradle loopback/port-placeholder argv, test/build commands. Registration/analysis never execute these suggestions. Unit fixture validates Maven discovery and unchanged Git status. Actual JVM/Maven/Gradle server remains NOT TESTED. Official Spring plugin argument syntax consulted. |
| Environment-specific images | GET/upload environment development/production, gallery environment setting, last-good capture preserved. Pillow decodes actual PNG/JPEG/WebP, checks dimensions (8192 per side, 16MP), rejects animation, fully loads and normalizes a fresh metadata-free PNG. 4MiB upload and 8MiB normalized bounds. Tests verify actual decoded pixels/dimensions, removal of private PNG metadata, environment separation/gallery selection, malformed header rejection without replacing last-good image. Production automatic capture remains explicitly unsupported. |
| Existing stored app compatibility | GET and startup merge new defaults without deleting old settings; new empty execution settings do not change earlier execution fingerprint. A test removes all new fields from saved JSON and confirms GET/PATCH and fingerprint compatibility. Database migration only adds `resources` with CREATE TABLE IF NOT EXISTS. Core PM-owned registered fixtures were not modified by this developer. |

Developer validation from `workspace/web-platform`:

```bash
timeout 120s .venv/bin/python -m pytest tests -q
.venv/bin/python -m compileall -q backend
```

PASS: **34 tests, exit 0, 10.03s**, one disclosed Starlette/httpx deprecation warning;
compileall exit 0. Imported FastAPI app: 52 routes. These are developer tests, not
the next independent QA result. Fixture model/review/Docker-selection substitutes
are explicitly marked in test docstrings and cannot establish external acceptance.

Dependency review: added **Pillow==13.0.0** to project requirements, installed only in
the project venv through approved host package access after sandbox registry failure.
Installed wheel metadata reports **MIT-CMU**, not an assumed PSF license. No paid API,
account, router or global package changes. PM owns regeneration of requirements.lock.
Official references consulted:

- https://pillow.readthedocs.io/en/stable/reference/Image.html
- https://docs.spring.io/spring-boot/maven-plugin/run.html
- https://docs.spring.io/spring-boot/gradle-plugin/running.html

Remaining: persistent/reconnectable PTY, remote production capture, external deployment
pipelines and production adapters, PR create/merge, rich file snapshot restoration,
actual external GitHub/Docker/Spring/model-override/fallback validation and remote-user
security remain separate missing/BLOCKED/NOT TESTED items. New GPU adapter is optional;
availability depends on installed hardware/driver and is never inferred from CPU/RAM.
Next: PM reload and real additive scenario evidence, updated lock, then independent QA.

## Final bounded QA rework loop 2

This is the second and final automatic QA correction batch, not a third loop. The
independent reviewer reproduced a source-bound action race with **real** local Git
and a configured file-changing test command. Only the hash return was delayed to
control scheduling; no command result was mocked. Further verified problems in this
same batch concerned orchestrator profile evidence, incomplete usage and file-tree
identity. The earlier compatibility claim for v1 source/artifact digests is now
superseded by the explicit v2 trust boundary below.

| Finding | Final correction / evidence |
| --- | --- |
| HIGH source-bound approved Git/deploy operations could await hashing before claiming the project | Added one atomic event-loop project claim shared by every source-sensitive route, full backend job execution and PTY handshake. Claim precedes the first await. Git/deploy/rollback/verification/approval request+grant/stop/editor/settings/unregister are guarded. New jobs may queue, but scheduler cannot execute them while another actor owns the project. Other projects remain independent. Source-bound actions refresh approval state after hashing and consume once under the same claim. |
| Claim ownership/lifetime | Unique ownership tokens release only their own claim in finally. Removed manual nested add/discard calls that could unlock another actor. PTY acquires before WebSocket accept and releases after owned process cleanup, including accept failure. Job cancellation deliberately interrupts the owning job and lets its finally release rather than trying to acquire a conflicting claim. A rejected inner action cannot drop an outer lock. |
| MEDIUM required profiles excluded valid orchestrator test phases | Each required profile accepts either its standalone successful exact-source job or an orchestrator's successful matching `phase.profile`, source-start/source-end, exit 0 and execution config. Default-profile matching remains distinct. Real unit/integration commands inside a boundary-tested orchestrator now satisfy local deployment; stale phase identity still rejects. |
| MEDIUM missing/invalid usage became complete when combined with another phase | Shared numeric validation accepts nonnegative integer counts only, excludes bool/string/negative values, and preserves unknown fields. Completeness is evaluated for **every report in every phase**, then aggregated; another phase's complete tokens cannot fill an empty `{}`/partial report. Per-agent complete/report/total phase counts are separate. Known sums remain reported-only and cost remains unknown. |
| HIGH nested artifact exclusion removed its source ancestor | Source hashing excludes the exact normalized configured relative artifact subtree, not its first path component. `artifact_path=src/dist` excludes only `src/dist`; changing `src/main.py` changes the source identity. Generic `build` source directories are no longer silently excluded. |
| HIGH unframed path/content concatenation allowed ambiguous tree identity | Source **and** artifact identities now use explicit `v2:` versioning, a domain prefix, eight-byte path length + path, eight-byte content length + per-file SHA256. Artifact copying uses the identical framed digest. Source `a`+`bc` versus `ab`+`c`, and the same artifact rename with unchanged index.html, produce different identities. Existing no-follow/regular-file/bounds behavior remains. |

**v1 evidence is never upgraded automatically.** Historical jobs retain their actual
exit/status/output/usage and stored attestations as historical data. Read APIs mark
legacy verification `REVERIFY_REQUIRED`, preserving `historical_verification_status`
and explaining why. The App card/overview carries the same notice. Old approvals
read as invalidated with historical status retained, and consuming/approving them
returns 409. A v1 reviewer attestation or build/test record cannot authorize a new
v2 deployment. Operator must rerun tests, build and independent review for the current
source, inspect findings and request a new exact approval. No hash conversion or
historical-result relabeling produces trusted v2 evidence. Previously observed real
model/GitHub/Docker outcomes remain useful historical execution evidence but do not
override this deployment gate.

Meaningful developer regression from `workspace/web-platform`:

```bash
timeout 120s .venv/bin/python -m pytest tests -q
.venv/bin/python -m compileall -q backend
```

PASS: **40 tests, exit 0, 11.67s**, one disclosed Starlette/httpx deprecation warning;
compileall exit 0. Added tests use a delayed real fingerprint, actual Git branch and
actual source-mutating command to prove the latter remains queued until the former
finishes; conflicting Git/editor/config calls return 409 without dropping ownership.
Another project completes a real command while the first claim is held. Other new
tests cover orchestrator-profile deployment, stale profile identity, incomplete token
reports, nested source/artifact paths, ambiguous-serialization renames and explicit
legacy trust invalidation with unchanged stored history. Model boundary doubles are
explicitly limited to state-machine tests and never stand for actual review success.

The project claim coordinates operations **inside this single backend**. It does not
claim to lock out arbitrary external host editors or unrelated manually-run processes;
those still require source revalidation/operator coordination. Independent QA must
rerun its real lock-race and source-identity probes after reload. PM owns any actual
v2 test/build/review/deployment revalidation and final acceptance decisions. No third
automatic repair loop is authorized; unresolved required/high findings are blockers.

## QA-12 — user-authorized additional Git boundary correction

The independent reviewer subsequently reproduced a distinct HIGH issue: a registered
directory without its own repository let Git discover an ancestor, expose a sibling's
status and create a branch in the parent. The two automatic loops were exhausted, so
implementation stopped. The user explicitly replied **승인** to one additional
QA-12 correction and independent review. PM records that exception in project state.
This section covers only that approved Git ownership repair, not a new unrestricted
repair loop, remote write approval or whole-platform completion.

### Central ownership and execution contract

All project Git observations and actions now use `backend/git_boundary.py`:

- The registered root must own an independent `.git` directory. Openat/no-follow root
  and Git directory FDs are pinned while validating and executing. Validation asks Git
  for actual worktree top-level, absolute Git directory, common directory, inside-worktree
  and bare status, then requires the exact owned standalone topology. A directory-only
  child remains registrable and its contained files remain accessible, but Git is
  unavailable; no ancestor metadata is queried or returned.
- Linked worktrees, `.git` pointer files, separate Git dirs, shared common dirs, external
  alternate object stores and Git metadata symlinks/hardlinks/special files are explicitly
  unsupported. `.git/config`, config.worktree and HEAD use bounded regular-file reads;
  a FIFO cannot block verification. Metadata scanning has a **50,000 entry / 3 second**
  ceiling, never an unbounded object walk. Repositories over those limits and local
  clones that share hard-linked objects can be BLOCKED; the adapter does not claim
  shared-repository locking/support.
- Git executes with explicit FD-backed git-dir/work-tree and a discovery ceiling. Every
  read component uses the same opaque `git1:` ownership identity; an identity change
  makes the entire observation unavailable. The identity binds root/Git directory
  inode/device, local configuration, HEAD and resolved revision. Git approvals record
  it, revalidate it on approval/consumption and again immediately before the actual
  mutating Git subprocess. Existing Git approvals without identity require a new
  request; they are never silently promoted. Source/artifact **v2 is unchanged**.
- Every inherited/caller `GIT_*` redirect/config/index/object/common-dir variable is
  discarded, including legacy saved environment entries. Newly setting such variables
  through Settings is rejected. A safe environment supplies project discovery ceiling,
  fixed Git policy and noninteractive bounded execution. Native Codex execution first
  verifies an owned repository, then inherits only the controlled Git root and ceiling;
  no new model call or global Codex/model/router setting was needed for this correction.
- System/global Git configs are not evaluated for backend Git execution. Local include/
  includeIf/filter and external diff/merge helper configurations are rejected. Hooks,
  fsmonitor, external diff, credential helpers, GPG signing and background maintenance
  are disabled by explicit process-local policy. Only HTTPS is allowed by this Git
  adapter; private SSH/helper-dependent Git operations can fail explicitly rather than
  executing an unreviewed helper. Public HTTPS/GitHub CLI read integrations are distinct.
- To preserve normal local commits, only direct benign `user.name`/`user.email` values
  from the default trusted global files are safely read as text, without evaluating
  their includes/helpers; project-local direct identity takes precedence. No global
  file is changed or account setup requested. If usable identity is available only
  through unsupported includes, a commit can return its real typed Git failure; no
  author identity is fabricated.

The same validator covers registration analysis, gallery/overview Git fields, status,
diff/log/remotes, branches, PR origin lookup, approved mutations and runner/AI Git
observations. A separate bounded initialization path creates only a new owned draft
repository and disables inherited templates. Raw `git -C child ...` ancestor discovery
is no longer a project adapter.

### Read compatibility and historical data

Git-unavailable responses keep the established `/git` HTTP 200 object contract with
`available:false`, `blocked:true`, bounded `reason` and `detail`, and empty/null Git
fields. They never include the discovered outside root, sibling status, history or
remote. Branch/approval/mutation attempts return explicit 422; changed/retired approval
identity returns 409. PR read reports unavailable with a bounded reason. The PM owns
any small frontend presentation of that reason; this developer did not edit frontend.

An older registration may already have unsafe `analysis.git` cached in SQLite. App
read views now replace that cache with a fresh safe observation instead of forwarding
old metadata. Job views hide unbound/stale `observed_dirty_files`, `changes_before` and
`observed_git_diff`; older unverifiable Git-derived `diff/changed_files` are hidden too,
with an explicit observation notice. **Stored raw history is not deleted or rewritten**.
This policy does not pretend old observations acquired a new ownership binding.

The claim/FD policy coordinates managed operations and prevents the reproduced Git
ancestor/environment/whole-directory replacement paths. It is not a guarantee against
an unrelated trusted host process continuously tampering inside Git metadata during
an operation, nor a universal hostile-project/native-agent sandbox proof. Unsupported
topologies remain blocked rather than guessed safe or forced into a shared lock model.

### Developer verification and handoff

Commands from `workspace/web-platform`:

```bash
timeout 180s .venv/bin/python -m pytest tests verification/test_legacy_cli.py -q
.venv/bin/python -m compileall -q backend
```

PASS: initial full run **56 passed, exit 0, 17.98s**, including original 40 backend,
two original CLI tests and fourteen new QA-12 cases. Final repeat after pinning all
parts of each Git observation to one identity: **56 passed, exit 0, 17.38s**;
compileall and 52-route FastAPI import both exit 0.
One previously disclosed Starlette/httpx transport deprecation warning remains.

New tests use disposable real repositories only: child A/B under a parent repository
cannot read sibling Git state, request Git authority or mutate parent refs; contained
file access remains. Positive own-repo approved branch and real commit succeed. Process
Git redirects/index/config injection are ignored; linked/separate/shared pointers,
HEAD/index/config/objects/refs links, alternates/commondir and FIFO metadata fail closed.
A `.git` replacement leaves the v2 source digest unchanged yet invalidates the earlier
Git approval. Real commit verifies safe benign global identity while external hooks/
fsmonitor/global include scripts never run. Legacy cached analysis and old Git-derived
job fields are absent from responses while original DB rows remain unchanged.

No real external repository, router, global settings, model provider, original fixture
A/B, remote Git write, STATE/project/ROADMAP/report was modified by this developer.
Next is PM reload, own-Git positive/ancestor negative live checks and the separately
invoked independent qa_reviewer. Developer tests do not mark QA-12 independently
resolved or authorize further automatic repairs if required findings remain.

### QA-12 independent feedback: Git-native configuration grammar

The independent reviewer then demonstrated that the first guard's Python INI parser
did not implement Git's full configuration grammar: valid deprecated `[filter.qa]`
syntax bypassed the family check. Registering a permission-free disposable repository
with a tracked dirty file and `filter=qa` caused Git's clean helper to create a QA-owned
marker outside that root. The ancestor correction alone therefore did not complete
the approved read-only/no-outside-helper condition. This narrowly scoped completion
of the **same authorized QA-12 guard** does not add unrelated work or remote authority.

Python `configparser` policy interpretation has now been removed. Each already bounded,
no-follow validated configuration byte snapshot is copied to a **sealed Linux memfd**
(write/grow/shrink/seal locks), then queried only with Git's native config builtin:

```text
git --git-dir=/dev/null config --no-includes --file /proc/self/fd/N --null --list
```

The parser process has cwd `/`, no discovered repository, no global/system config,
discarded caller Git redirect/config variables, no shell, a three-second timeout and
one-MiB output bound. `--file` selects only the immutable supplied snapshot and
`--no-includes` prevents even a FIFO include from being opened. No configured helper
is executed by this data-only query. Native output supplies canonical keys/decoded
values, so dotted, quoted subsection, duplicate, case, escaping and boolean semantics
come from Git rather than an approximation. Unsupported/invalid native syntax fails
closed. The existing family policy applies to canonical filter/include/includeIf and
external diff/merge helper keys. A small byte-keyed cache is bounded to 128 snapshots;
changed bytes require a new native parse.

The benign global author path remains a **separate whitelist** of direct native
`user.name`/`user.email` output; includes/helpers are never evaluated there. The existing
real local commit positive test still proves this works. Model/source fingerprint
version, public HTTP routes, provider configuration and stored project settings did
not change. This adds no dependency, model call, remote call or new permission.

Developer verification adds fourteen meaningful cases to the previous 56: six valid
filter forms with actual tracked+dirty files, attributes and an outside marker verify
that neither registration nor status/analysis/overview reads execute the clean helper;
modern/dotted/uppercase diff/merge/include families reject; a separate-process FIFO
include test proves no-includes and benign identity; malformed syntax is unavailable.
These are real Git parser/registration operations, not mocked command outcomes.

Initial native-parser full regression: **70 passed, exit 0, 18.70s**. Final repeat after
explicit no-repository parser cwd/git-dir hardening: **70 passed, exit 0, 18.37s**;
compileall and 52-route FastAPI import both pass, exit 0.
The previously disclosed Starlette/httpx deprecation warning remains. Implementation
is frozen after the final run pending QA's independent helper and prior boundary
rechecks; developer tests do not label the independent feedback resolved in QA's report.

## Hierarchy validation follow-up — 2026-12-13

At source `96575279ded22821e3a72bcc458ddb1c101f1a07`, deferred hierarchy/usage/comparison
tests **PASS: 62 passed, exit 0, 1.38s**. Full regression including the legacy CLI and
autonomy QA probes **PASS: 187 passed, exit 0, 68.18s**, using explicitly approved
host execution after restricted TestClient startup stalled (BLOCKED, timeout exit 124).
No backend/test implementation changed. Commands, log hashes, API/operation references,
source inventory and limits are recorded in
[hierarchy-backend-validation.md](hierarchy-backend-validation.md).
This developer result does not complete independent QA or actual native/model validation.

## Hierarchy independent-QA rework round 1 — 2026-12-13

HIER-QA-01/02/03 developer correction now checks current generation/mode/contract and
master/child binding before completion adoption, preserves cancellation, demotes
invalid completed parent/quality flags, and returns 422 for malformed related field
types. Synthetic measured usage remains accountable. Developer target plus unchanged
QA probes: **100 PASS, exit 0, 2.58s**. Full approved-host regression including legacy
CLI/autonomy: **218 PASS, exit 0, 69.33s**. No native/model/production operation was
performed by this developer. PM must restart the existing isolated backend to load
the correction and obtain independent re-QA. API behavior, commands, source/log hashes
and limits: [hierarchy-backend-validation.md](hierarchy-backend-validation.md),
[fix1 evidence summary](evidence/hierarchy-backend-fix1-summary.json).

## 작업 응답과 실행 로그 — 2026-12-14

작업 응답은 Codex JSONL의 `agent_message`에서 읽는다. Runner는 바이트 단위 청크를 줄 단위로 재조립한 다음 UTF-8을 해석한다. 완결된 메시지와 텍스트가 포함된 진행 스냅샷을 단계·턴·항목별로 저장하며, 같은 항목의 중복 이벤트는 새 말풍선을 만들지 않는다. 파싱할 수 없는 레코드와 도구 출력은 기존 마스킹 및 출력 한도 안에서 로그로 보존한다. `turn.completed`는 기존 토큰 계측을 사용하고 도구 종료 코드는 작업 및 검수 판정의 근거를 대신하지 않는다.

| API | 계약 |
| --- | --- |
| `GET /api/apps/{app_id}/jobs`, `GET /api/apps/{app_id}/jobs/{job_id}` | 기존 응답에 `user_response`를 추가한다. `messages` 항목은 text, agent, phase이며 최근 30개까지 제공한다. 메시지·검증·승인 상태와 변경 파일 수, 문제 요약 및 다음 작업을 포함한다. |
| `GET /api/apps/{app_id}/events?view=summary` | 작업 생명주기와 단계 변경, `job.response`를 빈 이벤트 데이터와 함께 전달한다. 메시지 변경 알림을 받으면 작업을 다시 조회한다. 기존 `after`와 Last-Event-ID 재접속 형식을 사용한다. |
| `GET /api/apps/{app_id}/events`, `GET /api/apps/{app_id}/logs`, `/logs/download` | 기존 권한과 마스킹을 적용한 실행 로그를 제공한다. 작업 조회의 기존 `output` 및 단계 근거도 호환성을 위해 유지한다. |

테스트 성공은 실제 성공으로 저장된 테스트 실행의 종료 코드로 판정한다. 독립 검수는 기존 검증·승인 상태를 표시한다. 실행이 실패하면 확인 가능한 인증, 호출 한도, 문맥 한도, 시간 초과, 연결 문제를 한국어로 안내한다. Studio의 사람 대상 개발 및 검수 프롬프트에 한국어 보고 지침을 적용한다. 분석 및 자율 검수의 기계용 JSON 계약은 그대로 사용한다. 원본 로그와 변경사항은 사용자 요청 시 상세 화면, Logs, Code 및 Git에서 확인할 수 있다.

Portfolio의 Native 결과는 해당 프로젝트와 작업에 연결된 기존 완료 시도 기록에서 가져온다. 현재 작업에 승인된 경로의 원본 해시, 세션 연결 및 스트림 완결성을 확인하고 저장된 자연어 응답만 표시한다. 모델·권한·역할 및 검수 정책은 프로젝트 Native 실행기를 따른다. 별도의 요약 모델 호출은 없다. 이전 Studio 단일 Codex 작업의 응답은 원본 JSONL에서 복원하며, 단계 경계를 확인할 수 없는 이전 혼합 stdout과 현재 미확인 Native 결과에는 구조화된 작업 상태만 표시한다.

개발 환경 실행 방식은 기존 로컬 실행 가이드를 따른다. 별도 의존성이나 서버 설정은 필요 없다. 개발자 변경 범위 검증은 `workspace/web-platform`에서 수행했다.

```bash
timeout 35s .venv/bin/python -m pytest -q tests/test_job_response.py tests/test_runner_interruption.py tests/test_usage_ledger.py tests/test_hierarchy.py -o faulthandler_timeout=10
```

**PASS** 90건, 종료 코드 0, 4.53초. 신규 9건에서 기본 텍스트 추출, 중복 억제, 구조화 오류의 자연어 안내, Native 근거 격리, 검증 상태, 인증 API, SSE 알림 및 실제 fixture 프로세스의 부분 UTF-8/JSONL 처리와 토큰·원본 로그 보존을 확인했다. 기존 hierarchy 테스트의 빈 정규식 경고 1건이 발생했다. **NOT TESTED** 이 개발자 검증에서 실제 모델·Native 위임과 브라우저·독립 검수는 미실행 상태이며, 전체 연동 판정은 별도 검증 근거를 따른다.

## 기존 작업 이력의 응답 조회

작업 상세 `GET /api/apps/{app_id}/jobs/{job_id}`는 신규 저장 응답과 과거 실행 기록을 같은 `user_response` 형식으로 제공한다. 이전 작업은 저장된 이벤트의 작업·단계 경계와 Codex JSON/JSONL을 조회 시점에 읽는다. 작업 상태·테스트 결과·토큰은 기존 관측값을 사용하며 조회 과정에서 모델이나 작업 실행기를 호출하지 않는다. 기존 레코드·로그에 대한 마이그레이션은 없다.

- `GET /api/apps/{app_id}/jobs?view=history`는 목록에 필요한 작업과 단계 정보를 반환한다. 원본 출력이나 응답 복원은 상세에서 조회한다. 쿼리 없는 기존 목록 계약도 지원한다.
- `GET /api/apps/{app_id}/logs?job_id={jobId}`는 해당 작업의 최신 로그 최대 500개를 보여 준다. `GET /api/apps/{app_id}/logs/download?job_id={jobId}`는 시작 시점까지 저장된 해당 작업의 원본 이벤트를 JSONL로 제공한다. 두 요청 모두 프로젝트와 작업 소유권을 확인한다.
- 구조화된 기록에서 응답을 확인할 수 없는 작업은 미확인으로 표시된다. 과거 검수 판정과 현재 재검증 안내를 함께 확인할 수 있다.

## 미리매수 작업의 소스 검증

2026-12-16 로컬 작업 이력과 프로젝트를 읽기 전용으로 검사했다. 최근 차단 두 건에는 `command.start`, 세션, 종료 코드가 없었다. 이전 건은 실제 종료 코드 0을 기록한 뒤 사후 소스 검사에서 멈췄다. 등록된 독립 Git 저장소와 AI 실행 권한은 정상이다. 루트 `.tmp`에서 Git이 무시하는 npm 캐시의 개별 파일이 20MiB를 넘으면서 전체 작업 검증을 차단했다.

소스 지문과 변경 스냅샷은 프로젝트 루트의 `.tmp`가 실제 디렉터리이며 Git이 무시하고 index와 HEAD에 추적 파일이 없는 경우 해당 경로를 제외한다. 나머지 소스의 링크, 특수 파일, 크기·개수·시간 제한과 원래 승인 정책은 유지한다. 기존에 지문에서 제외하던 빌드 산출물 경로는 변경 파일 증거에 계속 포함한다. 소스 검사 실패 단계와 이유를 저장하며, 상세 로그에는 검사에서 걸린 프로젝트 상대 경로를 남긴다.

직접 요청은 등록 경로와 프로젝트 권한을 사용한다. 재개는 같은 프로젝트와 에이전트의 종료된 직접 작업 세션에만 연결된다. 최초 커밋 전에는 독립 Git이 초기화된 상태에서 개발할 수 있고, Git 커밋은 별도 사용 승인에 연결된다.

- PASS · 실제 미리매수 등록 소스 534개 읽기 전용 검증, 지문과 변경 스냅샷의 범위 일치.
- PASS · 격리된 새 Git 프로젝트에서 실제 구독 Codex 신규 실행과 재개 각 1회 종료 코드 0. 각 실행에서 승인된 검증 파일 하나의 변경 및 자연어 응답 저장을 확인했다.
- PASS · `tests/test_backend.py`에 격리 CLI fixture를 추가했다. 단일 역할, 자동 조정의 네 단계와 실제 테스트 명령, 첫 커밋의 요청·승인·실행, 다른 프로젝트 파일·세션 접근 거부, 추적·비추적 `.tmp` 경계를 검사한다.
- PASS · 전체 회귀 256건(종료 0, 90.95초, 기존 경고 2개), 격리 프런트 생산 빌드와 타입 검사. 실제 미리매수 업무 재실행과 모델을 사용한 자동 조정은 이 검증에서 수행하지 않았다.
- PASS · 최종 경계 회귀 4건, 별도 독립 검수 187건. 새 로컬 프로덕션 빌드를 기존 SQLite로 실행해 헬스체크와 Chromium의 미리매수 등록, Git, 저장된 소스 검증 차단 안내를 확인했다.

## 한 요청의 자동 역할 배분

Studio 관리 모드에서 Develop 기본 요청은 에이전트 이름 없이 `orchestrate` 작업을 등록한다. 기존 역할 매핑과 설정을 사용해 기획, 개발, 실제 테스트, 독립 검수를 순서대로 실행한다. 기획과 검수는 읽기 전용이다. 이전 단계의 응답은 길이를 제한해 참고 자료로 전달한다. 검수는 테스트 상태·종료 코드와 같은 소스에서 검증했는지 확인한다. 독립 검수 후 운영자 판정은 기존 승인 흐름으로 기록한다.

미리매수의 이전 단일 개발자 요청은 소스 검사 차단과 별개의 기록이다. Codex가 종료 코드 1로 끝나기 전에 빌드 하위 명령이 143으로 종료됐다. 파일 변경 25개가 관측됐고 하위 명령이 종료된 원인은 미확인이다. 실패 단계와 남은 변경을 확인할 위치를 결과 화면에 표시한다.

- PASS · 격리 프로젝트 한 요청으로 기획·개발·검수에 실제 구독 Codex 세션 3개를 사용했다. 네 단계가 종료 코드 0, 실제 `npm run test`가 PASS이며 별도 검수는 `NEEDS_REVIEW`다. 소스 변경은 검증용 파일 1개였다.
- PASS · 독립 집중 회귀 8건. 역할 없는 요청, 이전 단계 근거 연결, 테스트 실패 시 독립 검수 미실행을 확인했다. 프런트 빌드·타입 검사 및 Chromium 단일 제출 회귀도 PASS다.
- PASS · 전체 회귀 260건(종료 0, 93.69초, 기존 경고 2개). 로컬 프로덕션을 기존 SQLite로 실행하고 실제 미리매수의 Develop 기본 모드와 저장된 실패 안내를 Chromium에서 확인했다. 기존 작업을 재제출하지 않았다.

### 구현 중단 후 자동 보완

Studio 관리형 자동 작업은 구현이 오류로 종료되거나 설정된 테스트가 실패해도, 실행 권한과 소스를 다시 확인할 수 있으면 기록된 변경사항에 대해 설정된 테스트와 별도 읽기 전용 검수를 진행한다. 최초 기획은 한 번 실행한다. 검수자가 원래 요청 범위에서 바로잡을 구체적인 결함을 보고하고 재작업을 지시하면 같은 작업에서 최대 두 번 보완하고, 각 변경 후 필수 테스트를 다시 실행한 다음 독립 검수를 거친다. 검수 시작 전 작업 실패는 독립 검수 미실행으로 표시한다.

이번 미리매수 자동 요청은 기획 완료, 구현 종료 코드 1, 하위 빌드 명령 종료 코드 143과 파일 변경 5개를 기록했다. 실제 자동 테스트와 독립 검수는 시작되지 않았다. 이 이력의 작업 상태와 기록은 유지된다.

각 시도의 결과와 원본 로그는 보존한다. 결과 요약에는 현재 시도의 검증을 표시한다. 권한과 작업 경계를 확인할 수 없거나 검수자가 차단 사유를 보고하면 중단한다. 실제 실행 시간 및 자원 제한과 사용자 취소가 적용된다. 프로젝트 자체 오케스트레이터는 설정된 위임 정책을 사용한다. 자동 실행 결과에 대한 운영자 검증은 기존 절차로 기록한다.

- PASS · 독립 집중 회귀 77건, 종료 코드 0. `PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_automatic_job.py tests/test_job_response.py tests/test_backend.py`. 임시 프로젝트와 SQLite로 실행했다. CLI 호환 테스트 프로세스로 하위 빌드 중단 코드 143을 재현해 독립 검수, 보완, 실제 설정 테스트 재실행과 사용량 보존을 확인했다. 취소, 편집 권한 철회, 소스 및 `.codex` 설정 변경, 검수 세션 중복·누락 시 중단을 검증했다.
- PASS · 전체 회귀 286건, 103.82초, 종료 코드 0, 기존 경고 2건. `PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py verification/qa_hierarchy_probe.py`. 최종 사용자 안내 문구 변경 후 응답 요약 집중 회귀 25건도 종료 코드 0으로 통과했다.
- PASS · `node_modules/.bin/tsc --noEmit --incremental false` 및 `git diff --check`, 종료 코드 0.
- PASS · 사용자 지시에 따라 격리된 `npm run build` 후 기존 SQLite로 로컬 프로덕션을 재시작했다. 프런트엔드와 백엔드의 루프백 응답을 확인했고, Chromium에서 미리매수의 기존 실패에 검수 미실행과 변경 파일 5개가 표시됐다. SQLite 작업 행 23건과 저장된 환경변수는 재시작 전 백업과 일치했다.
- NOT TESTED · 실제 모델과 미리매수 작업 재실행.

## 개발 지시 참고 파일과 실패 작업 복구

Develop과 Agents의 AI 요청은 `POST /api/apps/{app_id}/jobs`에 `attachments`를 선택적으로 포함할 수 있다. 각 항목은 파일명 `name`과 `content_base64`를 사용한다. 파일은 최대 5개이며 원본 용량은 개당 2 MiB, 합계 3 MiB다. UTF-8 텍스트의 합계는 128 KiB다. PNG·JPEG·WebP는 기존 이미지 검증기로 정규화한다. 환경변수 파일과 개인 키는 거부하고 지원하는 인증 값 패턴을 마스킹한 텍스트를 저장한다.

첨부는 기존 SQLite의 작업별 BLOB으로 보존한다. API와 작업 상세는 파일명·형식·크기만 조회할 수 있다. 런타임은 텍스트를 참고 자료로만 전달하고, 이미지는 Codex 실행 동안 프로젝트 외부의 임시 파일로 관리한다. 재시도는 같은 작업의 첨부를 사용한다. 전송 실패 시 입력과 선택 파일을 보존한다.

`GET /api/apps/{app_id}/jobs?view=history`는 확인된 후속 성공이 있으면 실패 항목에 `recovery`의 완료 작업 ID, 완료 시각 및 연결 출처를 포함한다. 자동 연결에는 같은 프로젝트 및 Git 기준, 기존 재시도 관계, 성공한 개발 작업이 필요하다. 별도로 요청한 후속 작업은 이후 정상 완료됐을 때 원래 실패 작업에서 `POST /api/apps/{app_id}/jobs/{job_id}/recovery`에 `recovered_by`와 `confirmed: true`를 전달해 연결할 수 있다. 오른쪽 목록의 성공·복구됨 표시는 원래 실패 작업의 상태와 실행 근거를 바꾸지 않는다.

- PASS · 전체 회귀 309건, 114.92초, 종료 코드 0. `PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py verification/qa_hierarchy_probe.py`를 임시 데이터 경로로 실행했다. 기존 경고 2건이 보고됐다.
- PASS · 격리 환경의 `npm run build`, Chromium 브라우저·Next 프록시·FastAPI·SQLite 통합. 텍스트와 이미지 첨부를 자동 작업의 모든 AI 단계에서 읽고, 후속 완료 연결 시 실패 기록을 보존한 상태로 작업 목록의 복구 배지가 갱신되는 것을 확인했다. 브라우저 회귀는 `frontend/verification/ai_composer_response_ui.py`에서 전송 실패 후 입력 보존과 다른 입력 기능도 확인한다.
- PASS · 독립 격리 확인에서 인증 필드 마스킹, 실패한 표준 입력 시간 제한, 동일 Git 기준의 자동 복구 및 프로젝트 경계를 검증했다.
- PASS · 사용자 지시로 기존 실행이 끝난 뒤 로컬 프로덕션을 재시작했다. 브라우저에서 참고 파일 선택·제거와 저장된 작업 응답을 확인했다. 이전 작업 근거를 첨부한 재개 작업은 설정된 테스트를 통과하고 독립 검수에서 차단 상태로 종료됐다. 임시 테스트 설정은 복원했다.

### 드래그 앤 드롭과 PDF 참고 파일

Develop과 Agents는 동일한 첨부 영역에서 파일 드롭과 키보드로 이용할 수 있는 파일 선택을 지원한다. PDF에는 기존 파일당 2 MiB, 요청당 합계 3 MiB와 최대 5개 제한을 적용한다. PDF는 파일당 최대 20쪽이며, 텍스트가 없는 페이지의 이미지 변환은 요청당 최대 4쪽이다. 텍스트가 있는 페이지는 해당 페이지의 텍스트를 전달한다. 추출된 텍스트는 기존 민감정보 마스킹과 128 KiB 합산 제한을 적용한다.

지원 호스트에서 `poppler-utils`, `bubblewrap`, `util-linux`의 도구를 사용한다. PDF 변환은 프로젝트 및 네트워크 접근을 차단한 프로세스에서 실행한다. 원본 PDF 바이트는 작업 기록에 남기지 않으며, 페이지별 정규화 참고 자료만 기존 작업 저장소로 보존한다. 손상·암호화·한도 초과 PDF는 작업 등록 전에 오류로 표시한다.

- PASS · 전체 회귀 313건, 종료 코드 0. 격리 Chromium·Next·FastAPI에서 PDF 드롭과 페이지별 텍스트 전달을 확인했다. 검증 실행에는 Codex 호환 테스트 프로세스를 사용했다. 프런트 빌드 및 집계 명령은 기존 절차를 사용했다.
- PASS · 독립 Poppler 격리 검수에서 텍스트 추출·키 마스킹, 스캔 이미지 변환, 전체 이미지 변환 페이지 한도, 손상 문서 및 페이지 초과 거부를 확인했다.
- PASS · 사용자 지시로 로컬 프로덕션을 재시작했다. 브라우저에서 PDF 드롭과 제거를 확인했고 작업 기록 26건과 환경변수는 재시작 전 백업과 일치했다.

## 민감정보 중심 승인 정책

갤러리의 **App Studio 승인 정책**에서 기본 정책을 저장한다. 각 앱의 **Settings → 프로젝트 승인 정책**에서 기본값 상속(`inherit`), 민감정보 중심(`sensitive_only`), 로컬 작업별 승인(`operation_approval`)을 선택한다. 기본값은 `sensitive_only`다. 백엔드는 인증된 `GET/PATCH /api/system/approval-policy` 및 프로젝트 설정 API를 제공하며, 앱 응답의 `approval_policy`로 전역·앱·적용 값을 반환한다.

민감정보 중심 모드에서 기존 프로젝트 권한을 받은 개발 요청과 일반 테스트는 건별 확인 없이 진행한다. 허용된 로컬 브랜치 생성·전환·커밋 및 App Studio의 루프백 정적 배포·롤백도 같은 정책을 사용한다. 배포 전 검증 근거와 프로젝트 경계는 적용된다. 원격 Git 작업, 환경변수 교체, 실행 권한 확대는 기존 확인 절차를 유지한다.

관리형 AI와 일반 테스트·빌드에 App Studio에 저장한 환경변수를 주입하지 않는다. 관리형 Codex 명령과 일반 테스트·빌드는 프로세스의 네트워크 접근을 제한하고 알려진 자격증명 파일을 가린다. Codex 모델에 전달되는 일반 소스와 프롬프트는 해당 모델의 처리 범위에 속한다. 일반 파일이나 첨부에 포함된 비정형 비밀까지 자동 판별하는 기능은 없다. 사용자가 직접 시작하는 터미널·프리뷰와 별도 Native 실행기는 각각의 실행 권한과 격리 정책을 따르며 App Studio의 저장 환경변수는 기본으로 받지 않는다.

**Tests → 민감정보 사용 테스트**에서 설정된 테스트와 환경변수 이름을 선택해 승인한다. 승인 요청의 `job:environment` 기록은 프로젝트, 테스트 명령, 선택한 환경변수, 소스 지문 및 Git 기준에 연결한다. 유효기간은 30분이며, 실행 등록과 동시에 한 번만 소비한다. 승인 후 변경을 감지하면 다시 승인해야 한다. 실행은 읽기 전용 프로젝트와 오프라인 격리 환경에서 진행하며 종료 상태를 기록하고 원본 출력을 저장하지 않는다. 이 결과는 일반 배포 승인 근거로 사용하지 않는다.

- PASS · 전체 회귀 317건, 종료 코드 0, 119.77초. 임시 데이터 경로에서 `PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py verification/qa_hierarchy_probe.py`를 실행했다. 기존 경고 2건이 보고됐다.
- PASS · 프런트 프로덕션 빌드와 Chromium·Next·FastAPI·임시 SQLite 통합. 전역 정책 저장, 앱별 재정의, 실제 격리 테스트에서 선택한 합성 자격증명과 출력 비노출을 확인했다. 독립 검수에서 승인 재사용, 다른 프로젝트 실행, 소스·변수 변경 및 읽기 전용 경계를 확인했다. 설치된 Codex CLI의 격리와 외부 커넥터 비활성화를 모델 호출 없이 검증했다.
- PASS · 로컬 프로덕션 재시작 후 헬스체크, 인증, 갤러리의 기본값, 기존 미리매수 등록의 상속과 적용 모드를 확인했다. 작업 29건, 저장 환경변수와 첨부 수가 SQLite 백업과 일치했다.
- NOT TESTED · 새 정책에서 실제 모델을 사용하는 작업과 KIS·운영 DB 연결.
