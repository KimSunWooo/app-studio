# Autonomy backend implementation

Implementation uses `backend/autonomy.py` as a persistent coordinator over the existing Runner queue. It creates no subprocess executor. `autonomy` and `autonomy_documents` tables live in the existing SQLite WAL database. Eight internal documents and matching plan publish in one transaction; analysis never writes original documentation. APIs and errors follow `autonomy-api.md` and existing authentication, loopback Host/Origin checks.

## API use

1. Registration and existing app scanning create deterministic/unreviewed eight-document intake with evidence and UNKNOWN. `GET /api/apps/{id}/autonomy` reads saved state, without model execution.
2. Grant existing app ai permission explicitly through existing settings. `PATCH /api/apps/{id}/autonomy` with `{"settings":{"use_models":true},"confirmed":true}` activates read-only model analysis. `POST .../autonomy/analysis {"mode":"incremental","use_models":true}` requests it now. Model opt-in and ai permission are effective baseline inputs, so activating analysis runs once even with identical source; later identical effective inputs return unchanged with no job submission. Full still rescans evidence before no-op.
3. `GET .../autonomy/documents?version=N` returns immutable historical eight-document versions. `GET .../autonomy/roadmap` returns current version.
4. Edit DAG with `PUT .../autonomy/roadmap {"version":N,"confirmed":true,"tasks":[...]}`. Task required fields: `id`, `goal`, real `agent`, `dependencies:[]`, `expected_paths:["src/"]`, `acceptance:["concrete check"]`, `human_gate_required:false`. Status/evidence are reset to proposed/empty on edits; clients cannot manufacture completion. Paths are relative exact files or directories with trailing `/`, canonical and non-private; STATE.md/project.json remain reserved. Dependencies must exist and be acyclic. This edit does not approve execution.
5. Start with `POST .../autonomy/start {"confirmed":true,"plan_version":N,"task_ids":["task-id"],"limits":{"max_jobs":12,"max_runtime_seconds":3600,"max_reworks":2,"max_tokens":null,"max_cost":null}}`. Existing ai+execute+edit permissions, real configured test command(s), current baseline, project policy and orchestration opt-in remain required. Approval audit binds exact tasks/paths, plan, limits and checkpoint. No Git/deploy approval is created.
6. `POST .../autonomy/pause` finishes current job and stops successor submission. `/stop` cancels the owned active job. `/resume {"confirmed":true}` requires unchanged source/config/plan and a safe completed checkpoint; interrupted mutations require a new plan approval. Start, resume, each scheduler advance and the final submission boundary recheck current permissions and project-agent orchestration consent. Consent failure blocks progression and cancels only the active job owned by that run. Restart interrupts active analysis/run without resubmission.
7. `GET /api/runtime` returns backend_port/frontend_origin, authenticated. Environment config accepts loopback HTTP frontend origins and backend ports 1024..65535. Default remains 8765/3000.

## Model response contracts

All models use fresh existing CLI jobs and read-only sandbox, with actual inherited role model/reasoning declarations. No automatic fallback. Distinct `kind=analysis` prevents intake from satisfying code/deployment review. Structured data comes only from the last Codex `item.completed` / `agent_message` final text, parsed as JSON. Tool/log JSON is rejected.

- Inspector (`qa_reviewer`): `{"observations":[{"claim":"Observed entry point","evidence":["main.py"]}],"unknowns":["feature completeness"]}`. Evidence references must exist as bounded source paths or actual app job IDs.
- Architect (`product_planner`): `{"documents":{"PROJECT_CONTEXT":"...","ARCHITECTURE":"...","CURRENT_STATE":"...","ROADMAP":"...","DEVELOPMENT_HISTORY":"...","VERIFICATION":"...","TECHNICAL_DEBT":"...","NEXT_ACTION":"..."},"tasks":[...],"unknowns":[]}`. All eight bounded document strings cite source paths or UNKNOWN. Tasks satisfy the DAG schema above.
- Separate evidence Reviewer (`qa_reviewer`): `{"verdict":"PASS","findings":[],"evidence":["main.py"],"unknowns":[]}`. The prompt defines intake evidence accuracy as the verdict scope; missing product features and unexecuted release checks remain explicit product notes and document content. Unresolved intake claims remain unknowns. PASS requires concrete valid refs, no unknowns, no high findings, and three distinct observed CLI session IDs across the pipeline. Failure is BLOCKED; exit zero alone never passes.
- Automatic code reviewer (`kind=review`, `qa_reviewer`): same verdict/findings/evidence/unknowns plus `"acceptance_passed":["exact task acceptance text"]`. Every acceptance must match; review source/config must match real successful tests and implementation. Its session must differ from implementation. Optional `supplemental_checks` preserve checks outside the approved task/required test profiles; every supplied entry must have a nonempty check and `status:"NOT_TESTED"`. A supplemental PASS is rejected. Unknowns for acceptance evidence still prevent PASS. Runner verification remains NEEDS_REVIEW, never automatic human PASS. Task status becomes checks_passed only.

