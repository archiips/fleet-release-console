# Release gate contract v1

Phase 1 adds a pure Python evaluator. The caller supplies the expected target
from staging metadata independently of the measurement packet. The existing
simulator and benchmark retain their current decision rules.

| Input | Required fields |
| --- | --- |
| Expected target | `release_id`, `baseline_id`, `candidate_id` |
| Policy | `schema_version: 1`, `min_samples`, `max_baseline_miss_bps`, `max_candidate_miss_bps`, `max_miss_increase_bps` |
| Evidence | `schema_version: 1`, the three target fields, and `baseline` and `candidate` measurement objects |
| Measurement | `artifact_id`, `workload_id`, `deadline_us`, `started_at`, `ended_at`, `closed`, `scheduled`, `completed`, `late` |

Use immutable build or configuration identifiers. Use a common workload ID
that encodes the workload version, arrival pattern, warm-up settings and
measurement source. Report actual window start and end as RFC 3339 timestamps
with `Z` or a numeric UTC offset. Baseline and candidate may run serially.
Set `closed` only after all scheduled attempts are accounted for and the
collection window has ended.
A packet with missing telemetry should remain open. The decision reports
`null` for the miss count of each open window.

Count deadline misses as `late + scheduled - completed` in a closed window.
A completed attempt exactly at its deadline is on time. The packet must
represent matched workload IDs, deadlines and scheduled counts. Rates use
scheduled attempts as the denominator. A basis point is 0.01 percentage points,
and equality with a configured limit passes that check.

| Status | Reason |
| --- | --- |
| `inconclusive` | Target mismatch, stale artifact, open window, unmatched workload, insufficient samples, or unhealthy baseline |
| `block` | Candidate exceeded its absolute miss ceiling or the allowed increase over baseline |
| `pass` | Both measurement populations matched and all checks passed |

Validation errors, including unsupported schema versions, inconsistent counts,
and reversed windows, produce no decision. A decision contains the target,
policy, reason, offered and missed counts, and hashes of the normalized policy
and evidence. Hashes identify the evaluated content. The caller's measurement
and artifact trust boundary establishes its provenance.

The [contract fixtures](../backend/tests/fixtures/gate/) provide a shared policy
and expected target with healthy, regression, and insufficient evidence packets.

## Local evaluation

From the repository root, run the checked-in healthy fixture:

```sh
uv run --project backend --locked fleet-gate evaluate \
  --policy backend/tests/fixtures/gate/policy.json \
  --target backend/tests/fixtures/gate/target.json \
  --evidence backend/tests/fixtures/gate/evidence-healthy.json \
  --output decision.json
```

Supply the expected target from staging metadata. The CLI prints the status
and reason and writes a deterministic decision JSON with the evaluator version
for exits 0 (pass), 1 (block), and 2 (inconclusive). Exit 3 indicates an input
or evaluation error. Use a fresh output path for each run. An error does not
replace an earlier decision at the same path.

## Host benchmark adapter

Use `fleet-gate adapt-host` to convert one scenario and trial from a
[host benchmark](host-benchmark.md) `report.json`. The adapter reads the
aggregate report. The benchmark's raw CSV traces can stay local.

```sh
uv run --project backend --locked fleet-gate adapt-host \
  --report /path/to/report.json --observed observed.json \
  --workload-id fleet-host-v1-default-warmup --scenario burst --trial 1 \
  --output host-evidence.json
```

`observed.json` has the same fields as a target file. Fill it from the
collector's release and artifact or configuration records. Supply the expected
target independently when evaluating `host-evidence.json`. The adapter adds
the scenario and clock type to the workload ID so measured and scripted
trials have distinct identities. Scripted trials are for verification.
Regenerate older reports to capture the collection windows and common deadline.

The [external measurement example](../examples/release-gate/) shows the same
evaluation flow from a workload-owned CSV summary.

## Verify a rollback

The deployer performs the rollback and independently records the completed
operation. Supply a version 1 rollback target with `release_id`, a new
`rollback_id`, `restored_id`, and RFC 3339 `completed_at`. The collector
supplies version 1 recovery evidence with the same release and rollback IDs
and a `measurement` containing the observed artifact, workload, window, and
counts. Use the original full `evaluate` report and its corresponding
evidence. Retain both in trusted storage. The redacted CI summary omits input
fields required to reproduce the block.

The gate reproduces the block using the report's policy and original evidence.
It checks that the restored artifact matches the previously healthy baseline
and that the closed recovery window began at or after rollback completion.
Rollback completion must be at or after the end of both original windows.
Use the same workload and deadline. The fresh population must meet the
original policy's minimum count and baseline miss ceiling.

From the repository root, try the checked-in regression and rollback fixtures:

```sh
fixtures=backend/tests/fixtures/gate
out=$(mktemp -d)
uv run --project backend --locked fleet-gate evaluate \
  --policy "$fixtures/policy.json" --target "$fixtures/target.json" \
  --evidence "$fixtures/evidence-regression.json" --output "$out/blocked.json"
# Expected exit 1. The original release was blocked.
uv run --project backend --locked fleet-gate recover \
  --blocked-decision "$out/blocked.json" --blocked-evidence "$fixtures/evidence-regression.json" \
  --rollback-target "$fixtures/rollback-target.json" --evidence "$fixtures/recovery-healthy.json" \
  --output "$out/recovery.json"
```

The recovery command exits 0 for `recovered`, 1 for `failed`, 2 for
`inconclusive`, and 3 for invalid input or evaluation error. A recovery report
has `kind: recovery`, the blocked and rollback targets, and hashes of the blocked
decision, recovery evidence, and policy. The original promotion decision remains
blocked. Reserve recovery results for rollback verification.

The [phased plan](plans/09-factory-release-gate.md) covers the CLI and CI
integration. In CI, only an explicit pass for the expected target may promote.
