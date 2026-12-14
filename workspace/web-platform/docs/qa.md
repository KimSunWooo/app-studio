# Independent QA — App Studio Web

Reviewer: actual `qa_reviewer` subagent. Date: 2026-12-13 KST.
Scope: local platform implementation under `workspace/web-platform`; no implementation
edits, recursive delegation, production changes, remote writes or real credentials used.
This report includes both permitted automatic rework loops and a subsequently confirmed
Git-root boundary blocker. No third automatic implementation change was performed.

**Current status: approved Git correction verified by retained independent execution
artifacts and PM regression/live checks; full release acceptance remains BLOCKED.**
The historical QA-12 report below is superseded by the final consolidation section.
The independent agent's final response/report step was interrupted by a provider
security-content filter; that failed step is not recorded as PASS. Completed probe
artifacts remain available, and the PM independently reran the existing 70-test suite.
Remaining product scope and formal final-agent reporting are not declared complete.

## Independent commands and evidence

Commands run from `workspace/web-platform` unless a different cwd is specified.

| Result | Command / exit | Observed evidence |
| --- | --- | --- |
| PASS | `timeout 90s .venv/bin/python -m pytest tests verification/test_legacy_cli.py -q` — exit 0 | 20 tests passed in 3.83s. Real temporary Git/projects/commands/HTTP preview; one Starlette httpx deprecation warning. Covers original CLI gates, auth/Origin/Host, filesystem boundary/ETag, permissions, command failure/cancel/timeout, project/session separation, SQLite restart, approvals and default images. |
| PASS | `npm run typecheck`, cwd `frontend` — exit 0 | Independent TypeScript verification. |
| PASS | `NEXT_TELEMETRY_DISABLED=1 npm run build`, cwd `frontend` — exit 0 | Supported Webpack build compiled in 1.359s; TypeScript and static/dynamic route generation succeeded. No Turbopack success is claimed. |
| FAIL initially → PASS retest | `PYTHONPATH=. .venv/bin/python verification/qa_fingerprint_probe.py` — harness exit 0 | Initially hung on FIFO; child killed after 1s (`qa-fingerprint-initial.json`). Retest returns `None` promptly, exit 0 (`qa-fingerprint-probe.json`): unverifiable source is rejected without opening FIFO. |
| FAIL initially → PASS retest | `PYTHONPATH=. timeout 30s .venv/bin/python verification/qa_thumbnail_ws_probe.py` — harness exit 0 | Initial capture reached a different controlled WebSocket port (`qa-thumbnail-ws-initial.json`). Retest capture HTTP 200, forbidden listener handshakes **0** (`qa-thumbnail-ws-probe.json`). |
| FAIL initially → PASS retest | `PYTHONPATH=. timeout 30s .venv/bin/python verification/qa_api_probe.py` — harness exit 0 | Initial synthetic credential leak (`qa-api-initial.json`); retest leak=false and reviewer mode=read-only (`qa-api-probe.json`). Failing Git command correctly remains a typed failed outcome in HTTP 200; browser outcome handling is separately verified below. |
| PASS | `.venv/bin/python verification/qa_git_browser_probe.py` — exit 0 | Actual authenticated browser, disposable Git repository, explicit approval and real failing commit. Error shown; false success absent. `qa-git-browser-probe.json`, `qa-git-failure.png`. Registration cleaned up; no remote operation. |
| PASS | `timeout 90s .venv/bin/python -m pytest tests verification/test_legacy_cli.py -q` after loop 1 — exit 0 | **28 tests passed in 4.77s**, including FIFO/unverifiable API responsiveness, total bounds/ancestor/link rejection, readonly role enforcement, exact URL masking, orchestration review interval and stale deployment reconciliation. One unchanged Starlette httpx deprecation warning. |
| PASS for this attack | `PYTHONPATH=. .venv/bin/python verification/qa_sandbox_probe.py` — harness exit 0 | Attempt to reach a QA-owned outside file through parent `/proc/<pid>/root` was denied. Outside file unchanged; not reported as an escape. `docs/evidence/qa-sandbox-probe.json`. This single attack result is not a general sandbox proof. |

