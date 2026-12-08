#!/usr/bin/env python3
"""Lint a GitHub Actions workflow file for pipeline safety and speed.

Usage:
    python check_workflow.py .github/workflows/ci.yml

Reads the file as text and uses line and indentation rules, not a YAML parser.
Checks indentation, triggers, read-only token permissions, concurrency, job
timeouts and runners, full-SHA action pins with version comments, image tags,
untrusted event text inside run steps, pull_request_target with a head checkout,
curl-to-shell installs, echoed secrets, deploy jobs with environment gates,
branch conditions and needs, dependency caching, continue-on-error, long-lived
cloud credentials, artifact retention, job parallelism and an aggregate gate job.

Each check prints OK, WARN or FAIL, with line numbers where they apply.
Score: OK counts 1, WARN counts 0.5, FAIL counts 0, over all checks, out of 100.
Each severe FAIL (injection, pull_request_target with a head checkout, curl to
shell, echoed secret, :latest image tag) then takes 5 points off, never below 0.
Exit code is always 0.
"""
import argparse
import re

SHA_PIN = re.compile(r"[^@\s]+@[0-9a-f]{40}")
TOP_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):")
JOB_HEADER = re.compile(r"^  ([A-Za-z0-9_][A-Za-z0-9_-]*):\s*(#.*)?$")
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*['\"]?([^'\"\s]+)")
RUN_START = re.compile(r"^(\s*)(- )?(run|script):\s*(.*)$")
EVENT_TEXT = re.compile(r"\$\{\{\s*(github\.event\.|github\.head_ref)")
CURL_SHELL = re.compile(r"(curl|wget)\b[^|\n]*\|\s*(sudo\s+)?(sh|bash|zsh)\b")
SECRET_ECHO = re.compile(r"echo[^\n]*\$\{\{\s*secrets\.")
LATEST = re.compile(r":latest\b")
LONG_LIVED = re.compile(r"AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|GCP_SA_KEY|AZURE_CLIENT_SECRET|DOCKER_PASSWORD|NPM_TOKEN")
DEP_INSTALL = re.compile(r"\b(npm (ci|install)|yarn install|pnpm install|pip install|go mod download|cargo (build|fetch)|mvn |gradle )")
DEPLOY_ID = re.compile(r"deploy|release|publish|prod|rollback", re.I)
GATE_ID = re.compile(r"gate|all-checks|required|checks$", re.I)


def parse_top(lines):
    """Map each top-level key to its (start, end) line index range."""
    keys = [(i, TOP_KEY.match(ln).group(1)) for i, ln in enumerate(lines) if TOP_KEY.match(ln)]
    blocks = {}
    for n, (i, key) in enumerate(keys):
        end = keys[n + 1][0] if n + 1 < len(keys) else len(lines)
        blocks[key] = (i, end)
    return blocks


def parse_jobs(lines, blocks):
    """Map each job id under jobs: to its (start, end) line index range."""
    if "jobs" not in blocks:
        return {}
    start, end = blocks["jobs"]
    headers = [(i, JOB_HEADER.match(lines[i]).group(1)) for i in range(start + 1, end) if JOB_HEADER.match(lines[i])]
    jobs = {}
    for n, (i, name) in enumerate(headers):
        jobs[name] = (i, headers[n + 1][0] if n + 1 < len(headers) else end)
    return jobs


def run_regions(lines):
    """Yield (line number, text) for every run: or script: value, including block scalars."""
    out, i = [], 0
    while i < len(lines):
        m = RUN_START.match(lines[i])
        if not m:
            i += 1
            continue
        key_col = len(m.group(1)) + (2 if m.group(2) else 0)
        rest = m.group(4)
        out.append((i + 1, rest))
        j = i + 1
        if rest.strip() in ("|", ">", "|-", ">-", "|+", ">+"):
            while j < len(lines) and (lines[j].strip() == "" or len(lines[j]) - len(lines[j].lstrip()) > key_col):
                out.append((j + 1, lines[j]))
                j += 1
        i = j
    return out


def find_lines(lines, pattern, span=None):
    s, e = span if span else (0, len(lines))
    return [n for n in range(s + 1, e + 1) if re.search(pattern, lines[n - 1])]


def job_has(lines, span, pattern):
    return bool(find_lines(lines, pattern, span))


def check_indent(lines):
    tabs = [n for n, ln in enumerate(lines, 1) if ln.startswith("\t")]
    if tabs:
        return "FAIL", f"indentation: tab at line {tabs[0]}, YAML needs spaces"
    return "OK", "indentation: spaces only"


