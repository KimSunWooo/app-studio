# QA-12 authorized Git boundary correction

Authorization: the user replied “승인” to the PM's request for one additional correction
and independent review after the two automatic correction loops. Scope is QA-12 only;
no remote writes, deployment, account changes or unrelated external source modifications.

## Boundary

- Registration of directory-only projects may remain supported for contained files.
  Lack of a project-owned Git repository cannot grant ancestor Git access.
- Every project Git read and mutation, branch/remotes/PR view and server-side AI change
  observation must use the same effective repository identity policy.
- Verify actual worktree/toplevel and Git/common-directory identity. A `.git` file or
  directory test alone is insufficient. Recheck before execution; prior approval must
  not authorize a repository substituted after that approval.
- Standalone repositories owned by the registered root retain their normal supported
  read and approved mutation flows. Linked worktrees/separate/shared Git directories
  may be explicitly unsupported until repository-wide ownership and locking are proven.
- Remove inherited or project-injected Git redirection/config environment. A child cwd
  alone does not constrain repository discovery. Do not edit global Git/Codex/router
  configuration. Preserve documented safe settings where possible and state limitations.
- Unsafe include/executable-helper configuration must not broaden operation authority.
  Failing closed must produce an explicit error/unavailable reason, not invented Git data.

## Evidence and acceptance

Developer regression tests and independent QA must include a parent repository with
two separately registered directory-only children, sibling metadata non-disclosure,
rejected parent mutation and an unchanged parent repository. Also test a normal owned
repository as a positive control, Git environment overrides, foreign `.git` pointers,
linked/shared worktree identities, identity changes after approval and unsafe helpers.

PM live HTTP test: `verification/git_boundary_live_check.py`, isolated under
`data/verification/fixtures/`. Independent original reproduction:
`verification/qa_git_root_probe.py`. Preserve original vulnerable JSON before retesting.
Existing regression suite and relevant prior security probes must remain valid.
Report actual PASS/FAIL/BLOCKED/NOT TESTED, command, exit code and evidence paths.

No new model invocation or external Git mutation is necessary for this correction.
Whole-platform missing functionality remains separately tracked and must not be marked
complete merely because QA-12 is resolved.