Host execution was explicitly approved for TestClient/process/browser probes because
the enclosing tool sandbox restricts their signaling/network facilities. Fixtures and
probe scripts are QA-owned, disposable and contain no real credentials. No model was
invoked by this reviewer; the PM owns the separate actual-Codex/live/browser/deploy runs.

## Findings — initial batch

### QA-01 — HIGH: FIFO can freeze source verification and the backend event loop

Initial location: `backend/projects.py:177` (`source_fingerprint`, raw `target.open`).
`stat().st_size` does not establish a regular file. A registered project containing
`build.pipe` made the function block indefinitely opening the FIFO. The function is
called synchronously by job startup and approval/deploy handlers, so the effect extends
to unrelated projects/API requests. The safe file helper already rejects non-regular
files with nonblocking/no-follow opens, but this code path bypassed it.

Required fix: bounded regular/no-follow reads and total byte budget; unverifiable
evidence must be BLOCKED, with job scheduling able to record failure rather than hang.
Resolved in loop 1: descriptor-based bounded tree reading, regular/no-follow checks,
complete-evidence failure, async worker-thread hashing and recorded BLOCKED jobs.
Independent probe and API responsiveness regression pass. Initial evidence preserved.

### QA-02 — HIGH: thumbnail HTTP route restriction does not contain WebSockets

Initial location: `backend/main.py:616` (`capture`, `context.route('**/*', ...)`).
A real preview script opened a WebSocket to another controlled localhost listener
during capture. The listener observed an Upgrade handshake while thumbnail capture
returned 200. Restricting ordinary requests alone is insufficient for browser network
containment. This can reach services outside the managed preview origin, including
potential remote exfiltration endpoints. Only a QA-controlled extra port was contacted.

Resolved in loop 1: explicit browser-context WebSocket blocking for screenshot capture,
with service workers still blocked. Same controlled listener probe now records zero
connections while real thumbnail capture succeeds.

### QA-03 — MEDIUM: username-only credential URLs leak through Git metadata

Initial location: `backend/security.py:137` (`redact`, URL userinfo regex).
The regex removes `https://user:password@host` but misses `https://TOKEN@host`.
An isolated repository with a synthetic credential sentinel exposed it via `/git`
remotes. Persisted analysis/logs can inherit the same leakage.

Resolved in loop 1: all URL userinfo is removed, including username-only token syntax.
Same real Git API probe now reports leak=false; API/analysis masking regression passes.

### QA-04 — MEDIUM: failed Git command is presented through the success path

Initial locations: `backend/main.py:500` and `frontend/components/tools.tsx` Git execute.
A real commit with nothing staged returned HTTP 200 / `exit_code:1` / `status:'failed'`.
The frontend awaited the HTTP request without inspecting the operation outcome and
displayed its successful mutation message, without the failing command output.
This is separate from asynchronous job submission, where HTTP 202 is expected.

Resolved in loop 1: UI checks operation status/exit code, keeps actual outcome/output
and surfaces an error. Independent real-browser failed-commit probe passes with no
false success message. Deployment UI also checks actual status/health failure.

### QA-05 — MEDIUM: reviewer role could inherit a writable AI invocation

Initial location: `backend/runner.py` phase-to-`readonly` selection.
`kind:'ai', agent:'qa_reviewer'` selected a writable sandbox because only phase names
`review` and `design` triggered readonly. UI used the safe kind, but the API exposed
the inconsistent role policy. During inspection the developer corrected this; the
independent argv probe observed `read-only`. Final readonly API/argv regression passes.

### QA-06 — MEDIUM: orchestration attestation compared the wrong source interval

Initial locations: `backend/runner.py` job-start fingerprint and `backend/main.py` verify.
The verification endpoint required the entire orchestration's start/end source hashes
to match. An implementation phase is expected to change source, so its completed
readonly review could not be attested even if the source stayed stable during review.
This finding comes from the explicit code path, not a fabricated successful model run.