## Bounds and limitations

Bounded source/file snapshots, owned Git identity, configured commands, claims, per-project serialization/global two jobs, original process/memory/timeout controls are reused. Debounced scan defaults: interval 15 seconds, debounce 2 seconds. Analysis jobs do not recursively invalidate their own baseline; real test/review/development evidence does. Changed source during analysis is STALE. No destructive rollback on scope violations.

The configured artifact path is excluded as its exact root-relative file or subtree from document hashes, source/evidence snapshots, module lists and intake policy/roadmap discovery. Similar prefixes and matching basenames elsewhere remain source. Root documentation remains included unless that exact document is configured as the artifact. Artifact-only changes return unchanged without AI jobs; source documentation changes still invalidate analysis.

Hard monetary and token caps cannot be enforced by the current CLI, so specifying either blocks start rather than pretending a zero cost. Tokens are reported only when all AI jobs report complete usage. Actual currency cost is unknown. CPU and disk hard quotas are unsupported and capabilities explicitly report false. Jobs/runtime limits and at most two task reworks are enforced. Hard per-job timeout remains the existing configured Runner timeout; runtime overrun cancels the owned active job at the next scheduler tick.

Automatic completion does not cross human gates, legacy stage gates, commits/push/merge/deploy, account/payment or external communication boundaries. Source policy human gates stop conservatively; policy semantics cannot be proven from arbitrary prose. Derived roadmap edits are stored as new plan versions, while document versions describe the analysis generation they were published with. Active run is tied to the exact approved plan version.

## Verification

Developer tests and live-model integration results are recorded below after execution. Unit tests double only AI execution; configured test commands run actual local subprocesses. Such tests are not evidence that a live model was called.

Developer verification (2026-12-13, cwd `workspace/web-platform`):

- PASS `.venv/bin/python -m compileall -q backend` (exit 0).
- PASS `git diff --check -- backend tests/test_autonomy.py docs/autonomy-backend.md` (exit 0).
- PASS `.venv/bin/python -m pytest tests/test_backend.py tests/test_additions.py tests/test_concurrency.py tests/test_git_boundary.py tests/test_autonomy.py -q`: 95 passed, 47.07s, exit 0 (before independent QA edit-permission correction).
- PASS `.venv/bin/python -m pytest tests/test_autonomy.py -q`: latest 28 passed, 22.32s, exit 0. Includes deterministic intake/no original writes, no-change/full no-op, 8 documents/history, unsafe DAG/path/role rejection, explicit approval, cost hard-cap BLOCKED, actual configured test subprocesses and separate structured read-only review, unchanged human NEEDS_REVIEW, exact 3-job cap completion, path violation preservation, two reworks then stop, human gate, job/runtime caps, pause/stop/safe resume, read-only 3-role analysis with distinct observed sessions (AI doubled), source-change STALE, debounced coalescing, incomplete-source BLOCKED, restored state, custom-origin isolation and edit permission denial.
- Sandbox limitation: restricted TestClient run stalled inside AnyIO blocking portal before application entry. faulthandler captured this; the stalled runs were interrupted (exit 130), not counted as FAIL/PASS. Tests were rerun with formal host escalation and passed; there was no sandbox bypass.
- Live model calls, actual HTTP/browser/restart/backup integration and independent QA are owned/reported separately by PM. Developer test doubles are NOT TESTED evidence for live model execution.

Independent first QA correction: new autoprogress start/resume/advance now require explicit `ai`, `execute` and `edit` permissions; manual existing AI authorization is unchanged. A denial test verifies ai+execute without edit cannot submit any job. The successful fixture now explicitly grants edit. This correction is distinct from developer verification; independent re-probe is pending PM QA.

Completed run checkpoints retain immutable `approved_baseline` and approved task/scope snapshots; `run_history` exposes persisted task results/evidence even after a later model-generated plan replaces the current roadmap. Deterministic refresh preserves the current roadmap and task evidence. Only evidence whose real test/review source+execution fingerprints differ from current input becomes stale_checks. Operator plan edits bind a new plan version to the currently observed source/evidence/config. Original approval and checkpoint are separate.

Final developer regression after edit-permission correction: PASS `.venv/bin/python -m pytest tests/test_backend.py tests/test_additions.py tests/test_concurrency.py tests/test_git_boundary.py tests/test_autonomy.py -q`, 96 passed, 48.00s, exit 0. Source is frozen for PM live integration and independent QA re-probe.

