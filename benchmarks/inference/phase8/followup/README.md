# Phase 8 follow-up protocol

The Phase 8 results in the parent directory are the historical baseline.
This follow-up uses separately authored development and holdout incidents.
The model sees observations only. Python looks up expected categories and
citations after each report is generated.

## Diagnosis

The control uses the original label-only prompt. The candidate describes
what each fault label means and asks specialists to classify the observed
signal from their assigned source. In both versions Python requires citations
from the current case and an aligned time window. Each arm uses the same
local model and the same overall 35-second report deadline.

Before the candidate advances to the fresh holdout, require the combined
and concurrent arms to recognize the three explainable development cases,
cite their reference records, and abstain on the deliberately unaligned case.
The serial arm serves as a latency control using the same separate calls.
On holdout, report every result, citation quality, false accusations,
abstentions, timeouts and report latency. The small synthetic corpus is
an exploratory check. Production release decisions remain evidence-gated.

## GPU qualification

Use a separate installation pinned to vLLM 0.15.1 and Transformers 4.57.3.
Keep the T4, target and draft model revisions fixed. Start with three
deterministic greedy prompts, matching token IDs and finish reasons
between stock and the four-token draft setting. Require observed drafting
activity before starting a performance comparison. The previous 0.10.2
result remains a separate compatibility result.

### Observed qualification results

On the standard vLLM 0.15.1 setting, stock returned all three outputs but the
draft worker exited after loading weights and before returning results. The
matched compact retry used one process, a 1,024-token context, at most eight
sequences and 1,024 batched tokens, and 48% GPU memory utilization. That run
produced active speculative decoding: 9 draft steps, 36 proposed tokens and
21 accepted. Both length-capped probes matched. The early-stop probe returned
stock IDs `[7840, 13]` and draft IDs `[7840, 13, 25462, 13, 21958]`.
Both reported the `stop` finish reason. This fails the exact-output gate
for vLLM 0.15.1, so no serving latency measurements use it.

[Upstream fix #47616](https://github.com/vllm-project/vllm/pull/47616) trims
token IDs and log probabilities beyond a stop string when a speculative
step returns multiple tokens. GitHub reports the fix is an ancestor of
[vLLM 0.34.0](https://github.com/vllm-project/vllm/releases/tag/v0.34.0).
That release is a separate runtime and requires requalification of both
arms.

The compact 0.15.1 log in Colab is `/content/fleet-vllm-0151-compact.log`
with SHA-256
`00805acea4bd1c30fa50b972d0ad732816e4d1461ef4ec19dfe89a7fc307a5ea`.

### Development gate

The ordered rubric was selected on development cases. It prioritizes a
worker exit, then waiting before admission, then healthy operation.
The combined arm uses distinct trace and log citation fields. Python rejects
an ID assigned to the wrong source. With `llama3.2:latest`, every arm
recognized all three explainable development cases with complete reference
citations and abstained on the unaligned case. The [per-case development
results](development-llama3.2.json) and the
[pre-holdout input hashes](holdout-inputs.sha256) are saved here. Both
holdout prompts use temperature zero and seed 17.

### Fresh holdout

There are two crashes, two admission delays, two healthy cases and two cases
that require abstention. Both prompts used the same Ollama model, eight cases,
and 35-second report deadline. The run evaluated the original prompt first.
Consequently latency comparisons across prompts are descriptive.

| Prompt | Arm | Correct | Median report time | Citation precision | Citation recall |
| --- | --- | ---: | ---: | ---: | ---: |
| Original | Combined | 2/8 | 3.14 s | 62.5% | 100% |
| Original | Serial | 2/8 | 5.17 s | 62.5% | 100% |
| Original | Parallel | 2/8 | 4.93 s | 62.5% | 100% |
| Evidence rubric | Combined | 7/8 | 4.25 s | 85.7% | 100% |
| Evidence rubric | Serial | 5/8 | 6.62 s | 62.5% | 91.7% |
| Evidence rubric | Parallel | 5/8 | 5.46 s | 62.5% | 91.7% |

Each arm correctly abstained on both insufficient-evidence cases, made zero
false accusations in two healthy cases, and recorded zero report timeouts.
Citation scores are means over defined per-case scores. Precision was defined
for seven combined evidence-rubric cases and eight cases in every other row.
Recall was defined for six cases in each row.

The combined run called one admission delay healthy despite citing both
correct records. The two specialist runs abstained on a crash and both
admission delays because their inputs led to disagreement or an unavailable
finding. The original prompt returned unknown in every case. The combined
rubric is the stronger advisory candidate on this small suite. The result
does not establish that concurrent specialists improve diagnosis.

See the [original-prompt outcomes](holdout-original-prompt.json) and
[evidence-prompt outcomes](holdout-evidence-prompt.json).

### Fixed-release GPU qualification

On the same T4, vLLM 0.34.0 passed all three compact greedy comparisons.
Tokens, visible text and finish reasons matched. The early-stop probe
returned `[7840, 13]` and visible text `" Green"` in both arms. The draft
arm produced 36 proposals and accepted 21 across nine draft steps. The
qualification log in Colab is `/content/fleet-vllm-0340-qualification.log`
with SHA-256
`154548512424ee73c8cf76d9b8f3a488faaaf028e85501e4244b78b1950059e4`.

The successful 0.34.0 environment resolved PyTorch 2.14.0 and Transformers
5.22.2. Cache both pinned model snapshots before running the offline probes.
With that environment active, run each arm in a fresh process:

```sh
python qualify_draft.py --runtime 0.34.0 --compact stock stock.json
python qualify_draft.py --runtime 0.34.0 --compact draft draft.json
python check_qualification.py stock.json draft.json
```

The offline pilot comes after qualification. Use `--pilot-rounds 3` for a
stock-then-draft block and `--pilot-rounds 2` for a draft-then-stock block.
Warm each workload once per arm. The timer wraps the blocking generation call
and records time until the batch returns. The light workload has one prompt,
the busy workload has eight short prompts, and the mixed workload has four
short and four longer synthetic prompts. Each request has a 32-token cap.
The pilot records output token counts and hashes to check comparability.
This does not measure time to first streamed content, request-arrival
queueing, or stream chunk gaps.

### Offline T4 timing results

The pilot finished all 30 batches. In each workload the output-token hash
matched across all ten observations. Five observations per arm used two
blocks with reversed arm order. Every draft batch took longer than every
stock batch of the same workload.

| Workload | Stock median batch time | Draft median batch time | Draft difference |
| --- | ---: | ---: | ---: |
| Light | 1.056 s | 1.919 s | 82% longer |
| Busy | 1.105 s | 1.786 s | 62% longer |
| Mixed | 1.567 s | 2.075 s | 32% longer |

Keep stock decoding for these T4 workloads. This pilot gives no evidence
that drafting improves completion time under the tested settings. The
result is specific to offline generation on this GPU, runtime, model pair
and four-token draft width. It leaves HTTP and streaming latency unmeasured.
See [all timing samples](offline-pilot-t4.json). The Colab source log is
`/content/fleet-phase8-offline-pilot.log`.