def check_permissions(lines, blocks):
    if "permissions" not in blocks:
        return "FAIL", "permissions: no top-level block, the token gets the repository default"
    s, e = blocks["permissions"]
    text = "\n".join(lines[s:e])
    if "write-all" in text:
        return "FAIL", f"permissions: write-all at line {s + 1}"
    if re.search(r":\s*write\b", text):
        return "WARN", f"permissions: write scope at top level, line {s + 1}; move it to the job"
    return "OK", "permissions: read-only at top level"


def check_jobs_field(lines, jobs, pattern, label):
    if not jobs:
        return "WARN", f"{label}: no jobs found"
    missing = [name for name, span in jobs.items() if not job_has(lines, span, pattern)]
    if missing:
        return "FAIL", f"{label}: missing in {', '.join(missing)}"
    return "OK", f"{label}: set on all {len(jobs)} jobs"


def check_pins(lines):
    bad, total = [], 0
    for n, ln in enumerate(lines, 1):
        m = USES.match(ln)
        if not m or m.group(1).startswith("./"):
            continue
        total += 1
        ref = m.group(1)
        ok = ("@sha256:" in ref) if ref.startswith("docker://") else SHA_PIN.fullmatch(ref) is not None
        if not ok:
            bad.append(n)
    if total == 0:
        return "WARN", "pins: no third-party uses lines found"
    if bad:
        return "FAIL", f"pins: {len(bad)} of {total} actions not pinned to a 40-char SHA, lines {bad[:6]}"
    return "OK", f"pins: all {total} third-party actions pinned to a full SHA"


def check_pin_comments(lines):
    bare = [n for n, ln in enumerate(lines, 1) if USES.match(ln) and "@" in ln and "#" not in ln]
    if bare:
        return "WARN", f"pin comments: no version comment on line {bare[0]}, a reviewer cannot see the release"
    return "OK", "pin comments: every pinned action names its version"


def check_triggers(blocks):
    if "on" in blocks:
        return "OK", f"triggers: on block at line {blocks['on'][0] + 1}"
    return "FAIL", "triggers: no top-level on block"


def check_concurrency(blocks):
    if "concurrency" in blocks:
        return "OK", "concurrency: group set at top level"
    return "WARN", "concurrency: no group, overlapping runs can race on the same ref"


def check_latest(lines):
    hits = [n for n, ln in enumerate(lines, 1) if LATEST.search(ln) and not ln.lstrip().startswith("#")]
    if hits:
        return "FAIL", f"image tags: :latest at line {hits[0]}, pin a version or digest"
    return "OK", "image tags: no :latest"


def check_injection(lines):
    hits = [n for n, t in run_regions(lines) if EVENT_TEXT.search(t)]
    if hits:
        return "FAIL", f"injection: untrusted event text inside run at lines {hits[:5]}, pass it through env"
    return "OK", "injection: no untrusted event text inside run steps"


def check_pr_target(text):
    if "pull_request_target" not in text:
        return "OK", "pull_request_target: not used"
    if re.search(r"pull_request\.head", text):
        return "FAIL", "pull_request_target: checks out pull request head while base secrets are in scope"
    return "WARN", "pull_request_target: used, confirm no fork code runs with secrets"


def check_curl_shell(lines):
    hits = [n for n, t in run_regions(lines) if CURL_SHELL.search(t)]
    if hits:
        return "FAIL", f"installs: curl or wget piped to a shell at line {hits[0]}"
    return "OK", "installs: no remote script piped to a shell"


def check_secret_echo(lines):
    hits = [n for n, t in run_regions(lines) if SECRET_ECHO.search(t)]
    if hits:
        return "FAIL", f"secrets: echoed at line {hits[0]}"
    return "OK", "secrets: none echoed"


def check_deploy(lines, jobs):
    names = [n for n in jobs if DEPLOY_ID.search(n)]
    if not names:
        return [("WARN", "deploy: no deploy-like job found, confirm where production changes")]
    out = []
    no_env = [n for n in names if not job_has(lines, jobs[n], r"^    environment:")]
    out.append(("FAIL", f"deploy: no environment gate in {', '.join(no_env)}") if no_env
               else ("OK", f"deploy: environment gate on all {len(names)} deploy job(s)"))
    no_if = [n for n in names if not job_has(lines, jobs[n], r"^    if:")]
    out.append(("WARN", f"deploy: no branch condition in {', '.join(no_if)}") if no_if
               else ("OK", "deploy: branch condition on every deploy job"))
    no_needs = [n for n in names if not job_has(lines, jobs[n], r"^    needs:")]
    out.append(("WARN", f"deploy: no needs in {', '.join(no_needs)}, it may run before tests") if no_needs
               else ("OK", "deploy: waits on upstream jobs"))
    return out


