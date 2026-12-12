# Real local integration evidence

Date: 2026-12-13 KST. PM owns this report. All applications below are disposable
fixtures under this workspace's private `data/verification/`; no operating external
project, remote repository, production service, router or global model configuration
was intentionally changed. Existing Codex normal runtime session storage is separate
from platform source/configuration changes.

## Actual core scenarios

| Scenario | Result | Evidence / practical limit |
| --- | --- | --- |
| A existing local project | PASS | Real Next/FastAPI servers, browser login, local Git registration dialog, source preserved, analysis/card click/workspace/Git, search/themes. `evidence/browser-results.json`, gallery/workspace screenshots. |
| B AI development | PASS within fixture scope | Backend called installed inherited Codex, changed calc.py, ran real assertions, retained JSONL/session/diff and performed a separate readonly qa_reviewer run. `evidence/actual-ai-job.json`, `actual-review-job.json`, `live-results.json`. Initial reviewer correctly reported missing persistent tests and BLOCKED release; durable tests/fixture scope were then added and new reviews saved under `deploy-review-one.json`/`deploy-review-two.json`. Process exit 0 was never itself treated as release QA. |
| C actual app runtime | PASS | Two actual sandbox-managed Python HTTP servers, real ports, iframe, health, manual/automatic Playwright capture, stop/restart, port collision 409. `live-results.json`, `browser-results.json`, `preview.png`. |
| D project isolation/restart | PASS named checks | Two roots, project-bound jobs/sessions/logs, ETag409 and path/symlink403, distinct ports, preserved registrations/events/AI session; actual running child became interrupted after a graceful launcher restart, previews stopped, deployment records reconciled. `restart-results.json`. Forced power-loss and orphaned AI-child reconciliation NOT TESTED. |
| E isolated local deployment | PASS | Actual test/build/reviewer evidence, fixture operator approval workflow, ONE and TWO static versions, real HTTP health/content, consumed approval replay403, rollback restored ONE body. `deploy-results.json`. This is not production approval and the test harness is not represented as a human signing off the platform release. |

Additional M3 verification: `.venv/bin/python verification/resume_check.py` exited0.
It resumed the actual recorded readonly Codex session in the same registered project,
closed the initiating HTTP client while the backend continued, then observed success
from a new authenticated client. The CLI session UUID stayed the same, exit_code0,
and actual `changed_files` was empty. Evidence: `actual-resume-job.json`.

All successful commands below exited 0, unless a specific expected HTTP failure is
being asserted. The server was bound to 127.0.0.1:3000 and 127.0.0.1:8765, with
`STUDIO_DATA_DIR=data/verification`, separate from the operator's eventual runtime DB.

```bash
.venv/bin/python verification/live_check.py --data-dir data/verification --skip-browser --ai
.venv/bin/python verification/browser_check.py
.venv/bin/python verification/deploy_check.py
.venv/bin/python verification/restart_check.py prepare
# Gracefully stopped/restarted only the managed App Studio launcher between stages.
.venv/bin/python verification/restart_check.py verify
```

These are actual host runs through the approved execution path: the outer command
sandbox cannot perform the required loopback/namespace/browser operations. The app's
own default bubblewrap policy remained enabled for its test/build/dev/PTY fixtures.
Independent TestClient tests explicitly using trusted mode do not replace these
real sandbox checks. See `docs/qa.md` for independent verification and fixed findings.

## Corrections made during verification

- Initial verifier expected 201 instead of actual async queue202; verifier corrected.
- Playwright 1.66 required Chromium1259, but prior machine cache was1248. Matching
  binaries installed under ignored project `data/browsers/`; real capture then passed.
- Search empty-state wording and card navigation timing initially mismatched test
  selectors; corrected without relaxing the product acceptance condition.
- Actual Monaco AMD CSS contribution error prevented editing. Replaced with official
  locally bundled ESM and workers; subsequent real edit/save and all browser flows pass.
- Deployment itself succeeded, but consumed-approval replay correctly returned403
  while the verifier expected409. Persisted deployment/approval history was checked
  before repeating; the verifier now asserts the actual permission-denial policy.
- Initial vulnerability probes are preserved with `-initial` names. Independent
  retest confirms FIFO no-hang, URL credential masking, readonly role and thumbnail
  cross-port WebSocket blocking, alongside the complete regression suite.

## Completion boundary

Passing A–E validates the implemented core. It does not complete every feature in
WEB-M0..M9. `api-additions.md` tracks continuing work for separate dev/deploy runtimes,
test profiles, explicit project model/fallback settings, measured per-agent/resources,
Git read integrations and environment-specific images. External GitHub/Docker/remote
production, persistent terminal reattachment and other outstanding items remain
individually listed in implementation/QA reports. No mock completes those features.

The repository had no commits at the initial snapshot. A new untracked root Makefile
appeared during the session with unattributed ownership; it was read and preserved,
not adopted, executed or reverted by the PM. Source-change claims are limited to our
assigned workspace edits and direct CLI regression evidence, not an unavailable
baseline-commit hash comparison.

## Additive and final-version evidence

`extended-results.json` reports actual test profiles/comparison/CPU-RSS samples,
scoped model storage/isolation and inheritance restoration, real branch reads,
per-environment full image decoding, and simultaneous independent development/local
 deployment control. The actual multi-phase CLI run is in `actual-orchestration-job.json`;
its separate AI phases retained usage and the real calculator regression exited0.
`extended-browser-results.json` adds five actual UI flows without page errors.

`github-results.json`: actual public `octocat/Hello-World` branch discovery (3 heads),
master clone/registration/Git evidence and authenticated CLI PR read (30 records).
No remote write occurred. Public repository metadata was checked through the connected
GitHub reader before this local adapter test. Source: https://github.com/octocat/Hello-World

`docker-results.json`/`actual-docker-job.json`: actual Docker build profile and local
image inspection. FROM scratch + COPY only; no external image pull, RUN, container
start or production deployment. Fixture trusted execution was explicitly granted for
this bounded check and revoked afterward. The shared daemon is not attributed to the
Docker CLI child's resource usage.

The final `deploy-results.json` was regenerated after the v2 fingerprint migration,
with fresh test/build/actual readonly reviews, two actual local versions and rollback.
The development process stayed alive on its own port. Earlier v1 E evidence is retained
as `deploy-results-v1-historical.json` and cannot authorize new v2 deployments.
`browser-results.json` was also rerun on the final v2 UI/backend and all ten flows passed.

New independent Git ancestor-boundary defect QA-12 is OPEN and blocks full acceptance.
The two automatic rework loops are exhausted; explicit additional authorization is
pending. These successful fixtures all owned their own Git root and do not refute
QA-12. See `FINAL-REPORT.md` and `qa.md`; no unapproved third fix was applied.
