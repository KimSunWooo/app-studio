# Web frontend implementation report

Owner: mobile_developer acting on this explicitly authorized desktop-web task.
Scope: `frontend/**` excluding PM-owned `frontend/e2e/**` and `playwright.config.ts`.
No backend, project.json, STATE.md, global Codex, router or external source modifications.

## Implemented real integration

- Next App Router `/apps` and project-scoped workspace URLs, authenticated session
  gate, HttpOnly cookie login/logout, unknown/empty/loading/error/permission/conflict
  states, dark/light preference, keyboard-focus styles and responsive navigation.
- Actual gallery registrations and observations; search, separate development and
  operations filters, sorting, persistent favorites/archive actions, whole-card links,
  source-preserving local registration, new-project metadata and GitHub clone requests.
- Overview reads actual roadmap/STATE documents, checkbox-derived progress, Git commits
  and stored job history. No invented progress, project cards or operations metrics.
- Develop invokes actual role/AI/orchestration/review jobs, project session continuation,
  persistent queue, SSE notifications plus durable polling, output/exit code/session/
  changed-file evidence, cancellation. Completed reviews expose an explicit human
  evidence attestation form; process success never becomes test PASS automatically.
- Code tree, bounded project code search, local Monaco, explicit plain-text fallback,
  syntax highlighting, ETag save, dirty-navigation confirmation, readonly/active-task
  lock indication and Git diff. External-file conflicts preserve the current draft.
- Real authenticated xterm WebSocket PTY with input/resize/output, connection/error/
  close states and explicit start/stop. It describes the configured isolation policy.
- Real preview start/stop/restart, observed URL/port/PID/health/output, safe HTTP(S)
  iframe/new tab, manual thumbnail capture and raw image upload, cached gallery images.
- Actual role list and inheritance settings, role-specific execution; Git status/diff/
  remotes/commits/conflicts and gated branch/checkout/commit/pull/push requests.
- Actual tests/build/reviewer job execution and stored histories with exit codes.
  Local deployment history/health/version and exact deploy/rollback approval flows.
- Durable log query/filter/download/SSE, measured tokens/duration/failure/resource
  ledger, explicit unknown costs/subscription/GPU metrics.
- Settings: basic metadata, JSON argv, port and preview URLs, artifact path, timeout/
  memory/process limits, execution permissions, bubblewrap/trusted policy, network and
  orchestration opt-in, write-only secret environment replacement, archive/unregister.

## Deliberate partial / unsupported states

These are not completed by having a screen:

- New project scaffolding does not automatically run planning/design agents; users
  execute the actual roles through Develop after creating the workspace.
- GitHub registration accepts a branch name and now provides explicit real remote
  branch lookup/selection. Git offers an explicit real PR read action. External lookup,
  clone and authenticated PR reads now have actual public-repository PASS evidence
  in `docs/evidence/github-results.json` (three heads, real clone/commit and 30 PRs);
  no mock list is supplied. PR creation/merge remain unsupported.
- Global model/reasoning/fallback files remain untouched. Project-specific overrides
  now have an explicit before/after confirmation and save flow; effective role/model
  source is read from `/api/apps/{id}/agents`. Fallback requires an explicit retry
  choice and is not automatic.
- Closing a terminal ends that managed session. Reconnection creates a new PTY; durable
  PTY reconnection is not implemented. Browser-independent AI jobs remain durable.
- File version browsing uses Git history/diff; restoring non-Git edit snapshots is not
  implemented. File create/delete UI is not offered; AI can make approved source changes.
- Production/development/staging deployment adapters beyond the isolated local static
  artifact adapter are blocked. Docker now has a separate configured build profile;
  actual `FROM scratch` + `COPY` Docker image build now has PASS evidence in
  `docs/evidence/docker-results.json`; container startup, image pull, RUN steps and
  production deployment are outside that verification.
- Production remote thumbnail capture is unsupported; Development captures and custom
  image upload work only when the actual backend/browser capability succeeds.
- Unknown token/cost/GPU/per-process metrics remain unknown. Actual per-agent tokens,
  retry ratio, process RSS/CPU samples/history and optional GPU samples are now displayed
  when returned by the backend. No API price conversion, subscription quota display or
  fabricated resource attribution.
- No configured ESLint command or separate component-unit suite; type/build and the
  PM's real browser integration tests provide current frontend verification.

## Verification

