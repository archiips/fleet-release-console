# Gate an externally measured workload

`measurements.csv` is illustrative output from a search workload's own
collector. It contains one summary per run. Each row supplies a release and
observed artifact ID, workload and warm-up identity, deadline, actual collection
window, and attempt counts. The example runs with Python and uv. It needs no
Fleet server, broker, model, or benchmark hardware.

Run from the repository root:

```sh
example=examples/release-gate
output=$(mktemp -d)
python3 "$example/export_evidence.py" "$example/measurements.csv" > "$output/evidence.json" &&
  uv run --project backend --locked fleet-gate evaluate \
    --policy "$example/policy.json" --target "$example/target.json" \
    --evidence "$output/evidence.json" --output "$output/decision.json"
```

The gate prints `block: candidate_miss_ceiling` and exits with code 1. The
baseline missed one of 100 attempts. The candidate missed four of 100 attempts
(three late completions and one unfinished attempt), exceeding the 3% ceiling.
Inspect `"$output/decision.json"` for the counts, thresholds, and digests.

For your own run, export the CSV from your collector and write the expected
target from deployment metadata separately. Use immutable artifact IDs. Mark
a window closed only when the collector can account for all offered attempts,
including attempts that never completed. The gate takes the per-run summaries.
Any request-level traces can stay with your collector.

To trial the same promotion rule in GitHub Actions, use the
[sandbox caller and verification instructions](github-actions.md).