Known scope enforcement boundary: analysis jobs use a real read-only Codex sandbox. Automatic implementation reuses the existing workspace-write Runner; expected paths are an instruction and an observed before/after guard. Out-of-scope changes stop automation and are retained for inspection, with no automatic destructive rollback. This is not a file-level write-denial sandbox. Immutable approval baseline, exact paths, job logs and separate code review remain necessary evidence.

## User-requested pause checkpoint (historical; superseded by resumed verification below)

User explicitly requested a temporary stop before resuming later. Final QA batch 2/2 is approved but NOT IMPLEMENTED: QA-AUTO-02 requires excluding only the configured artifact subtree from document/evidence baseline consistently with source_fingerprint; QA-AUTO-03 requires rechecking existing orchestration_opt_in policy at start/resume/advance. Code and the three independent safe probes were read for implementation context; no backend source or test files were changed in this batch, and no new test/model/process execution was started. Last command read `backend/projects.py` agents() (exit 0). This backend agent has no remaining owned running command sessions. Prior latest completed validation remains 96 tests PASS, exit 0, and 28 autonomy tests PASS, exit 0; these do not resolve the two outstanding QA findings. Resume from `verification/autonomy_qa_probe.py` plus the two changes above, then perform only PM-authorized verification and re-freeze. PM owns STATE.md/project.json updates and stopped the integration driver/launcher separately.

## Resumed final batch 2/2 — developer freeze, 2026-12-13

This section supersedes the historical pause and pre-correction 96-test snapshot. The source corrections and new boundary tests were saved before the daemon restarted. Recovery read the current authorization/state/QA records and checked host processes before restarting verification; no previous pytest or integration driver was active (`ps -u sw -o pid,ppid,etime,args | rg 'pytest|autonomy_(check|resume|qa)|run.py|uvicorn'`, exit 0, chunk `154509`, matches only the inspection command). No backend implementation was redone during recovery.

Completed corrections:

- QA-AUTO-02: configured artifact exact file/subtree is excluded consistently from analysis and baseline evidence. Tests cover `dist`, nested `build/out`, exact `generated.md` and `README.md`; similar prefixes and matching paths under `src/` remain included. Generated-only changes keep full analysis unchanged and submit zero AI jobs; actual documentation changes invalidate the baseline.
- QA-AUTO-03: common current-consent guard applies to start, resume, every phase advance and immediately before job submission. Existing project agent files are inspected even if cached analysis has not refreshed. Rejected consent blocks progression and cancels only the run-owned active job. Existing independent resume probe now rejects revoked consent rather than returning running.
- Model prompt scope clarifies evidence accuracy versus product/release readiness. Supplemental code-review checks remain NOT_TESTED; asserting supplemental PASS is rejected. Acceptance equality, concrete source refs, unknowns=[], real successful test evidence and distinct observed session requirements remain enforced. This is not evidence that an actual model accepted either prompt.

Verification commands ran from `workspace/web-platform`. Pytest used formal host escalation because the earlier restricted AnyIO TestClient hang was already established; `timeout` bounds each run. No new package or live model call was used.

| Command | Exit | Result |
| --- | --- | --- |
| `.venv/bin/python -m compileall -q backend` | 0 | PASS, chunk `02083a` |
| `git diff --check -- backend tests/test_autonomy.py docs/autonomy-backend.md` | 0 | PASS, chunks `02083a`, `bc31bf`, final documentation check `1033ea` |
| `timeout 120s env PYTHONPATH=tests .venv/bin/python -m pytest -q tests/test_autonomy.py verification/autonomy_qa_probe.py -o faulthandler_timeout=25` (first recovery run) | 1 | FAIL: 40 passed, 4 failed, 33.28s, chunk `a22119`; all three existing independent probes passed, failures were fixture assumptions described below |
| Same targeted command after fixture-only correction | 0 | PASS: 44 passed, 33.66s, chunks `39e149`, `c9c739` |
| `timeout 180s env PYTHONPATH=tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=40` | 0 | PASS: 121 passed, 59.83s, chunk `a3f1e6`; includes existing backend/concurrency/Git boundaries, autonomy, maintenance, original approval CLI and the three independent probes |

The initial recovery test failure was not hidden or converted into PASS. Recovery checkpoint fixture had not granted ai/execute/edit, so the new consent guard returned 403 before its expected incomplete-checkpoint 409. The fixture now grants those independent permissions and still verifies the incomplete checkpoint is rejected with 409, eight documents retained and no jobs resubmitted. Three new active-cancellation tests tried public settings PATCH during an owned active job; existing mutation claims correctly returned 409, so no consent revocation had actually occurred. Those tests now assert that public rejection first, then use explicit **administrative-state-unit-injection** directly in the isolated fixture store to simulate persisted revoked consent. They verify the defensive guard blocks and cancels the owned job for implementation/test/review without source mutation or successor jobs. They do not claim a user revoked consent through UI/API during an active job. No implementation change or third correction loop was performed.