| Command / observation | Result | Exit | Evidence |
| --- | --- | --- | --- |
| `npm run typecheck` | PASS | 0 | TypeScript source and real route integration compile |
| `NEXT_TELEMETRY_DISABLED=1 npm run build` with initial Turbopack | BLOCKED | 1 | CSS transformer process/port bind denied (`Operation not permitted`), including approved host attempt |
| `NEXT_TELEMETRY_DISABLED=1 npm run build -- --webpack` | PASS | 0 | Compiled; TypeScript; four generated routes and dynamic project catch-all |
| package scripts switched to supported `--webpack`; `npm run typecheck` and `npm run build` | PASS | 0 | Repeat after integration/permission/approval fixes |
| PM actual browser login/gallery screenshot | PASS, reported by PM | 0 | `docs/evidence/login.png` and PM browser report |
| PM initial search-empty locator | FAIL test locator, rendered UI valid | 1 | Expected text differed from actual `조건에 맞는 프로젝트가 없습니다`; no page errors; PM adapting locator |
| Initial packaged Monaco AMD loader | FAIL | — | Actual browser css contribution helper globals collided; replaced with official ESM modules and local Webpack workers, no further dependency change for this correction |
| Actual browser regression after ESM fix (10 flows) | PASS | 0 | `docs/evidence/browser-results.json`: login/search/local UI registration/source preservation/card navigation/themes/local Monaco/ETag save/test job reload/iframe capture/stop/all routes/760px no overflow; `page_errors: []` |
| Lint/component unit tests | NOT TESTED | — | Not configured; do not report as PASS |

Final UI test outcomes, security verdict and release blockers are owned by the PM and
independent reviewer. This report is implementation evidence, not a blanket WEB-M9
completion declaration. Assets: custom CSS, system fonts and installed lucide icons;
no copied third-party application assets or external CDN execution.

## Independent QA rework loop 1

Git operations now inspect both returned process status and exit code before showing
success; failed Git output remains visible. Local deploy and rollback inspect actual
record status and a positive health observation, even for HTTP 2xx responses. Approval
parameters bind the exact operation and are consumed once; execution failure does not
automatically retry an operation or reuse its approval.

Monaco changed from the installed package's failing AMD distribution to the official
ESM module with locally bundled editor, CSS, HTML, JSON and TypeScript web workers.
No CDN, mock editor or plaintext-only completion claim is used. The PM confirmed actual ESM Monaco rendering and full browser regression PASS (exit 0)
in `docs/evidence/browser-results.json`, with no page errors. Independent security
review remains separate from browser success.

Official integration references consulted for the ESM correction:
- https://github.com/microsoft/monaco-editor/blob/main/docs/integrate-esm.md
- https://github.com/suren-atoyan/monaco-react#loader-config

Final installed editor package is `monaco-editor@0.53.0` (resolved peer of
`@monaco-editor/react@4.7.0`, `npm ls monaco-editor` exit 0). Final ESM production
build compiled successfully in 10.5 seconds with TypeScript/static page generation
PASS (combined `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build`, exit 0).
`test:e2e` now directly invokes the actual PM-owned Python Playwright browser driver,
not an empty JavaScript test suite. Its isolated fixture/server/browser prerequisites
are documented in `frontend/README.md`; unused JavaScript `@playwright/test` was
removed locally from the package and lockfile. Lint remains explicitly NOT TESTED.

## Additive WEB feature continuation (v1.1)

After the core A–E verification and first independent QA loop, the PM assigned the
remaining additive contract in `docs/api-additions.md`. This is new feature work;
earlier browser success is not reused as proof of these new behaviors.

New actual API integrations:

- Tests provides separate unit/integration/E2E/regression/static argv profiles,
  deploy-required profile configuration, selected-profile execution and actual two-run
  comparison of command/status/exit code/duration/output diff. No test counts are inferred.
- Settings exposes those same profiles and a separate Docker build argv. Standard and Docker builds are distinct job profiles. A real isolated Docker
  `FROM scratch` + `COPY` profile build has since passed; this does not establish
  container runtime or remote deployment verification.
- Project role overrides use a separate settings form to avoid overwriting a scoped
  model choice when unrelated general settings are saved. Each role supports model,
  reasoning and explicit fallback; blank inputs return to declaration/CLI inheritance.
  A confirmation dialog shows current/effective versus proposed settings before
  `confirm_permissions:true` is sent. No global TOML/router file is written.