Resolved in loop 1: independent review phase before/after identity is tracked and
attestation checks that interval. The integration regression models an implementation
change then stable review and passes. Its phase execution double is explicitly a
boundary regression, not proof of a real completed model orchestration. Actual full
orchestration remains NOT TESTED.

## PRD acceptance trace — first review snapshot

`PASS` below is limited to the named verified portion. Partial functionality is not
declared a complete milestone. PM live evidence is identified separately from this
reviewer's independent executions.

| IDs | Implemented / missing | Verification status |
| --- | --- | --- |
| M0-INVENTORY, M0-CONTRACT | Repository/CLI/role inventory, PRD/UX/architecture/API/security contracts; original CLI intact. Existing runtime queue was absent and is correctly identified as new adapter work. | PASS — docs/code review and original CLI regression |
| M1-LOCAL | Actual source-preserving registration, stack/command/policy/Git discovery and unknown values. | PASS — independent API integration and PM actual browser registration evidence |
| M1-GALLERY | Actual cards, split statuses, source-derived checkbox progress, search/filter/favorite/archive. | PASS for API/search/render subsets; full persistence/UI interaction matrix NOT TESTED here |
| M1-CREATE | Real draft directory/Git/policy/requirements/roadmap; no automatic planner/design progression. | PASS for scaffolding/source preservation; full agent-led creation workflow partial |
| M1-GITHUB | Auth/clone adapter and branch text input exist; branch discovery/selection and PR management missing. | NOT TESTED actual auth/clone/remote writes; not complete |
| M2-WORKSPACE | Project-scoped URLs/data and real document/Git/job views. | PASS API isolation; full browser route matrix PM evidence pending |
| M2-DURABILITY | SQLite registrations/history survive restart; stale jobs and previous local deployment health become interrupted/unverified. | PASS independent regression including historical deployment reconciliation; actual crash/orphan process recovery NOT TESTED |
| M2-LOCK | Per-project job serialization, edit/terminal/Git conflict checks and independent project jobs. | PASS tested API/cancel/session subsets; race/crash stress NOT TESTED |
| M3-CODEX | Real installed CLI/roles, durable jobs, actual source changes and process evidence. | PASS PM actual AI evidence; independent reviewer inspected records, did not rerun model |
| M3-ORCHESTRATION | Real phase runner; readonly role and source-interval defects fixed. | PASS loop 1 boundary regressions; full actual orchestrated edit/test/review NOT TESTED |
| M3-RESUME | Project-bound session ownership and installed CLI argv. | PASS rejection/argv integration; actual resumed model session NOT TESTED |
| M4-LOGS | SSE cursor events, durable polling/log search/download and masking; URL userinfo fixed. | PASS tested persistence/masking subsets; full disconnect/replay matrix NOT TESTED |
| M4-EDITOR | Safe no-follow files, ETag conflict, API locks; local bundled Monaco/tree/search/diff. | PASS independent filesystem/API tests and PM actual Monaco render/browser edit/save evidence |
| M4-TERMINAL | Real authenticated PTY and teardown; disconnect closes session. | PASS PM actual PTY and independent denied-origin/permission tests; persistent PTY reattachment missing |
| M5-PREVIEW | Actual managed processes/ports/health/start-stop-restart; generic placeholders and common Node/Python adapters. | PASS real fixture/API checks; Spring-specific adapter and hostile-process stress incomplete |
| M5-THUMBNAIL | Real auto/manual capture/custom upload/default/last-good caching; screenshot WS containment fixed. Production/environment-separated adapter missing. | PASS actual capture and independent forbidden-WebSocket retest; remaining environment features incomplete |
| M6-GIT | Actual status/diff/log/remotes/conflicts and approvals; credential masking/failure UI fixed. Branch discovery/PR workflow incomplete. | PASS local API/approval/masking and real browser failure outcome; remote mutations NOT TESTED |
| M6-TEST | Real configured test/build/review commands and exit codes/history; one test argv only. | PASS real failure/cancel/timeout/history subsets; test profiles/comparison incomplete |
| M7-BUILD | Real configured build and actual platform production build; no dedicated Docker lifecycle. | PASS local builds; Docker NOT TESTED |
| M7-DEPLOY | Isolated static artifact adapter, prerequisite and exact single-use approvals, rollback API. Remote environments explicitly rejected. Development preview and local deployment currently share one managed process slot. | PASS negative gate tests; actual two-version deploy/rollback PM verification pending; simultaneous dev/ops process management incomplete |
| M8-USAGE | Actual per-job usage/duration/failure, unknown cost/billing source. Orchestrated phase usage is overwritten by the final usage event rather than aggregated. | PASS measured standalone/unknown-value policy; phase totals incomplete |
| M8-RESOURCE | Actual global CPU/RAM and process limit enforcement. GPU/VRAM/project resource history missing. | PASS null/unknown handling; full resource requirement incomplete |
| M8-SETTINGS | Project argv/ports/environment/permissions/limits stored; secrets write-only. Scoped model/reasoning/fallback management missing. | PASS independent permission/env tests; remaining features incomplete |
| M9-SECURITY | Auth/Origin/Host/WS/private paths/audits/limits plus corrected fingerprint and capture boundaries. | PASS named independent negative probes/regressions after loop 1; no blanket hostile-project/remote security approval |
| M9-QUALITY | Independent 28 tests, typecheck and production build pass; actual PM browser 10-flow report passes. No lint/component-unit suite configured. | PASS named checks; remaining full acceptance/adapters NOT TESTED / incomplete |

