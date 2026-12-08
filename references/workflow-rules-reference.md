# Workflow rules reference

## Permission scopes by job need

Start every workflow with `permissions: contents: read`. Add a scope only to the job that needs it.

| Need | Scope to add | Job that usually needs it |
|------|--------------|---------------------------|
| Read the code | `contents: read` | All jobs |
| Comment on a pull request | `pull-requests: write` | Review bots, labelers |
| Publish a container image | `packages: write` | Image build and push |
| Sign in to a cloud account | `id-token: write` | Deploy and release jobs |
| Create a release or tag | `contents: write` | Release job only |
| Read checks on a commit | `checks: read` | Gate or reporter jobs |

Rules:
- Never use `write-all` or an empty `permissions: {}` followed by a job that needs more than it declares.
- If a job needs `contents: write` to push a generated file, consider whether the file belongs in the build instead.

## Pinning procedure

1. Find the release you use, and its commit SHA, from the action's repository release page.
2. Replace the tag in `uses:` with the 40-character SHA.
3. Add the version as a comment on the same line.
4. Add a scheduled job or a dependency bot that proposes SHA updates as reviewed pull requests.
5. Pin container images by digest too: `image: registry.example.test/app@sha256:<64 hex>`.

Example line:

```yaml
- uses: actions/checkout@8e5a4c3b2d1f0a9e8d7c6b5a4f3e2d1c0b9a8f7e # v4.2.2
```

The SHA above is a placeholder in the shape the checker expects. Replace it with the real commit SHA of the release you use.

## Trigger table

| Trigger | Use for | Watch out for |
|---------|---------|---------------|
| `pull_request` | Tests and lint on proposed code | Forks get a read-only token and no secrets, which is the safe default |
| `pull_request_target` | Labelling, commenting on fork pull requests | Runs with the base branch secrets; never check out the head ref |
| `push` to main | Build, publish, staging deploy | Use branch filters so tags and feature branches do not deploy |
| `workflow_dispatch` | Manual deploy, rollback with an input | Validate the input, because anyone with write access can run it |
| `schedule` | Nightly scans, dependency checks | Cron runs on the default branch only |
| `workflow_run` | Follow-up work after another workflow | Confirm the triggering run's conclusion before acting |

## Expressions that need care

- `${{ github.event.* }}` values come from outside. Titles, bodies, branch names and comment text are untrusted. Pass them through `env:`.
- `${{ secrets.X }}` is masked in logs only when it appears in full. Do not split or encode a secret and expect masking.
- `if: always()` runs a job after a failure. Pair it with an explicit check of `needs.*.result` or the job is green on failure.
- `continue-on-error: true` makes a failure invisible to required checks. Keep it off required steps.

## Checklist before merging a workflow change

- Every `uses:` line is a full SHA with a version comment.
- The top-level `permissions:` block exists and is read-only.
- Every job has `timeout-minutes`.
- No `github.event` text is interpolated inside `run:`.
- Deploy jobs have an `environment:` and a branch condition.
- The change was run on a branch, and the run id is in the pull request.