One existing Starlette/httpx deprecation warning was reported; no dependency change was made. AI execution is doubled in these unit/probe tests; configured test commands are actual subprocesses. Live Inspector/Architect/Reviewer publication, actual autonomous development completion, browser UI actions, live restart and online backup/restore remain PM/independent-QA integration evidence, **NOT TESTED by this developer run**. The prior blocked live pipeline is not retroactively marked PASS.

Frozen source SHA-256:

```text
00138e0b12d98b67428b34a5520821cbffc9c6dfd88c0657078a713337498d3b  backend/autonomy.py
9cbf7174c238af3d6ccd9177a0902334bf4345b3d16a994f2dab74bc50daeb4e  backend/projects.py
7c69744f2945779f603579e4036a06ebb8836d0c3b546cf9452e1911854e06f4  tests/test_autonomy.py
```

Handoff: backend implementation/tests frozen; all owned test sessions completed. Recovery changed only `tests/test_autonomy.py` fixture premises and this document. PM may continue isolated 18765/13000 actual integration and independent QA against this snapshot. STATE.md/project.json, frontend files, user root Makefile deletion and next-env.d.ts edits were not changed by this recovery. No production deployment, external environment change, commit or push was performed. New critical findings after final batch 2/2 must be reported BLOCKED rather than starting a third automatic correction loop.

## QA04 user-directed registry follow-up — verification freeze, 2026-12-13

The latest STATE.md/project.json records a new user instruction to resume after PM disclosed QA04 and the exhausted automatic two-rework allowance. This authorizes one bounded registry-prompt correction and verification round. It does not erase the earlier blocked result or increase the automatic correction limit. The preceding 44-target/121-full results remain the pre-registry snapshot.

Implementation was already complete when this verification-only handoff began. The Architect now receives `name`, `description` and `source` from the existing effective `agents(app['path'], agent_overrides)` registry and must use an exact registry name. The added block is five physical source lines (the handoff called it six). No role, alias, model, fallback, validator or execution-policy change was made. Four added parameterized cases cover valid `backend_developer`, project role/model inheritance and override preservation, and rejection of `qa_engineer` and `code_reviewer`. They assert the unchanged nine-role registry, read-only analysis, existing three workflow roles, distinct sessions, unchanged source, and blocked publication without Reviewer for invalid roles.

Verification used formal host escalation because the previously established restricted AnyIO/TestClient hang remains applicable. Both commands completed within their timeout; no rerun or implementation/test correction was needed.

| Command (cwd `workspace/web-platform`) | Session / final chunk | Exit | Result |
| --- | --- | --- | --- |
| `timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_autonomy.py verification/autonomy_qa_probe.py -o faulthandler_timeout=25` | `37682` / `ccc86a` | 0 | PASS, 48 passed, 39.66s |
| `timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=40` | `43262` / `4d02ab` | 0 | PASS, 125 passed, 64.16s |
| `git diff --check -- backend tests/test_autonomy.py docs/autonomy-backend.md` | `67f521`, `49cc27` | 0 | PASS before and after final documentation append |

Each pytest run reported the same one existing Starlette/httpx deprecation warning; dependencies were unchanged. The full run includes existing permission, artifact/no-op, consent, source-change/stale, review and session boundaries, legacy CLI, backend/concurrency/Git boundaries and maintenance tests. AI execution is doubled: these results are **NOT TESTED** evidence for live model execution or live QA04 publication. PASS/unknown/reference/source/session validation remains byte-for-byte unchanged outside the added prompt block; no relaxation is inferred from successful tests.

Scope verification is PASS: these files are untracked relative to the repository base, so an empty ordinary `git diff` alone does not prove their scope. A read-only in-memory SHA-256 comparison removed only the new registry block and reproduced the exact prior `autonomy.py` freeze hash `00138e0b12d98b67428b34a5520821cbffc9c6dfd88c0657078a713337498d3b`. Removing only the new four-case test block reproduced the prior test hash `7c69744f2945779f603579e4036a06ebb8836d0c3b546cf9452e1911854e06f4` (chunk `678ee0`, exit 0). `backend/projects.py` remains unchanged from the prior recorded hash. Current freeze:

```text
250ca55beb6b762e9578f60466efb6561024c30f76822dce1a28b3f2cfe08e52  backend/autonomy.py
9cbf7174c238af3d6ccd9177a0902334bf4345b3d16a994f2dab74bc50daeb4e  backend/projects.py
fe2ae50995763034305ded4497e3eba85c819890d5b4d37bb93b46bec0994cb6  tests/test_autonomy.py
```

Handoff: this verifier changed only this document; no source, test premise, STATE.md/project.json or frontend edit was made. All owned test sessions completed. PM owns the separate live model/intake/no-op evidence and final acceptance; this verification does not resolve that live gate by itself. Existing servers, models, external projects, remote Git and EC2 were not changed.
