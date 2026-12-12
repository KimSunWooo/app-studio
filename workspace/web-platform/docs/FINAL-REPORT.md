# App Studio Web implementation report

Status: **Approved Git correction implemented and verified; commit preparation ready with documented limitations. Full platform/release acceptance remains incomplete.**
The deliverable is a runnable local web application backed by actual SQLite, local
processes, Git and the installed Codex CLI. It is not a mock frontend. This report
does not declare every requested WEB feature complete.

## Implemented and actually verified

| Capability | Evidence |
| --- | --- |
| Project gallery, local registration, source-preserving analysis, per-project workspace, search/filter/favorite/archive/settings | Real API tests and actual browser registration/card/navigation/theme checks. |
| Persistent SQLite registry/jobs/events/audit/settings/approvals, per-project queue and mutation ownership, cancellation/timeout/restart | Independent regression; actual running child interrupted after managed restart, registry/log/AI session preserved. |
| Existing role TOMLs and Codex CLI reuse, model inheritance, code changes, tests, readonly review, session resume | Actual CLI edit/assert/reviewer; actual same-session resume after requester disconnect; raw JSONL and session retained. |
| Actual sequential planner/developer/test/reviewer orchestration | Real multi-phase run changed calc.py, configured assertions passed, three AI phases preserved reported usage, review remains NEEDS_REVIEW. |
| Monaco local ESM and workers, contained file tree/search/edit, ETag conflicts, Git diff, actual xterm PTY | Actual browser edit/save and authenticated PTY; path/traversal/symlink/hardlink/secret boundaries independently tested. |
| Managed development servers, ports, health, iframe, thumbnails/custom images | Two actual servers, collision denial, capture/stop/restart; full Pillow decode/normalization/metadata removal and separate environment images. |
| Development and local deployment independence | Actual simultaneous processes/ports, stopping either leaves the other running. |
| Git read/status/diff/history/branches, approved local/remote action adapter | Actual local Git; public remote branch discovery, clone registration and PR read succeeded without remote mutations. Ancestor/shared Git access now fails closed; see the correction and verification limits below. |
| Test profiles, required checks, real execution comparison, build and Docker profile | Actual unit/integration/static runs and result comparison; a real FROM-scratch/COPY-only Docker build and image inspection succeeded. No container deployment occurred. |
| Exact-source test/build/reviewer prerequisite, explicit one-use local deploy/rollback approvals, snapshot/health/history | Actual versions ONE/TWO and HTTP content rollback to ONE. Repeated with v2 fingerprints while independent development preview stayed alive. |
| Scoped explicit model/reasoning/fallback settings and retry interface | Browser before/after approval, project isolation and return to inheritance; no automatic fallback/model downgrade. A different fallback provider was not invoked. |
| Phase/agent reported usage, bounded actual CPU/RSS/process samples, optional GPU/VRAM adapter | Actual busy fixture yielded positive measured CPU/RSS; no invented API cost/subscription conversion. GPU availability remains hardware-dependent. |
| Authenticated HTTP/SSE/WS, Origin/Host policy, masked logs, source/artifact verification and approvals | Independent security probes and regression; legacy unsafe fingerprints invalidate verification rather than silently gaining trust. |

## Concrete verification results

- **PASS:** final developer and separate PM regressions **70 tests**, exit0. Earlier independent full-suite results and completed final independent probe artifacts are recorded separately in `qa.md`.
- **PASS:** frontend TypeScript and Next.js Webpack production build, exit0.
- **PASS:** final actual browser core **10 flows**, additional **5 flows**, no page errors.
- **PASS:** actual A–E core fixture scenarios; final v2 E includes two local versions,
  one-use approval replay denial, rollback content and independent development runtime.
- **PASS:** actual inherited Codex edit, readonly review, same-session resume and
  complete multi-phase orchestration with real tests. These are not fake subprocesses.
- **PASS:** actual public GitHub branch/clone/PR read and actual isolated Docker build.
- **PASS:** previously reported findings across two bounded rework loops were retested.
- **PASS:** the original Git ancestor-boundary and dotted-filter reproductions are blocked in completed independent artifacts and PM checks.
- **BLOCKED:** the independent agent final report/response step failed at the provider security filter; no successful final response is claimed.

Commands, exit codes, raw reports and screenshots: `docs/integration.md`,
`docs/qa.md`, `docs/evidence/`. Final OpenAPI schema: `docs/openapi.json`;
authenticated runtime schema: `/api/openapi.json`.

The full actual orchestration reported 253327 input tokens, 4252 output tokens and
176768 cached input tokens across its AI phases. These are provider-reported usage,
not a monetary API bill. No new paid API or service account was created.