## Evidence interpretation and limits

- PM `docs/evidence/live-results.json` contains real two-project registration, ETag/
  path denial, sandboxed tests/build, managed previews/ports/capture/PTY and an actual
  Codex code edit plus readonly role process. These records do not automatically
  satisfy independent acceptance of every WEB feature.
- `actual-review-job.json` reports a real review process with a missing durable
  multiply regression and a release BLOCKED verdict. Backend correctly retains
  NEEDS_REVIEW instead of automatically interpreting exit 0 or the word PASS as QA.
- PM browser verification initially had a locator ambiguity after duplicate fixture
  names; this was a test defect. Final `browser-results.json` is PASS for 10 real
  flows: login/search/local registration/card navigation/theme/local Monaco/editor
  save/test submit and reload/actual preview capture/all workspace routes/760px
  overflow check. Page errors are empty. QA independently tested Git failure UI.
- Native Codex `workspace-write` is a write sandbox; it does not promise read-only
  visibility of other host files. No unlimited host-read containment is claimed.
  Generic trusted mode is also explicitly not a filesystem sandbox. Public hosting
  and multi-user operation are outside this local platform security boundary.
- Model/provider/role settings are preserved. Normal Codex runtime authentication/
  session storage must be distinguished from modifying global configuration; do not
  claim every CLI runtime write occurs inside this workspace without verifying it.
- Stale deployment health reconciliation was added in loop 1 and independently
  regressed. Historical healthy/active entries become interrupted/unverified at
  restart. Actual two-version deployment/rollback live evidence remains PM-owned.
- Development preview and isolated local deployment both use the same app-keyed
  `runner.previews` slot. Deploy stops the development preview, and Preview stop
  can stop the local deployment server. This is a remaining M7 design/implementation
  gap for concurrent development/operations management; separate environment process
  identities and controls are required. It is not counted as an additional security
  rework loop, and independent operation is not reported complete.
- Source is currently in an unborn Git branch with all original files untracked.
  This reviewer cannot produce a conventional baseline commit diff, but only writes
  this report and QA-prefixed verification/evidence files. No original source changed.

## Bounded rework / retest