def check_cache(text, lines):
    installs = [n for n, t in run_regions(lines) if DEP_INSTALL.search(t)]
    if not installs:
        return "OK", "cache: no dependency install step found"
    if re.search(r"actions/cache@|cache:\s*['\"]?(npm|pip|yarn|pnpm|gradle|maven|go|poetry)", text):
        return "OK", "cache: dependency caching configured"
    return "WARN", f"cache: dependencies installed at line {installs[0]} with no cache"


def check_continue_on_error(lines):
    hits = find_lines(lines, r"continue-on-error:\s*true")
    if hits:
        return "WARN", f"continue-on-error: true at line {hits[0]}, a failure here is invisible to gates"
    return "OK", "continue-on-error: not used"


def check_long_lived(lines, text):
    hits = find_lines(lines, LONG_LIVED.pattern)
    if not hits:
        return "OK", "credentials: no long-lived cloud key names"
    if "id-token: write" in text:
        return "WARN", f"credentials: long-lived key name at line {hits[0]}, remove it now OIDC is set up"
    return "WARN", f"credentials: long-lived key name at line {hits[0]}, switch to OIDC"


def check_artifacts(lines, text):
    if not find_lines(lines, r"upload-artifact@|uses:\s*\S*upload-artifact"):
        return "OK", "artifacts: none uploaded"
    if "retention-days:" in text:
        return "OK", "artifacts: retention-days set"
    return "WARN", "artifacts: upload without retention-days, default is 90 days"


def check_parallel(lines, jobs):
    if len(jobs) < 3:
        return "OK", "parallel: fewer than 3 jobs, not applicable"
    free = [n for n, span in jobs.items() if not job_has(lines, span, r"^    needs:")]
    if len(free) >= 2:
        return "OK", f"parallel: {len(free)} jobs start without waiting"
    return "WARN", "parallel: only one job starts immediately, the rest form a serial chain"


def check_gate(jobs):
    if len(jobs) < 3:
        return "OK", "gate: fewer than 3 jobs, a single required check is enough"
    if any(GATE_ID.search(n) for n in jobs):
        return "OK", "gate: aggregate job exists for required checks"
    return "WARN", "gate: no aggregate job, required checks will change each time a job is renamed"


def run(text):
    lines = text.splitlines()
    blocks = parse_top(lines)
    jobs = parse_jobs(lines, blocks)
    res = [check_indent(lines), check_triggers(blocks), check_permissions(lines, blocks),
           check_concurrency(blocks)]
    res.append(check_jobs_field(lines, jobs, r"^    timeout-minutes:", "timeouts"))
    res.append(check_jobs_field(lines, jobs, r"^    runs-on:", "runner"))
    res += [check_pins(lines), check_pin_comments(lines), check_latest(lines), check_injection(lines),
            check_pr_target(text), check_curl_shell(lines), check_secret_echo(lines)]
    res += check_deploy(lines, jobs)
    res += [check_cache(text, lines), check_continue_on_error(lines), check_long_lived(lines, text),
            check_artifacts(lines, text), check_parallel(lines, jobs), check_gate(jobs)]
    return res


SEVERE = ("injection:", "pull_request_target:", "installs:", "secrets:", "image tags:")


def score(res):
    total = len(res)
    ok = sum(1 for s, _ in res if s == "OK")
    warn = sum(1 for s, _ in res if s == "WARN")
    severe = sum(1 for s, msg in res if s == "FAIL" and msg.startswith(SEVERE))
    base = 100 * (ok + 0.5 * warn) / total if total else 0
    return max(0, round(base - 5 * severe))


def main():
    ap = argparse.ArgumentParser(description="Lint a GitHub Actions workflow file.")
    ap.add_argument("workflow", help="path to the workflow YAML file")
    args = ap.parse_args()
    try:
        with open(args.workflow, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        print(f"Could not read {args.workflow}: {exc}")
        print("Score: 0/100")
        return 0

    res = run(text)
    print(f"Workflow check: {args.workflow}")
    print()
    for status, msg in res:
        print(f"[{status:<4}] {msg}")
    ok = sum(1 for s, _ in res if s == "OK")
    warn = sum(1 for s, _ in res if s == "WARN")
    fail = sum(1 for s, _ in res if s == "FAIL")
    print()
    print(f"OK {ok}  WARN {warn}  FAIL {fail}  of {len(res)} checks")
    print(f"Score: {score(res)}/100")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
