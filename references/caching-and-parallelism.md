# Caching and parallelism

## Cache keys by ecosystem

| Ecosystem | Path to cache | Key input | Restore key |
|-----------|---------------|-----------|-------------|
| npm | `~/.npm` | `package-lock.json` | `npm-${{ runner.os }}-` |
| pnpm | pnpm store path | `pnpm-lock.yaml` | `pnpm-${{ runner.os }}-` |
| pip | `~/.cache/pip` | `requirements*.txt` or `poetry.lock` | `pip-${{ runner.os }}-` |
| Go | `~/go/pkg/mod` and build cache | `go.sum` | `go-${{ runner.os }}-` |
| Gradle | `~/.gradle/caches` | `**/*.gradle*`, `gradle-wrapper.properties` | `gradle-${{ runner.os }}-` |
| Docker layers | BuildKit cache backend | Dockerfile stage hashes | Not needed |

Pattern:

```yaml
- uses: actions/cache@<full-sha> # v4
  with:
    path: ~/.npm
    key: npm-${{ runner.os }}-${{ hashFiles('**/package-lock.json') }}
    restore-keys: |
      npm-${{ runner.os }}-
```

Rules:
- Include `runner.os` in the key. A Linux cache restored on Windows breaks native modules.
- Hash the lockfile, never the commit SHA. A commit key misses on every push.
- Do not cache build output that depends on the source. Cache the dependencies, then compile.
- Setup actions with a built-in cache option are simpler, and their behaviour is documented by the action. Use one or the other, not both.

## Time budget formula

Pipeline time with parallel jobs is the longest chain of `needs:` plus the queue wait, not the sum of all jobs.

```text
Critical path = max over chains of sum(job durations along the chain)
Pipeline time = critical path + queue wait (median, from the runs list)
Example: build 6 min, then deploy-staging 4 min, then deploy-production 5 min
Critical path = 15 min. Lint (3 min) and unit (7 min) run beside build and do not add to it.
```

Write the critical path in the design. Shortening a job that is not on the critical path does not make the pipeline faster.

## Measuring cache hit rate

From the last 30 runs on the default branch:

```text
hit rate = runs where the cache step printed "Cache restored" / total runs with the cache step
Example: 28 of 30 runs restored the cache = 93 percent
```

A hit rate below 70 percent usually means the key changes too often. Look for a timestamp, a commit SHA or a `runner.arch` mismatch in the key.

## Parallel job layout

```text
lint   \
unit   -----> ci-gate -> build -> deploy-staging -> deploy-production
types  /
integ  (needs build, runs beside unit)
```

- Give each check its own job so the failure names what broke.
- Keep the number of runners bounded. Ten parallel jobs on a plan with five concurrent runners take twice as long as the math says.
- Shard slow test suites by file count, and record the shard timings so the split stays even.

## Targets to state in the design

| Measure | Target for a service repository |
|---------|---------------------------------|
| Pull request feedback | p50 under 8 min, p95 under 15 min |
| Cache hit rate | 85 percent or more on the default branch |
| Runner minutes per merged change | Recorded monthly, with a budget |
| Flaky test rate | Under 1 percent of runs, measured per test |