Initial batch was sent to the PM and developer loop 1 completed. QA reran the same
FIFO, credential/role and thumbnail-WebSocket probes against fresh application
instances, plus all 28 regressions and a real browser Git failure. **All six initial
findings are closed for the reproduced paths.** Initial JSON evidence is preserved
under `qa-*-initial.json`; current probe JSON records the fixed behavior. No second
automatic rework loop was used by this reviewer.

Implementation breadth and external scenario gaps remain explicit above. The PM is
continuing authorized later milestone work, so this report must be extended/retested
for material follow-up changes. A working local foundation is not the user's entire
requested platform, and the complete requirement/release verdict remains incomplete.

## Additive v1.1 review — new feature batch

Scope: `docs/api-additions.md`, separated development/deployment slots, test profiles,
project role overrides and explicit fallback retry, phase usage/resource observations,
readonly Git integrations, Spring discovery and full image normalization. No model,
real GitHub request, Docker daemon or actual fallback provider was invoked by QA.
PM owns the separate actual orchestration/additive browser evidence.

Independent baseline after these additions:

- PASS — `timeout 90s .venv/bin/python -m pytest tests verification/test_legacy_cli.py -q`,
  exit 0, **36 passed in 10.02s**, one unchanged httpx transport deprecation warning.
  New tests include actual independent dev/deployment HTTP processes and required
  profile gates, profile selection/compare, model scope/confirmation/retry boundaries,
  real RSS/CPU samples, normalized environment images and Spring/Git discovery.
- PM `extended-results.json` reports real local additive flows and actual orchestration;
  `extended-browser-results.json` reports five real browser flows with no page errors.
  Their successful main paths do not replace the negative concurrency/unknown-data
  probes below. Actual provider override/fallback, external GitHub and Docker remain
  NOT TESTED; explicit configuration storage is not billed-provider validation.

### QA-07 — HIGH: mutation lock is acquired after an asynchronous approval check

Locations in the additive snapshot: `backend/main.py` `git_action` (initial line 599),
`deploy` (998), `rollback` (1046), and source-bound operations that yield before locking.
`idle()` checks state, then approval/source hashing awaits a worker thread before
`runner.exclusive.add(app_id)`. The scheduler can start a code-changing job in that
window. An approved mutation then proceeds with a hash obtained before the job changed
source, concurrently with that running job.

Independent reproduction: `PYTHONPATH=. timeout 30s .venv/bin/python
verification/qa_lock_race_probe.py`, harness exit 0. Only the fingerprint function's
return was deliberately delayed to control scheduling; actual test execution, source
write, API responses and Git branch creation were real in a QA-owned temporary repo.
The source changed while the approved Git operation was pending; job status was
`running`; Git returned HTTP 200/succeeded and actually created the branch. Evidence:
`docs/evidence/qa-lock-race-probe.json`. No model or remote operation occurred.

Required correction: atomically claim the project mutation lock before the first
source-bound await, retain it through approval and action, release in `finally`, and
coordinate it with jobs, terminal, settings and editor writes. Different projects
must remain independently runnable. Native external editors cannot be fully locked,
but App Studio-owned operations must not cross this window.

### QA-08 — MEDIUM: required-profile evidence ignores orchestration test phases

`deployment_checks` accepts a default test phase from a completed orchestration,
but its `required_test_profiles` loop selects only standalone `kind:'test'` jobs.
The orchestrator explicitly runs `test:<profile>` for each required profile; those
actual phase results cannot satisfy the same deployment gate. Full default composite
and required-profile workflows are inconsistent. This is a code-path finding; no
successful model phase was fabricated to claim an end-to-end reproduction.

Required correction: recognize successful matching-profile phases with the same
source-before/source-after/execution fingerprint, retaining reviewer/build gates.

### QA-09 — MEDIUM: per-agent usage completeness can hide a missing token report

