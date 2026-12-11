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

The [phased plan](plans/09-factory-release-gate.md) covers the CLI and CI
integration. In CI, only an explicit pass for the expected target may promote.
