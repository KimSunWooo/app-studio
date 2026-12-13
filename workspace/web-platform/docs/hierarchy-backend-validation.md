# HIER backend QA rework round 1 — 2026-12-13

**Developer target and full regression PASS; independent re-QA NOT TESTED.**
This is the first of the PM-authorized two automatic QA rework rounds. The triggering
independent findings HIER-QA-01/02/03 and original failures remain in
[hierarchy-qa.md](hierarchy-qa.md). The developer did not modify that report or
`verification/qa_hierarchy_probe.py`.

Changes are limited to `backend/hierarchy.py`, `backend/adapters.py`,
`tests/test_hierarchy.py`, and `tests/test_backend.py`, plus this report/evidence and
the short backend operation summary. Existing PM/frontend changes are preserved.

- Sync adopts native completion only for the current PROJECT_NATIVE configuration
  generation, mode, adapter and contract. Existing persisted tasks without the newly
  explicit adapter field retain compatibility through their existing generation and
  contract binding. Child/master source, scope and reciprocal ownership must agree.
- Cancellation records durable consent withdrawal. Prepared handoffs stay CANCELLED
  on repeated sync. Other cancelled handoffs stay NEEDS_REVIEW because native child/
  lease cancellation is still unsupported. Cancelled tasks cannot resume; an operator
  must resolve ownership and create a newly approved task.
- A failed/stale/cancelled sync clears `verification.complete`, PASS quality flags,
  `completed_at`, and accepted Reviewer quality on usage rows. Child cancellation
  immediately demotes a previously completed master. Master completion checks current
  generation and child bindings and respects master cancellation. Immutable measured
  token observations remain accountable and parent envelopes add no usage.
- Configure checks types before hash/set membership or version equality (including
  rejecting boolean/float configuration versions). Malformed mode, mapping, adapter,
  contract, workflow, difficulty, parent ID and path-list types return 422. Existing
  stale-version/contract mismatches retain 409 and unsafe path policy retains 403.

API paths and authentication/Origin requirements are unchanged. PUT
`/api/apps/{id}/orchestration` and POST `/plan`/`/tasks` reject malformed typed fields
without creating jobs/tasks or changing configuration. POST `/tasks/{task}/sync`
returns STALE for old approvals and preserves cancellation; `/resume` rejects a
cancelled handoff with 409. Native-only sync/resume on Studio master envelopes is
409. See [hierarchy-api.md](hierarchy-api.md) for the existing API contract.

Working directory: `workspace/web-platform`.

```bash
timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_hierarchy.py tests/test_usage_ledger.py tests/test_comparisons.py verification/qa_hierarchy_probe.py -o faulthandler_timeout=25
timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=40
```

| Status | Check | Observed result | Evidence |
| --- | --- | --- | --- |
| PASS | Developer target plus unchanged independent QA probes | 100 passed, pytest exit 0, 2.58s | [target log](evidence/hierarchy-backend-fix1-target.log), [command/time/hash metadata](evidence/hierarchy-backend-fix1-target.json) |
| PASS | Full regression, approved host | 218 passed, 2 warnings, pytest/process exit 0, 69.33s | [regression log](evidence/hierarchy-backend-fix1-regression-host.log), [metadata](evidence/hierarchy-backend-fix1-regression-host.json) |
| NOT TESTED | Independent re-QA after this correction | PM must recall the separate QA role | Existing QA finding history preserved |

The 30 new service cases cover malformed types, repeated stale/cancelled sync,
mode changes, resume rejection, parent demotion, quality-flag clearing after saved
record loss/source delta/SHA/contract changes, and retaining the known 24 synthetic
tokens after invalidation. The HTTP case exercises actual ASGI 422 responses and
zero persisted jobs/tasks/config changes. Existing current-generation external
completion, immutable hash/session/source checks, ledger and comparison cases remain
in the target suite. All native records and usage values are synthetic test fixtures;
these results do not prove product model/native compatibility or cost savings.

The host run uses the existing approved full-regression command after the restricted
AnyIO/TestClient startup failure documented below. This round did not change runtime
permissions, dependencies, services or globals. No model/native command, original
Portfolio/AWS/production write, Git publication, or paid API was performed. Source
hashes before the round are in [source-before](evidence/hierarchy-backend-fix1-source-before.json).
Final per-file hashes and test status are in [source-final](evidence/hierarchy-backend-fix1-source-final.json)
and [fix summary](evidence/hierarchy-backend-fix1-summary.json). Both test runs retained
identical pre/post source hashes, including the untouched QA probe. Existing warning
types remain unchanged; no assertion was relaxed to hide a failure.
The running PM development backend must be restarted to load the changed Python
modules before PM API/native fixture checks and separate independent QA.

