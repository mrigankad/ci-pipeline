---
name: ci-pipeline
description: |
  Designs or reviews a CI/CD pipeline written as GitHub Actions YAML: caching, parallel jobs, pinned action SHAs, minimal token permissions, required checks, deploy gates, environment approvals and a tested rollback.
  Lints a workflow file with a dependency-free checker that reports OK, WARN and FAIL lines with line numbers and a score out of 100.
  Use when someone says "CI pipeline", "GitHub Actions", "workflow YAML", "build is slow", "pipeline review", "deploy workflow", or asks how to gate a release.
metadata:
  version: "1.0.0"
---

# CI pipeline

## Why it exists
Most pipeline problems are quiet. An action pinned to a tag that its owner moved, a token with write access to every repository, a deploy job with no environment gate, a build that installs packages from scratch on every run, or a `${{ github.event.pull_request.title }}` pasted into a shell command. Each one works today and fails on the day it matters. This skill makes the agent read a workflow the way a security-minded release engineer would, and fix the gaps with line numbers as evidence.

The thinking has three parts:
- **Least trust by default.** Tokens, actions and inputs are untrusted until they are pinned, scoped and checked.
- **Fast feedback, safe release.** Independent work runs in parallel and is cached. Only a gated, reversible job reaches production.
- **Every finding points at a line.** A review says "line 14, `uses: actions/checkout@v4` is not pinned", not "the pipeline could be safer".

## Working rules
- Scope gate first: name the workflow file, the trigger events, the branches that deploy, and the target environments. If the production path is not in the file, ask for it.
- Every finding cites the file, the line number and the quoted line. A finding without a line is an opinion.
- Numbers replace adjectives: timeouts in minutes, cache hit rate in percent, pipeline time in minutes.
- Do not add a job or a tool the change does not need. Subtract before adding.
- Never print, echo or pass a secret as a command-line argument.
- Review the file as it is on the branch in question, never as it was remembered from an earlier run.
- A change to a deploy path is proposed as a diff with before and after lines, and is tested on a branch before it reaches the release branch.

## How to work
1. **Scope gate.** Name the file, the triggers, the deploy branches and environments. Stop and ask if the production deploy step is missing from the file and the user expects a production review.
2. **Read the trigger and permissions.** Check `on:`, the top-level `permissions:` and `concurrency:` blocks before any job.
3. **Map the jobs.** List each job, its `needs:`, its runner, its timeout and whether it runs in parallel with its neighbours.
4. **Check every `uses:` line.** Each third-party action needs a full commit SHA and a version comment.
5. **Check the deploy path.** Confirm the deploy job has an `environment:` gate, a branch condition and a rollback path that names a digest.
6. **Check and fix.** Run `python -I scripts/check_workflow.py .github/workflows/ci.yml`. Fix every FAIL first, then decide each WARN. Run again until there are no FAILs and the score is at least 90.
7. **Prove the change.** Where a change is made, quote the before and after lines. Where a run time is claimed, quote the run id and the minutes from the Actions log.
8. **Return** the findings, the checker output and the status line.

## Output spec
A review or a new workflow with these parts, in this order:
- **Scope**: file path, triggers, deploy branches, environments, owner of the pipeline.
- **Findings**: numbered F1, F2, ..., each with severity, file and line, the quoted line, and the fix.
- **Pipeline map**: jobs, needs, runner, timeout in minutes, expected duration.
- **Permissions and secrets**: token scope per job, secret names, OIDC use, rotation.
- **Gates and rollback**: environment names, required reviewers, rollback workflow and digest source.
- **Rollback test**: date, run id and minutes of the last rollback rehearsal, or "not yet rehearsed".
- **Check**: checker score, each WARN kept with a reason.
- **Status**: one line.

## 1. Pin every action to a full commit SHA
Trigger: any `uses:` line that names a third-party action or reusable workflow.
Do: replace the tag with the 40-character commit SHA and keep the version in a comment, so the next upgrade is a reviewed diff.
Good: `uses: actions/checkout@8e5a4c3b2d1f0a9e8d7c6b5a4f3e2d1c0b9a8f7e # v4.2.2`
Bad: `uses: actions/checkout@v4`, because the tag can be moved by its owner.

## 2. Default the token to read-only
Trigger: every workflow.
Do: declare `permissions: contents: read` at the top level, then widen one job at a time with the exact scope it needs.
Good: the deploy job alone has `id-token: write` and `contents: read`.
Bad: no `permissions:` block, which inherits the repository default, or `permissions: write-all`.

## 3. Time-box every job
Trigger: every job.
Do: set `timeout-minutes` to about twice the observed p95 run time, so a hung step fails in a known time.
Good: `timeout-minutes: 15` on a unit test job that takes 6 minutes at p95.
Bad: no timeout, so a stuck runner bills for six hours.

## 4. Cache by lockfile hash
Trigger: any job that installs packages or compiles dependencies.
Do: key the cache on the lockfile hash, restore on a prefix, and report the hit rate. Use the built-in cache option of the setup action where one exists.
Good: `key: deps-${{ runner.os }}-${{ hashFiles('**/package-lock.json') }}`, hit rate 92 percent over 30 runs.
Bad: `npm install` from scratch on every run, with a 4-minute install step.