- Agent cards expose actual model source and phase-aware activity. Role histories and
  job details show measured per-phase usage, model evidence and explicit failed-job
  retry/fallback controls. Original kind/role/prompt/profile are preserved; every retry
  creates a new job record, and the server enforces two descendants per root attempt.
- Usage now has per-agent token completeness, retry denominator, managed process
  RSS/CPU/child count/current samples/history/peak and optional GPU/VRAM observations,
  all with actual timestamps and explicit unknown/unavailable reasons.
- Local deployment UI separates development preview from deployment runtime, displays
  current status/PID/health observation versus last-known health, and exposes a stop
  action that targets only that deployment's owned runtime. Docker profile selection
  does not claim that an image was built.
- Git reads actual local/remote-tracking branches without automatic fetch. Remote PR
  queries and registration-time GitHub branch lookup execute only on explicit buttons;
  returned errors and unavailable authentication are shown without fake lists.
- Preview uploads/selects development versus production image slots. Gallery thumbnail
  environment is a stored project setting. Production remote capture remains unsupported.

The additional components are separated into readable modules (`test-profiles`,
`agent-settings`, `job-detail`, `job-extras`, `resource-usage`, `git-read`) rather than
adding new dependencies or extending the earlier long JSX lines. Actual additive browser verification now passes five flows in
`docs/evidence/extended-browser-results.json`, with no page errors. Independent QA
and milestone completion remain separate from implementation and browser success.

Additional v1.1 frontend verification: `npm run typecheck` PASS (exit 0) and
`NEXT_TELEMETRY_DISABLED=1 npm run build` PASS (exit 0, Webpack production build).
These checks cover all added modules and existing routes. Actual additive browser flows now have PASS evidence, as do the narrowly scoped
GitHub read/clone/PR and Docker build checks above. GPU availability remains unknown;
no GPU values or daemon resource attribution are inferred. The independent QA
decision remains owned by the PM/reviewer, not inferred from compilation.

## Final security verification notice correction (QA loop 2)

The backend invalidates older safety evidence without rewriting the historical
execution status, output or usage. Frontend changes are limited to that boundary:

- `REVERIFY_REQUIRED` displays as 검증 갱신 필요; invalidated approvals display as 승인 무효.
- A project notice appears only when the API returns `App.verification_notice`.
  Job details show a scoped notice only for an invalid reason or reverify state.
- Korean guidance explains that historical records are preserved, while fresh
  tests/build/read-only review and a new approval are needed before a new deployment.
  Internal fingerprint algorithm details are not surfaced in the product flow.
- Old review attestation forms are not rendered in the reverify state. A real
  Tests/review navigation link is offered instead of an action that would be rejected.
- Approval history uses actual returned status badges and explains that invalidated
  approvals cannot be reused. No retry, model run or global configuration change is
  triggered by viewing any notice.

Typecheck and production compilation are checked for this correction; the PM owns
final server reload and independent QA validation. Historical PASS evidence remains
historical and is not silently promoted to current deployment verification.

QA loop 2 notice correction: `npm run typecheck && NEXT_TELEMETRY_DISABLED=1 npm run build`
PASS (exit 0; Webpack compilation 3.3s, TypeScript 254ms, route generation complete).
No source changes followed that build.

## User-approved QA12 Git boundary correction

The PM assigned only the necessary frontend handling for the same explicitly
approved Git-boundary correction. The Git screen now distinguishes an actual
`available:false`/`blocked:true` response from a clean owned repository. It displays
a Korean standalone-repository explanation and the backend reason verbatim, without
suggesting that granting a project permission can expand the repository boundary.

Branch/PR panels are not mounted for an unavailable or unconfirmed repository.
Approval requests and execution are hidden/disabled and guarded in their handlers;
losing the confirmed boundary clears pending frontend approval selection. Project
file navigation remains available. A failed branch read does not render as an empty
branch list, and PR queries pause until that read is available again.

Git-specific HTTP 403/409 error messages retain the original response body and use
contextual headings without the generic Settings-only permission hint. The common
error component's default behavior for other screens is unchanged. No new setting,
background action, repository mutation or global configuration change was introduced.

The PM owns actual boundary-browser and independent QA evidence. Compilation is
reported separately and does not establish that unsupported Git layouts are safe.

QA12 frontend correction validation: `npm run typecheck &&
NEXT_TELEMETRY_DISABLED=1 npm run build` PASS (exit 0), including the final
branch-error/PR-read guard. No source changes follow this production build.
