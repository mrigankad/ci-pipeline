# Gate and rollback patterns

## Deploy job template

The release flow is build once, stage automatically, and promote the same digest to production after a reviewer approves. Production runs in its own environment so required reviewers apply.

```yaml
name: release
on:
  push:
    branches: [main]
permissions:
  contents: read
concurrency:
  group: release-production
  cancel-in-progress: false
jobs:
  build:
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    permissions:
      contents: read
      packages: write
    outputs:
      digest: ${{ steps.push.outputs.digest }}
    steps:
      - uses: actions/checkout@8e5a4c3b2d1f0a9e8d7c6b5a4f3e2d1c0b9a8f7e # v4.2.2
      - id: push
        run: ./scripts/build-and-push.sh
        env:
          IMAGE_TAG: ${{ github.sha }}
  deploy-staging:
    needs: [build]
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    environment: staging
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@8e5a4c3b2d1f0a9e8d7c6b5a4f3e2d1c0b9a8f7e # v4.2.2
      - run: ./scripts/deploy.sh staging "${{ needs.build.outputs.digest }}"
  deploy-production:
    needs: [build, deploy-staging]
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    environment: production
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/checkout@8e5a4c3b2d1f0a9e8d7c6b5a4f3e2d1c0b9a8f7e # v4.2.2
      - run: ./scripts/deploy.sh production "${{ needs.build.outputs.digest }}"
```

Points to notice:
- The digest is an output of the build job, so production deploys the same bytes that staging tested.
- The `concurrency` group for production never cancels a running release.
- The production job has its own `environment:`, which is where required reviewers and the wait timer are set.

## Rollback workflow template

```yaml
name: rollback
on:
  workflow_dispatch:
    inputs:
      digest:
        description: "Previous good image digest, sha256:<64 hex>"
        required: true
        type: string
permissions:
  contents: read
jobs:
  rollback-production:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    environment: production
    permissions:
      contents: read
      id-token: write
    env:
      TARGET_DIGEST: ${{ inputs.digest }}
    steps:
      - uses: actions/checkout@8e5a4c3b2d1f0a9e8d7c6b5a4f3e2d1c0b9a8f7e # v4.2.2
      - run: ./scripts/deploy.sh production "$TARGET_DIGEST"
      - run: ./scripts/smoke.sh production
```

The rollback uses the same deploy script as the release. A rollback path that is a different script is a path nobody has tested.

## Rehearsal record

Run the rollback against staging after each change to the deploy job. Record:
- Run id of the rollback.
- Minutes from dispatch to smoke check passing.
- The digest that was restored, and the digest it replaced.

Write the numbers in the design. "Rollback is tested" without a run id and minutes is not a record.

## Gate failure modes

| Failure | Symptom | Fix |
|---------|---------|-----|
| Approval skipped | Production deploy ran without a reviewer | Confirm the environment has required reviewers and no bypass for admins you do not want |
| Deploy from a branch | Production ran from a feature branch | Add `if: github.ref == 'refs/heads/main'` to the job |
| Parallel deploys | Two releases interleave | Add a concurrency group with `cancel-in-progress: false` |
| Stale digest | Staging and production show different digests | Pass the build output, never a tag |