## 5. Run independent jobs in parallel
Trigger: lint, unit test, type check and build that do not need each other.
Do: give each its own job with no `needs:` between them. Add `needs:` only where an artifact or a result is really consumed.
Good: lint, unit and build start together, and the deploy waits for all three.
Bad: one job with twelve sequential steps, where a lint failure waits for a 20-minute build.

## 6. Cancel stale runs on pull requests, never on deploys
Trigger: any `concurrency:` block.
Do: use a group per ref. Set `cancel-in-progress: true` for pull request checks. Set it to false for deploys, so a second push cannot kill a half-finished release.
Good: `group: ci-${{ github.ref }}` with cancel on pull requests, and a separate deploy group with cancel false.
Bad: no concurrency on a deploy workflow, so two releases race to the same environment.

## 7. One gate job for required checks
Trigger: branch protection that lists required checks.
Do: add a `ci-gate` job that needs every test job and runs with `if: always()`, then fails if any result is not success. Require only that job in branch protection, so adding a test does not change the rules.
Good: `ci-gate` with `needs: [lint, unit, build]` and a script that checks each result.
Bad: five required checks, two of which were renamed last month and now block every merge.

## 8. Gate production behind an environment
Trigger: any job that changes production.
Do: put the job in a named `environment:` with required reviewers, restrict it to the release branch with an `if:` condition, and keep the approval recorded.
Good: `environment: production` with one required reviewer, `if: github.ref == 'refs/heads/main'`.
Bad: a deploy step that runs on every push to any branch.

## 9. Make rollback a tested workflow
Trigger: any deploy workflow.
Do: provide a `workflow_dispatch` rollback that takes a previous digest as input, redeploys it through the same job, and runs the smoke check. Record the digest of every deploy.
Good: rollback workflow takes `digest` input, measured at 4 minutes in the last drill.
Bad: "to roll back, revert the commit and wait for the pipeline", which takes 25 minutes.

## 10. Never put untrusted text into a shell
Trigger: any `run:` step that uses `github.event` fields.
Do: pass the value through an `env:` variable and quote it. Titles, bodies, branch names and comments can contain shell syntax.
Good: `env: TITLE: ${{ github.event.pull_request.title }}` then `echo "$TITLE"`.
Bad: `run: echo "${{ github.event.pull_request.title }}"`, which allows command injection.

## 11. Do not run pull request code with secrets
Trigger: `pull_request_target`, or any workflow that checks out the pull request head with secrets in scope.
Do: use `pull_request` for untrusted code. If `pull_request_target` is needed, never check out the head ref in that workflow.
Good: tests on `pull_request` with no secrets, labelling on `pull_request_target` with no checkout.
Bad: `pull_request_target` with `ref: ${{ github.event.pull_request.head.sha }}` and a deploy key in scope.

## 12. Use short-lived cloud credentials
Trigger: any job that deploys to a cloud account.
Do: exchange the job's OIDC token for a role session with a one-hour lifetime. Store no long-lived access keys in repository secrets.
Good: `id-token: write`, role trust limited to this repository and branch.
Bad: `AWS_SECRET_ACCESS_KEY` in repository secrets, shared across every workflow.

## 13. Fail loudly, no silent curl-to-shell
Trigger: any install step.
Do: pin tool versions, verify checksums, and never pipe a remote script into a shell. Keep `continue-on-error` off required steps.
Good: download a pinned release, verify its SHA-256, then run it.
Bad: `curl -fsSL https://example.test/install.sh | sh`, which runs whatever the server sends today.

## 14. Keep artifacts named and expiring
Trigger: any `upload-artifact` step.
Do: name the artifact by commit SHA and set `retention-days` to the length the release process needs.
Good: `name: orders-${{ github.sha }}` with `retention-days: 14`.
Bad: a generic `build` name, kept for the default 90 days, which collides across runs.

## When not to act
- The workflow is a personal experiment in a private repository that never deploys. Note the gaps and stop.
- The request is only a question about syntax. Answer it with the line of YAML that solves it.
- The file is generated by another tool that owns it. Report the findings to that tool's owner instead of editing the output.
- The production path is outside this file, such as a separate deploy repository. Scope the review to what is here and say so.

## What to return
- The findings list with file, line, quoted line and fix, in F-number order.
- The checker output with the score, for example "Score: 96/100", and each WARN kept with one sentence on why.
- Before and after lines for each change, and run ids with minutes for any timing claim.
- The checks that could not be run, and the reason each was skipped.
- One status line: `Status: DONE`, `Status: DONE_WITH_CONCERNS` (name each concern) or `Status: BLOCKED` (name the missing input).

## References
- `references/workflow-rules-reference.md`: the permission scopes most jobs need, the pinning procedure, and the trigger table.
- `references/gate-and-rollback-patterns.md`: a deploy job template with environment gates and a rollback workflow template.
- `references/caching-and-parallelism.md`: cache keys by ecosystem, the time budget formula, and how to measure hit rate.
- `scripts/check_workflow.py`: dependency-free linter for a GitHub Actions YAML file. Samples are in `scripts/examples/`.
