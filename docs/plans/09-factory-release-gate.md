# Fleet Release Console release gate implementation plan

**Goal**  
Let a team run its own pre-promotion workload and use Fleet's decision as a required CI job. Keep the existing console as an operator and demonstration surface.

**First user**  
A developer running a latency-sensitive service or device workload with a scripted staging deployment and measurable per-attempt deadlines. Pilot on GitHub Actions with a small CPU-only workload. Adopt the existing spec → build → review loop for each phase.

## Where Fleet stands today

The [rollout service](https://github.com/archiips/fleet-release-console/blob/main/backend/fleet_release/rollouts.py) already pairs evidence with operation and configuration IDs, pauses on regression or insufficient evidence, promotes a simulated canary, and evaluates recovery separately. It currently drives a scenario-oriented rollout and dispatches to a known device. The [benchmark runner](https://github.com/archiips/fleet-release-console/blob/main/backend/fleet_release/host_benchmark.py) applies an absolute deadline-miss rule, while the rollout service compares candidate and baseline miss counts with its own settings. Those rules can disagree. [Existing CI](https://github.com/archiips/fleet-release-console/blob/main/.github/workflows/verify.yml) checks Fleet's fixtures and uploads evidence. The missing integration is a decision contract for someone else's workload.

The project already demonstrates why the gate matters. In five C++ laptop burst trials the candidate averaged below 10 ms while missing 36 of 84 deadlines per trial. Each trial paused and had a separate recovery check. Use that as a regression fixture. Use an independent workload to validate adoption. [Benchmark evidence](https://github.com/archiips/fleet-release-console/blob/main/docs/host-benchmark.md)

## Architecture

**Factory prepares candidate → stages candidate → measures baseline and candidate → invokes Fleet → promotes only on pass.** The caller owns deployment, measurement collection, credentials, traffic routing, and rollback. Fleet owns evidence validation, policy evaluation, and an inspectable decision. Version the contract independently of the UI.

Start with an offline CLI and a reusable GitHub Actions workflow. A hosted API adds authentication and availability requirements before the first customer can evaluate a release. A custom GitHub environment protection rule would tie the first release to an environment integration. Kubernetes controllers such as Flagger already do metric-driven canary analysis and automated rollback. Revisit direct integrations once an outside user needs them. Fleet's initial use case is explicit deadline accounting with release-bound evidence that a developer can reproduce offline. [Flagger metrics](https://docs.flagger.app/usage/metrics)

## Phase 1 · Specify the gate and extract the evaluator

- [ ] Add versioned policy and evidence models in `backend/fleet_release/gate.py` and contract fixtures in `backend/tests/fixtures/gate/`. Require a release ID, baseline and candidate artifact or config identities, matched workload identity, explicit deadline and timing window, minimum sample count, and per-run scheduled/completed/late counts. Bind the evaluated result to the evidence and policy digests. Use integer microseconds where timings are supplied.
- [ ] Require `0 ≤ late ≤ completed ≤ scheduled`. Count misses as `late + scheduled - completed`. Reject ambiguous units, mismatched releases or workloads, incomplete windows, and inconsistent counts. V1 requires matched offered counts and a common deadline. Record cold/warm and workload settings in the evidence. Ratify threshold equality and baseline-health rules in examples.
- [ ] Extract pure evaluation with explicit policy settings for baseline health, absolute candidate miss ceiling, and candidate-minus-baseline miss delta. Map legacy behaviors explicitly and add compatibility tests before any caller is migrated. Use `pass`, `block`, and `inconclusive` with stable reason codes. Invalid inputs produce an error and a nonzero exit later.
- **Exit gate:** Threshold boundaries, blocked regression, unhealthy baseline, missing samples, and tampered or mismatched input are covered in `backend/tests/test_gate.py`. Only fully valid passing evidence can clear the gate. Existing rollout, benchmark, and recovery outcomes stay intact.

## Phase 2 · Ship the local command and evidence report

- [x] Expose `fleet-gate evaluate --policy policy.json --target target.json --evidence evidence.json --output decision.json` through `backend/pyproject.toml` and a thin CLI module. Use exit codes 0 for pass, 1 for block, 2 for inconclusive, and 3 for invalid input or evaluation error. Record policy and evidence digests, evaluated IDs, thresholds, counts, reason codes, and evaluator version.
- [x] Add one adapter from the current host benchmark output and one example that starts with external measurements. Put the latter in `examples/release-gate/`. Keep raw traces optional and local by default. Publish a small human-readable summary alongside JSON.
- **Exit gate:** A clean checkout can run healthy, regression, and insufficient-evidence fixtures and observe the expected exit codes. Repeat identical inputs and compare canonical decisions. No API server, model, Kafka, or hardware is needed for the example.

## Phase 3 · Make it a real CI promotion dependency

- [ ] Add a reusable GitHub Actions workflow under `.github/workflows/` that takes a version-pinned evaluator and same-run evidence from a trusted staging job. Upload a redacted decision artifact on non-pass outcomes too. Provide a sample caller with promotion explicitly depending on the gate job's success. Run shadow-only first, then enforce in a sandbox.
- [ ] Keep policy and evaluator revisions protected from changes by the candidate under test. Bind evidence to the expected staged artifact and exact run. Give measurement and evaluation jobs read-only permissions. Keep actual deployment credentials in the protected promotion job. Treat artifact strings as data and avoid shell interpolation.
- **Exit gate:** In a separate repository, healthy evidence reaches a mock promotion. Regression, missing evidence, bad identity, evaluator failure, and timeout each prevent it. Verify job conditions and uploaded decision artifacts. A digest records the bytes evaluated. The workflow's trust boundary determines who may generate them.

Start with the reusable workflow. A protected caller supplies policy and
expected target separately from the staging bundle. The trusted staging
job uploads `evidence.json` and `run.json` with string fields `run_id` and
`run_attempt`, then passes the resulting artifact ID to the gate. A rerun
must stage fresh evidence. The workflow pins the evaluator and the actions
to full commit SHAs. It uploads a redacted result with reason, counts and
digests, and only an explicit pass succeeds. Review which users can change
the caller or upload staging artifacts before enabling enforcement.

Then document a caller that runs in shadow mode by default. In a sandbox,
enable a credential-free mock promotion job behind a successful gate job
and its explicit `pass` output. Exercise the exit-gate cases in the separate
repository and inspect both the job graph and the downloadable summaries.
Use the [sample caller and trial instructions](../../examples/release-gate/github-actions.md).
[Reusable workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows)
· [GitHub Actions security guidance](https://docs.github.com/en/actions/reference/security/secure-use)

## Phase 4 · Verify recovery and pilot with a real consumer

- [x] Define a [separate recovery command](../release-gate-contract.md#verify-a-rollback) that links to the blocked release and a new rollback operation, verifies the previously healthy version is restored, and evaluates fresh measurements. The existing deployer performs the rollback. Keep failed or inconclusive recovery visible and independent of the blocked promotion.
- [ ] Use a real low-risk staging workload with an external operator. Document onboarding friction, configuration and retention needs, and how an operator investigates a block. Add a decision importer or read-only view to the existing console if it helps that pilot. Keep the demo and local rollout journeys usable.
- **Exit gate:** Show one healthy promotion, one blocked candidate, one rollback with verified recovery, and one rollback with incomplete recovery evidence. A successful rollback command alone cannot count as verified recovery.

## Design review and verification

- **Correctness:** Distinguish measured unfinished attempts in a closed window from missing telemetry or an unclosed window. Only measured unfinished attempts enter the miss numerator. Keep a hard candidate ceiling and a separate baseline health check so a bad baseline cannot make a bad candidate pass.
- **Simplicity and maintenance:** Keep one pure evaluator with explicit policy differences for existing callers. Integrate one external workload before expanding the schema to telemetry streams, unequal sample counts, or additional metrics. Keep LLM explanations outside decisions.
- **Security and privacy:** Store bounded artifacts and keep raw payloads, tokens and customer data out of CI summaries. Limit promotion authority to a protected job. Start with a file-based contract and revisit shared API auth, idempotency, and durable storage if pilots justify hosting.
- **Testing and UX:** Use `uv run --project backend --locked python -m pytest backend/tests -q` for backend regression, the scripted benchmark command already in `.github/workflows/verify.yml` for deterministic rollout evidence, and `npm --prefix web run build` plus the existing Playwright suite if the UI changes. Review one complete CI job chain from staged artifact to promotion or block. Each phase ends with its diff and verification results.

**First usable release**  
Phases 1–3. An external repo can adopt the gate and produce audited pass/block decisions without running the Fleet web app. Phase 4 adds the recovery proof and external pilot.
