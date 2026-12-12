# App Studio web client

Next.js App Router, React, TypeScript, Tailwind CSS, local Monaco and xterm. This client
uses the real FastAPI backend through same-origin `/api` rewrites; no demo API or mock
project data is included.

From this directory, with Node 20.9+:

```bash
npm ci --ignore-scripts
npm run typecheck
NEXT_TELEMETRY_DISABLED=1 npm run build
npm run dev
```

For normal full-stack use, run `python3 run.py` from the parent project directory.
Frontend binds `127.0.0.1:3000`; backend must bind `127.0.0.1:8765`. Log in using the
operator secret in the backend runtime directory's `admin-token` file. It is submitted
only to the login API, not retained in localStorage or a URL. Session cookies are
HttpOnly. A custom runtime data directory changes the token file location.

`npm run start` serves the previously built production client on loopback port 3000.
Monaco's official ESM module and its five editor/language worker entries are bundled
by Webpack into local application chunks. `loader.config({monaco})` supplies the local
module directly; no AMD loader, CDN or external font request is used.
`npm ci --ignore-scripts` intentionally skips dependency lifecycle scripts.

Webpack is selected explicitly for both dev and build. The installed Next.js 16.5.1
supports this compiler. This environment's Turbopack CSS transformer failed while
creating its internal process/port with `Operation not permitted`, including an
approved host execution attempt. The same application builds successfully using
Webpack; no security boundary or network restriction is changed.

Routes:

- `/apps`: actual project gallery, search, development/operations filters, favorites,
  archived projects and local/new/GitHub registration.
- `/apps/{id}`: overview with real roadmap checkboxes, metadata, commits and documents.
- `/apps/{id}/{develop|code|terminal|preview|agents|git|tests|deploy|logs|usage|settings}`:
  independent project workspaces. Unknown values are explicitly displayed as unknown.

Execution and editing permissions are off for new registrations. Settings uses JSON
argv arrays, not concatenated shell strings. Permission/network/trusted-host increases
require an explicit operator confirmation. Remote Git and local deploy/rollback
actions use a separate exact-target, single-use approval request and confirmation.
Error responses never produce a success notice. Mutations are not automatically
retried by the client.

`npm run test:e2e` runs the actual Python Playwright browser driver owned by the PM,
`../verification/browser_check.py`. It needs the full backend/frontend servers running
against **the isolated `data/verification` runtime**, matching installed Python
Playwright Chromium binaries under `data/browsers`, and real fixture IDs in
`docs/evidence/live-results.json`. Prepare those from the parent directory:

```bash
python3 run.py --data-dir data/verification
# In a second terminal, from the same parent directory:
.venv/bin/python verification/live_check.py --data-dir data/verification
cd frontend
npm run test:e2e
```

The live-check driver performs actual isolated process/Codex verification. Review its
requirements in the main guide. The browser driver registers a new isolated fixture,
edits its source through the real API, runs tests and manages preview/capture; do not
point it at normal project data. Missing servers/fixtures/browser capabilities fail
the command rather than producing a placeholder success. JavaScript Playwright test
runner dependencies are not needed for this Python driver.

ESLint/component-unit tests are currently not configured and are **NOT TESTED**.
`typecheck`, production build and the real browser driver are distinct checks; none
is labeled as a substitute lint pass.

The local application does not offer production deployment, remote PR creation/merge,
global model configuration changes, persistent PTY reconnection or a multi-user
security boundary. These limitations are visible in the relevant panels. See
`../docs/frontend.md`, `../docs/security.md` and the overall verification report for
feature-level completion and actual browser evidence.

Additional project configuration now includes test profiles, required pre-deploy
checks, a distinct Docker build argv, per-project role/model overrides with before/
after confirmation, and a gallery thumbnail environment. GitHub branch discovery and
PR **read** queries run only when explicitly requested; PR creation/merge are not
implemented. Agent retries preserve the original request and require an explicit
fallback choice. Real resource samples are shown only when the backend provides them.
Development preview and local deployment use separate managed runtime slots; each
deployment has its own stop control and current-versus-historical health observations.
