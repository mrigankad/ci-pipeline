<p align="center"><img src="assets/logo.png" width="88" alt="ci-pipeline logo"></p>
<h1 align="center">ci-pipeline</h1>
<p align="center">Designs and lints CI/CD workflows: pinned actions, minimal permissions, caching, required checks, deploy gates, rollback.</p>
<p align="center"><a href="https://github.com/mrigankad/ci-pipeline/releases"><img src="https://img.shields.io/github/v/release/mrigankad/ci-pipeline?color=111111&label=release" alt="release"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT"></a> <img src="https://img.shields.io/badge/python-3.8%2B-111111?logo=python&logoColor=white" alt="python"> <img src="https://img.shields.io/badge/Claude%20Code-skill-111111?logo=anthropic&logoColor=white" alt="Claude Code skill"></p>
<p align="center"><img src="assets/hero.png" alt="ci-pipeline"></p>
## What it does
Designs or reviews a CI/CD pipeline written as GitHub Actions YAML: caching, parallel jobs, pinned action SHAs, minimal token permissions, required checks, deploy gates, environment approvals and a tested rollback. Lints a workflow file with a dependency-free checker that reports OK, WARN and FAIL lines with line numbers and a score out of 100. Use when someone says "CI pipeline", "GitHub Actions", "workflow YAML", "build is slow", "pipeline review", "deploy workflow", or asks how to gate a release.

## How it works
1. **Scope gate.** Name the file, the triggers, the deploy branches and environments. Stop and ask if the production deploy step is missing from the file and the user expects a production review.
2. **Read the trigger and permissions.** Check `on:`, the top-level `permissions:` and `concurrency:` blocks before any job.
3. **Map the jobs.** List each job, its `needs:`, its runner, its timeout and whether it runs in parallel with its neighbours.
4. **Check every `uses:` line.** Each third-party action needs a full commit SHA and a version comment.
5. **Check the deploy path.** Confirm the deploy job has an `environment:` gate, a branch condition and a rollback path that names a digest.
6. **Check and fix.** Run `python -I scripts/check_workflow.py .github/workflows/ci.yml`. Fix every FAIL first, then decide each WARN. Run again until there are no FAILs and the score is at least 90.
7. **Prove the change.** Where a change is made, quote the before and after lines. Where a run time is claimed, quote the run id and the minutes from the Actions log.
8. **Return** the findings, the checker output and the status line.

## Install
```sh
git clone https://github.com/mrigankad/ci-pipeline ~/.claude/skills/ci-pipeline
```
Restart Claude Code, then ask for it by name or run `/ci-pipeline`.

## Check the output
Every run ends with a checker pass. You can also run it yourself, no dependencies:
```sh
python scripts/check_workflow.py scripts/examples/ci.bad.yml
```

## The rules (14)
| # | Rule |
|---|---|
| 1 | Pin every action to a full commit SHA |
| 2 | Default the token to read-only |
| 3 | Time-box every job |
| 4 | Cache by lockfile hash |
| 5 | Run independent jobs in parallel |
| 6 | Cancel stale runs on pull requests, never on deploys |
| 7 | One gate job for required checks |
| 8 | Gate production behind an environment |
| 9 | Make rollback a tested workflow |
| 10 | Never put untrusted text into a shell |
| 11 | Do not run pull request code with secrets |
| 12 | Use short-lived cloud credentials |
| 13 | Fail loudly, no silent curl-to-shell |
| 14 | Keep artifacts named and expiring |

Full rules with examples are in [SKILL.md](SKILL.md).

## Repo layout
| Path | What |
|---|---|
| `SKILL.md` | the skill Claude loads |
| `references/caching-and-parallelism.md` | caching and parallelism |
| `references/gate-and-rollback-patterns.md` | gate and rollback patterns |
| `references/workflow-rules-reference.md` | workflow rules reference |
| `scripts/check_workflow.py` | output checker |

## Part of a set
One of a family of Claude Code skills that ship with a checker and a designed README. See also [humanize](https://github.com/mrigankad/humanize).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
[MIT](LICENSE)
