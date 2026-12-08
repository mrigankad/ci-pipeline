# Contributing

## Adding a check
1. Write the check as a function in `scripts/check_workflow.py` that returns `(status, message)`, and add it to `run()`.
2. If it is a safety check that should cost 5 points when it fails, add its message prefix to `SEVERE`.
3. Add the rule to `references/workflow-rules-reference.md` with the reason and a before and after line.
4. Confirm `scripts/examples/ci.good.yml` still scores 100.

## Parsing limits
The checker reads text, not YAML. It understands top-level keys, job ids two spaces deep and step keys four spaces deep. A workflow that uses YAML anchors or unusual indentation may need a manual read. Say so in the review when that happens.

## Testing the checker
```sh
python -I scripts/check_workflow.py scripts/examples/ci.good.yml
python -I scripts/check_workflow.py scripts/examples/ci.bad.yml
```
The good sample must score 100 and the bad one must score under 30.

## Style
Plain words, no em or en dashes, no company or person names. Samples use invented repositories and placeholder SHAs of the right shape.