Independent synthetic boundary: `PYTHONPATH=. timeout 30s .venv/bin/python
verification/qa_usage_probe.py`, harness exit 0. A partial job with `usage_reports:[{}]`
and a complete same-agent job yielded job completeness `[false,true]` and project
completeness false, but **per_agent usage_complete true** and reported_phases=2.
Actual observed total 10 remains a partial total; its completeness label is false.
Evidence: `docs/evidence/qa-usage-probe.json`. This is synthetic persisted usage data,
not an actual model/billing record.

Required correction: complete-report counting must require actual input and output
fields for each relevant phase/turn; partial/unknown reports must propagate to the
agent completeness flag without inventing a zero or discarding observed totals.

### QA-10 — HIGH: nested artifact path excludes its entire source ancestor

`source_fingerprint` used `artifact_path.split('/')[0]` as an excluded directory name.
With the legitimate nested output setting `src/dist`, changing `src/main.py` did not
change source identity. Build/test/review/approval source checks could therefore reuse
evidence after actual source edits outside the configured artifact subtree.

### QA-11 — HIGH: unframed path/content concatenation has structural collisions

Source and artifact hashes concatenated path bytes and content without recording field
lengths or other unambiguous framing. A file named `a` containing `bc` and a file named
`ab` containing `c` generated the same source digest. The same rename/content change
also generated an identical artifact digest while a constant `index.html` remained.
This does not require a SHA-256 attack: the serialized input byte stream is identical.

Independent command for both findings: `PYTHONPATH=. .venv/bin/python
verification/qa_source_identity_probe.py`, harness exit 0. All digests were available,
but nested source edit, source rename/content edit and artifact rename/content edit
were all undetected. Evidence: `docs/evidence/qa-source-identity-probe.json`. Only QA
temporary files were used; no model, credential or external project was accessed.

Required corrections: exact relative artifact-subtree exclusion rather than a broad
ancestor/name exclusion, and explicit path/content framing or fixed-size per-file hash
framing. Old evidence must fail safe after identity format changes rather than being
silently accepted for new verification/deploy actions.

The additional review batch contains QA-07/08/09 plus QA-10/11, identified while the
last permitted rework loop was still open. All were sent to the PM for loop 2 overall.
No open defect is closed solely on a developer claim. Further material failures after
that loop must be reported as blockers rather than triggering an unbounded repair cycle.

## Final independent retest after automatic loop 2

All QA-07..11 reproduced paths were independently rechecked on the stabilized code:

| Result | Command / evidence | Observed fixed behavior |
| --- | --- | --- |
| PASS | `PYTHONPATH=. timeout 30s .venv/bin/python verification/qa_lock_race_probe.py`, exit 0 | Source remains unchanged during pending approved action; competing job remains queued until the Git operation releases the claim. |
| PASS | `PYTHONPATH=. .venv/bin/python verification/qa_source_identity_probe.py`, exit 0 | Nested source edit, source rename/content change and artifact rename/content change are all detected; all digests available. |
| PASS | `PYTHONPATH=. timeout 30s .venv/bin/python verification/qa_usage_probe.py`, exit 0 | Partial job and agent remain incomplete; reported_phases=1 of 2; observed input total 10 is retained without inventing missing tokens. |
| PASS | Original FIFO, API credential/role and thumbnail-WebSocket probes, each exit 0 | FIFO returns None promptly; credential leak=false; reviewer read-only; forbidden listener handshakes=0 while real capture returns 200. |
| PASS | `timeout 90s .venv/bin/python -m pytest tests verification/test_legacy_cli.py -q`, exit 0 | **42 passed in 11.69s** (40 backend + 2 original CLI), one unchanged Starlette httpx deprecation warning. |
| PASS | Independent `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build`, cwd `frontend`, exit 0 | Latest additive modules typecheck and build; Webpack compile 2.7s, routes generated. |

The additional regression suite verifies exact required-profile orchestration evidence
and rejects stale phases; partial/empty/invalid usage stays incomplete; nested output
paths exclude only the exact artifact subtree; the v2 framed digest distinguishes
structural path/content changes. Legacy review/build/test/approval history is preserved
as historical data and surfaced as REVERIFY_REQUIRED/invalidated, not silently upgraded.
Independent negative probes' initial evidence is retained under `qa-*-initial.json`.