Local development execution remains the existing `python3 run.py --production
--backend-port 19765 --frontend-port 14000 --data-dir <isolated-test-data-dir>`;
`--production` here selects the local built frontend, not an operational deployment.
PM owns its existing process and data directory; this developer started no service.
Existing secret separation, trusted native gate, timeouts/rework limits and restart
recovery remain in force; hard token/cost quotas remain unsupported. After a backend
restart, native interrupted ownership still requires explicit inspection; no retry
or result/next record is created by sync.

---

## Historical pre-QA validation (unchanged snapshot before findings)

# HIER backend developer validation — 2026-12-13

**PASS_LOCAL_SCOPED**. User follow-up “계층형 오케스트레이션 검증 진행” authorized
the deferred offline tests and regression. This is developer verification; independent
QA and actual native/model execution are separate gates.

Source commit: `96575279ded22821e3a72bcc458ddb1c101f1a07`.
No backend or test source was changed: both test runs validated the existing snapshot.
The final source inventory covers 30 Python files under backend/tests and the two
regression probes. Its SHA-256 is
`7732ffd636e13be7065fe3cc372a309930c3b316cdbd5a1c1a15e8970b474242`.
Per-file hashes, commands, exits and original log hashes are in
[the evidence manifest](evidence/hierarchy-backend-validation-summary.json).

| Status | Execution | Exit | Observed result |
| --- | --- | --- | --- |
| PASS | Targeted hierarchy / usage ledger / comparisons, restricted sandbox | 0 | 62 passed, 1 warning, 1.38s |
| BLOCKED | Full regression, restricted sandbox | 124 | TestClient startup waited; 40s faulthandler trace preserved; 180s timeout ended execution before a test result |
| PASS | Same full regression, explicitly approved host execution | 0 | 187 passed, 2 warnings, 68.18s |

Working directory: `workspace/web-platform`.

```bash
timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_hierarchy.py tests/test_usage_ledger.py tests/test_comparisons.py -o faulthandler_timeout=25
timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=40
```

Logs: [targeted](evidence/hierarchy-backend-target-initial.log),
[restricted regression](evidence/hierarchy-backend-regression-initial.log),
[approved host regression](evidence/hierarchy-backend-regression-host.log).
Pytest durations are measured output. Start/end timestamps were not separately
captured; the manifest leaves those null and records log modification times explicitly.

The restricted run stalled in `TestClient.__enter__`, `AnyIO.start_task_soon`, and
the event-loop portal before its first result. The policy-required escalation was
requested and approved for the same command. The host run passed without changing
tests, permissions in the product, or dependencies. The restricted environment is
still BLOCKED; successful host execution does not establish its compatibility.

The passing targeted cases cover static adapter discovery, role precedence and
readonly reviewer constraints, mode/version/digest guards, native gate and ownership
collision checks, interrupted recovery, master/child binding, evidence tampering,
source/session-bound completion, usage UNKNOWN/partial/deduplication/export semantics,
and comparison quality gates. Full regression additionally exercises existing auth,
file/Git boundaries, temporary command processes, previews, autonomy/approval gates,
and the legacy CLI. Native executor calls and native evidence are synthetic fixtures;
their passing results do not prove actual Portfolio or model compatibility.

No functional failure required a code correction or new regression test. The two
reported warning types are the existing Starlette/httpx deprecation and an empty
pytest exception-message matcher. No assertion or package was changed to hide them.

API contract and operation remain in [hierarchy-api.md](hierarchy-api.md) and
[backend.md](backend.md): loopback-only development service, authenticated API with
Origin checks, private local SQLite/auth storage, allowlisted metadata and masked
exports. Native execution remains gated by trusted grants and fresh ownership
evidence; HTTP confirmation creates no grant. Timeout/job/rework limits remain in
place; hard token/cost quotas remain unsupported. Restart preserves interrupted
ownership for explicit recovery. No new server, secret, paid API or dependency was
introduced for this validation.

NOT TESTED by this developer: actual native/model calls, benchmark execution,
frontend/browser, independent QA, remote/production operation. Subprocess tests used
isolated temporary fixture roots; real Portfolio, AWS, global settings, Git publication
and existing service processes were untouched. Both bounded test command sessions
have exited; no development service was started by this agent.

Next: PM-owned isolated API/UI verification and separate independent QA against this
source snapshot. Review fresh source fingerprints if implementation changes. Actual
native/model comparison requires its separately approved disposable fixture scope.
