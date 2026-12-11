# Trial the Fleet gate in GitHub Actions

Use a separate sandbox repository with no deployment secrets. Once the Fleet
workflow has been published, replace the zero SHA in
[`github-actions.yml`](github-actions.yml) with the full commit SHA containing
`release-gate.yml`. Install the sample as
`.github/workflows/fleet-gate-sandbox.yml` on the sandbox's default branch.
Create the `fleet-mock-promotion` environment. It needs no credentials.

The sample stages synthetic measurements and sends the artifact ID from that
job to the gate. The expected target comes from a separate staging output, and
the policy lives in the caller workflow. For a real release, protect the
caller and policy from candidate changes, keep artifact creation in a trusted
collector, and place deployment credentials only in the protected promotion
environment. After a failed run, dispatch a new run or rerun all jobs so the
staging manifest records the current attempt.

## Trial cases

Run `healthy` in `shadow` first. The gate should pass and mock promotion should
be skipped. Then verify these cases in `enforce`:

| Scenario | Gate status | Reason | Mock promotion |
| --- | --- | --- | --- |
| `healthy` | `pass` | `within_policy` | Succeeds |
| `regression` | `block` | `candidate_miss_ceiling` | Skipped |
| `insufficient` | `inconclusive` | `insufficient_samples` | Skipped |
| `missing-evidence` | `error` | `invalid_staging_artifact` | Skipped |
| `wrong-artifact` | `inconclusive` | `artifact_mismatch` | Skipped |
| `stale-attempt` | `error` | `invalid_staging_artifact` | Skipped |
| `invalid-evidence` | `error` | `evaluation_unavailable` | Skipped |

For operational failure and timeout, make a sandbox-only copy of the reusable
workflow and point the caller to it. With otherwise healthy input, replace
only the evaluator subprocess command with `["false"]` for a failure trial.
For a timeout trial, use `["sleep", "5"]` and set the subprocess timeout to
one second. Expect `error` with `evaluation_unavailable` or
`evaluation_timeout`, respectively, and skipped mock promotion. Keep these
faults out of the published Fleet workflow.

## Inspect the live result

Use the run ID and run attempt shown in GitHub Actions. These commands read
an already completed run and download only its synthetic input and redacted
decision artifacts.

```sh
gh run view "$run_id" --repo "$sandbox" --attempt "$attempt" --json jobs \
  --jq '.jobs[] | [.name, .conclusion] | @tsv'
output=$(mktemp -d)
gh run download "$run_id" --repo "$sandbox" --dir "$output" \
  --pattern "fleet-gate-decision-*-$attempt" \
  --pattern "fleet-sandbox-input-$attempt"
find "$output" -type f -print
```

Confirm the job conclusions against the table. The gate job succeeds only
for `pass`. Its artifact should contain only `decision.json`, with the
expected status and reason, matching run ID and attempt, and no policy
document, release or artifact identities, or raw measurements. When
`evidence_bytes_sha256` is present, compare it with the SHA-256 of the
downloaded staging `evidence.json` (for example,
`shasum -a 256 "$output/fleet-sandbox-input-$attempt/evidence.json"`).
The result is uploaded on ordinary success and failure. A cancelled runner
can terminate before it uploads.

[GitHub CLI run view](https://cli.github.com/manual/gh_run_view) ·
[GitHub CLI artifact download](https://cli.github.com/manual/gh_run_download)