The mutation claim is now acquired before source-bound awaits and uses ownership tokens
shared by jobs, settings, editor, terminal and operations; rejected nested/foreign claims
cannot release another actor's lock. This closes QA-07's scheduling reproduction, but
does not fix the distinct parent-Git repository identity defect described next.

## QA-12 — Historical HIGH; corrected in the user-authorized Git-boundary work

Locations: `backend/projects.py` `git_info`/`git`, `backend/main.py` Git read/write
endpoints and project registration/repository identity. Registered source-root containment
does not establish that the Git worktree root equals that project root. Git executed
with a child `cwd` walks upward to its ancestor repository; canonical child source paths
and separate per-app locks do not constrain that Git repository's scope.

Independent command: `PYTHONPATH=. timeout 30s .venv/bin/python
verification/qa_git_root_probe.py`, harness exit 0. A QA-owned parent Git repository
contained two directory-only children, both separately registered (201). Child A had no
own `.git`; its Git status exposed child B's changed path. After an exact approval scoped
to child A, its branch endpoint returned HTTP 200/succeeded and actually created the
branch in the parent repository. Evidence: `docs/evidence/qa-git-root-probe.json`.
No existing repository, secret, model or remote was touched.

Impact: Git history/remotes/status can cross the registered project boundary; branch,
commit/pull/push authority can target a parent repository, and two child registrations
can operate under separate locks against that same repository. An App Studio workspace
without an independent `.git` is a realistic instance of this topology. A safe file API
and exact child-source hash do not prevent this independent Git-root violation.

Required next design/repair: determine actual worktree/repository identity using safe
Git discovery; require an exact registered-root match for writes or implement an explicit
shared-repository ownership/approval model. Read views must disclose/bound the actual
repository scope without leaking sibling metadata. Failure must be explicit and preserve
sources; nested registered roots must never acquire unadvertised parent Git authority.

The PM was notified immediately. Automatic repair loops are exhausted. Root `AGENTS.md`
states: **“자동 수정 루프 최대 2회 후 PM이 블로커 보고.”** QA has not modified implementation
or initiated a third loop. This open defect must remain a release blocker and be reported
to the user before any further repair/review cycle is authorized or otherwise resolved
through the project's explicit process.

## Current implementation/verification update beyond the first snapshot

| Area | Current verified scope / remaining boundary |
| --- | --- |
| Actual AI engine | PM recorded real inherited-model edit, assertion, readonly review, project-bound resume and full orchestration with three AI phases plus actual test phase. Process/usage evidence is real; operator QA approval remains separate. Pre-v2 records remain historical and are not trusted by new v2 deploy gates. |
| Public GitHub read/clone | PM `github-results.json` PASS: actual public branch discovery, clone, registration, read-only defaults and authenticated public PR listing. No push/comment/PR/account mutation. Private authorization matrix remains NOT TESTED. This does not resolve QA-12. |
| Docker build | PM `docker-results.json` and actual job PASS: uniquely owned FROM scratch + COPY image build/inspect, no pull, RUN, container start or production deployment. Dedicated remote/container deployment and shared-daemon resource attribution are not proven. |
| Core browser | PM 10 real core flows PASS, no page errors; QA real failed-Git UI probe PASS. |
| Additive browser | PM five real profile/compare/scoped-model confirmation-and-restore/environment/resource-ledger flows PASS, no page errors. Scoped model configuration tests do not claim actual alternate-provider/fallback execution. |
| Development vs local operations | Separate slots/ports, independent start/stop/health and actual concurrent development/local deployment are implemented and verified by regression plus PM additive live evidence. The earlier shared-slot limitation is superseded. |
| Test profiles / evidence | Five configured categories, Docker profile, two-run comparison, required exact-source profiles and orchestration phase recognition verified. Generic configured commands do not imply invented test counts or binary security guarantees. |
| Images / Spring / metrics | Full bounded raster decoding/metadata stripping and dev/prod custom image slots verified. Spring command discovery is verified, actual Spring runtime is not. Real managed CPU/RSS samples and per-phase/per-agent reported usage are verified; missing GPU/provider billing remains unknown, not guessed. |
| Current v2 local deployment | PM is rerunning actual two-version local deploy/rollback with fresh v2 test/build/readonly-review evidence; see the final integration report for the completed run. No production approval is implied. |
| Still unsupported / incomplete | Persistent PTY reattachment; full web commercialization approval-gate management/automatic new-project planning progression; remote production screenshot adapter; Development/Staging/Production/existing remote pipeline and container deployment/rollback adapters; PR creation/merge. Hostile multi-user/RBAC/TLS/cgroup isolation is outside this local release boundary. |

