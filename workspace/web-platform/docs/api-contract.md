# HTTP contract v1 (frozen for frontend/backend implementation)

Base `/api`. JSON errors `{detail: string}`; IDs UUID strings. List endpoints return
plain arrays. Timestamps UTC ISO8601. Optional/unknown evidence is null, never invented.
Cookie session on all APIs except health/login; SSE uses cookie too. Backend 8765,
Next 3000 proxy. Authenticated `/api/openapi.json` is the detailed runtime OpenAPI spec.

## Authentication / global
- `GET /health` → `{status:"ok"}` (no paths/secrets)
- `POST /api/auth/login {token}` → `{authenticated:true}` + HttpOnly cookie
- `GET /api/auth/session` → `{authenticated:true}` or 401
- `POST /api/auth/logout` clears cookie
- `GET /api/system` → actual `{cpu_percent,memory_percent,memory_used,memory_total,gpu,active_jobs}`
- `GET /api/agents` → `[{name,description,instructions,model,reasoning,fallback,source}]`

## Applications
- `GET /api/apps` → App[]
- `POST /api/apps {name,path,description?,kind?}` register existing without modifying it
- `POST /api/apps/new {name,slug,description?,requirements?,stack?,platform?}` creates under owned data/projects
- `POST /api/apps/github {name,url,branch?}` https GitHub clone into owned projects (no token in url)
- `GET /api/github/status` → sanitized CLI auth availability, no credential
- `GET /api/apps/{id}` → App
- `PATCH /api/apps/{id}` updates name,description,favorite,archived,development_status,operations_status,settings
- `DELETE /api/apps/{id}` unregister only, never deletes source
- `GET /api/apps/{id}/overview` → `{app,git,roadmap,progress,recent_jobs,next_tasks,documents}`
- `GET /api/apps/{id}/analysis` → actual discovered commands/stack/ports/policies, unknown null

App fields: `{id,name,path,description,kind,stack:string[],favorite,archived,
 development_status,operations_status,branch,updated_at,last_deployed_at,
 active_job,progress:number|null,thumbnail_url:string|null,settings:Settings}`
Settings: `{dev_command:string[],build_command:string[],test_command:string[],port:number|null,
 preview_url:string|null,production_url:string|null,
 permissions:{edit:boolean,execute:boolean,ai:boolean,terminal:boolean,git_write:boolean,deploy:boolean},
 timeout_seconds:number}`. Permission grants need explicit UI confirmation, server audit.
Environment secrets are write-only, excluded from App/settings response.

## Jobs / develop / tests / build
- `GET /api/apps/{id}/jobs` → Job[]
- `POST /api/apps/{id}/jobs {kind,prompt?,agent?,session_id?,command?,approval_id?}` → Job
  kinds: `ai`, `orchestrate`, `test`, `build`, `review`; configured commands only for test/build.
- `GET /api/apps/{id}/jobs/{jobId}` → Job including persisted output/events, changed files and measured usage
- `POST /api/apps/{id}/jobs/{jobId}/cancel` → Job
- `GET /api/apps/{id}/events?after=0` → SSE of persisted events; refresh/reconnect replay
- `GET /api/apps/{id}/logs?q=` → sanitized persisted event[]
- `GET /api/apps/{id}/logs/download` → text attachment
- `GET /api/apps/{id}/usage` → measured tokens/duration/runs/failure; unavailable costs null

Job: `{id,app_id,kind,agent,prompt,status,created_at,started_at,finished_at,exit_code,
 output:string,session_id,changed_files,usage,error}`; terminal statuses
 `succeeded|failed|cancelled|interrupted|blocked`, plus queued/running.
SSE event data JSON `{id,app_id,job_id,type,data,created_at}`.

## Files / git
- `GET /api/apps/{id}/files?path=` → `[{path,name,type:"file"|"directory"}]`
- `GET /api/apps/{id}/file?path=` → `{path,content,etag,readonly}`
- `PUT /api/apps/{id}/file {path,content,etag}` → same; stale etag 409
- `GET /api/apps/{id}/search?q=` → bounded `[{path,line,text}]`
- `GET /api/apps/{id}/git` → `{branch,status,changed_files,log,remotes,diff,conflicts}`
- `POST /api/apps/{id}/git {action,branch?,message?,approval_id?}` → action result
  actions: branch,checkout,commit,pull,push. No force/reset/clean; remote writes require one-use approval.

## Preview / images / terminal
- `GET /api/apps/{id}/preview` → `{status,port,url,pid,healthy,output}`
- `POST /api/apps/{id}/preview/{start|stop|restart}` → preview; owned process only
- `POST /api/apps/{id}/thumbnail {environment?:"development"|"production"}` captures local managed preview
- `POST /api/apps/{id}/thumbnail/upload` raw image bytes, Content-Type png/jpeg/webp
- `GET /api/apps/{id}/thumbnail` authenticated cached image or default
- WS `ws://127.0.0.1:8765/api/apps/{id}/terminal` authenticated cookie and allowed Origin;
  client sends JSON `{type:"input",data}` / `{type:"resize",cols,rows}`; server sends text output.
  Closing terminal releases project mutation lock, terminates only its managed process group.

## Approval / local deployment
- `POST /api/apps/{id}/approvals {action,reason}` → `{id,action,status:"pending"}`
- `GET /api/apps/{id}/approvals` → approval[]
- `POST /api/apps/{id}/approvals/{approvalId}/approve {confirmed:true}` → approved; exact action/project, single-use
- `GET /api/apps/{id}/deployments` → deployment[]
- `POST /api/apps/{id}/deployments {environment:"local",approval_id}` → deployment
- `POST /api/apps/{id}/deployments/{deploymentId}/rollback {approval_id}` → deployment
  only isolated local adapter implemented initially; production unsupported must return explicit 422/BLOCKED.

Backend developer may add fields/endpoints, but must message frontend/PM before changing
the frozen shapes/names. Missing features must be marked partial/blocked in reports/UI.

## Git ownership policy after the approved QA-12 correction

Directory-only project registration/file access remains supported. Git read metadata is
empty with `available:false`, `blocked:true`, bounded `reason`/`detail` when the registered
root does not own a supported standalone Git worktree. Branch/approval/mutation requests
are rejected (422); a repository identity changed after approval is rejected (409).
Normal owned Git views include an opaque repository identity; Git approvals bind it and
must be requested again when missing/stale. Unsafe cached Git fields are withheld in
responses without deleting raw historical records.

Linked/shared/separate Git directories, unsafe metadata links/helpers and unbounded
repository metadata are explicitly unsupported. User/global configuration is not edited.
Only benign direct user identity is inherited; SSH/helper/signing and other advanced Git
workflows may require existing external Git tools. See `backend.md` for exact limits.