## Approved Git correction and remaining verification limits

The user explicitly approved the scoped additional QA-12 correction. A centralized
Git ownership adapter now verifies standalone worktree/toplevel/Git/common-directory
identity, removes Git environment redirection, pins execution to owned descriptors,
binds repository identity to approvals, and suppresses unverified legacy Git metadata
in API responses without deleting raw history. Child directories remain registered for
contained file access while ancestor Git reads and mutations are blocked.

The independent review identified a dotted-configuration syntax gap in the same guard.
That feedback was completed using Git's native parser over sealed bounded snapshots
with includes disabled. The current independent probe artifacts show no helper execution,
no sibling disclosure and no parent branch creation. Actual owned branch/commit and
PM browser/API positive controls succeed. See `docs/qa.md` and
`docs/evidence/qa12-verification-summary.json` for actor-specific evidence.

The independent agent's final response was interrupted twice by a provider security
filter. Completed execution artifacts and separate PM checks are preserved; the failed
reporting step is not represented as a successful sign-off. Full remaining feature
acceptance and production release are not approved. This work did not commit, push,
change repository remotes or modify any operating service.

## Partial, missing or not verified

| Item | Accurate status |
| --- | --- |
| Full WEB-M0..M9 acceptance / commercial release | Incomplete: remaining feature scope and independent final-report step are not complete. No production release approval. |
| Git parent/shared worktree boundary | Original regression corrected. Standalone owned repositories supported; linked/shared/separate Git metadata, unsafe helpers and unverified legacy approvals are explicitly blocked. |
| Full legacy commercialization-stage approval UI | CLI gates preserved/read and ordinary non-build implementation guarded; complete web gate workflow missing. New-project scaffold remains a draft; roles are actually invoked through Develop. |
| Long-lived terminal reattachment / process recovery after power loss | Current authenticated PTY ends on disconnect; persisted AI jobs are separate. Graceful restart tested; forced-loss/orphaned AI-child recovery not verified. |
| Rich non-Git file-version restore | Edit metadata/hash history and Git history present; rich stored-content snapshot restore UI missing. |
| Remote Development/Staging/Production adapters and existing deployment pipelines | Not implemented; explicit BLOCKED response. Only isolated local static-artifact deployment was exercised. No real operating service was changed. |
| Production URL screenshot adapter | Missing. Development capture and production-specific custom-image storage work. |
| PR creation/merge and remote Git mutations | PR reads work. PR create/merge absent; push/pull adapters exist but no actual push/pull was performed. |
| Model override/fallback provider connectivity or prices | Settings/argv/isolation tested; actual alternate-provider invocation and authoritative API pricing not verified. Existing inherited model execution is verified. |
| GPU attribution / Docker daemon resources / quotas | Optional GPU observation works only if available. No invented per-project GPU attribution, shared-daemon accounting, cgroup CPU or disk quota guarantee. |
| Remote/multi-user hosting | Outside initial local execution scope; not authorized for external exposure. |
| ESLint / separate frontend component-unit suite | Not configured / NOT TESTED. TypeScript, build and real browser checks passed. |

## Run and resume

Install/run instructions: `README.md`, `frontend/README.md`. Typical local command:

```bash
cd /home/sw/DevSpace/app-studio/workspace/web-platform
python3 run.py --production
```

This uses the operator database `data/`, distinct from the disposable integration
database `data/verification/`. Login token is read locally from the selected data
directory's `admin-token` file; it is not printed in this report or committed.
This starts a local application and does not imply full release acceptance. The active
review server uses `--data-dir data/verification`, so its local login token is in that
selected directory. Tokens are never included in the report.

Continuation files: `STATE.md`, `project.json`, `ROADMAP.md`, `docs/qa.md`.
All source changes by this team are under `workspace/web-platform/`. Root repository
was unborn/untracked at baseline; a root Makefile appeared with unattributed ownership
and was preserved without execution/modification. Existing model/router configuration
was not edited; normal Codex authentication/session runtime writes are separate.

One tiny owned local Docker test image remains for inspection; its unique tag/ID are
in `docs/evidence/docker-results.json`. No base image was pulled, container started,
image pushed, account changed, payment made or external user contacted.

## GitHub commit readiness

Read-only checks confirm `origin` is connected and has no remote heads. Local branch
is `master` with no initial commit; GitHub repository default is `main`. Select the
intended initial branch when authorizing the actual commit/push. Candidate files and
secret/runtime exclusions are in `docs/COMMIT-READINESS.md`. No commit, branch rename,
staging or push was performed by this preparation task.