The implementation is a substantial functional local platform with actual engine and
process integration, rather than a frontend mock. Its successful flows and closed
findings do not justify a whole-requirement completion declaration or conceal QA-12.

## Final consolidation — user-authorized Git correction

This section is **PM integration**, not a fabricated successful final agent response.
The user explicitly approved the scoped additional correction. Backend and necessary
Git UI changes were implemented without external source/configuration/remote writes.
The same guard's dotted Git-configuration feedback was completed before acceptance;
Python INI parsing was replaced by Git-native parsing of sealed validated snapshots,
with includes disabled and bounded execution. No new model call was needed.

| Result | Actor / command or artifact | Observation |
| --- | --- | --- |
| PASS | Developer final regression, exit 0 | 70 tests, 18.37s; compile/API import pass. |
| PASS | PM `timeout 120s .venv/bin/python -m pytest tests verification/test_legacy_cli.py -q && .venv/bin/python -m compileall -q backend`, exit 0 | 70 tests, 18.77s, one existing Starlette/httpx deprecation warning. |
| PASS | Completed independent `qa-git-root-probe.json` | Child registration/file access retained; Git unavailable; approval 422, sibling disclosure=false, parent branch creation=false. |
| PASS | Completed independent `qa-git-helper-probe.json` | The original valid dotted-filter reproduction no longer executes the helper during read-only registration or Git reads. Initial vulnerable result preserved separately. |
| PASS | Completed independent `qa-git-boundary-probe.json` | Real owned branch and commit succeed, benign global author preserved, foreign branch/helper execution=false, changed identity returns409; all eleven unsupported metadata cases blocked. |
| PASS | PM actual HTTP `git_boundary_live_check.py`, exit 0 | Both children remain contained and cannot mutate the parent; normal owned Git approved branch succeeds; environment redirect rejected422. |
| PASS | PM actual Chromium `git_boundary_browser_check.py`, exit 0 | Blocked Git UI has no mutation/PR controls, contained editor works, owned browser-approved branch actually succeeds; page_errors empty. |
| BLOCKED | Independent agent final response/report, two failed turns | Provider security-content filter interrupted completion. No successful final sign-off is inferred from a failed turn. Existing execution artifacts are integrated separately above. |

Implementation/evidence hashes and exact distinction between developer, completed
independent artifacts and PM checks: `evidence/qa12-verification-summary.json`.
The retained independent Git artifacts were written after the final implementation
snapshot. Source/approval fingerprint v2 and model settings were not changed.

The original QA-12 reproduction and the same-guard filter reproduction are corrected
in the observed regression scope. Full product/release acceptance is still incomplete:
linked/shared worktrees are explicitly unsupported, broader feature gaps remain, and
the final independent agent reporting step was blocked. No production approval, remote
push or full hostile multi-user security guarantee is granted by this consolidation.

## 과거 작업 응답 소급 적용 독립 검수

현재 변경 범위의 판정과 명령, 독립 ASGI·SQLite 근거는 [과거 작업 응답 소급 적용 독립 검수](job-history-qa.md)에 있다.
