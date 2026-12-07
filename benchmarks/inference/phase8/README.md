# Draft decoding and incident diagnosis

Start with the [phase plan](../../../docs/plans/08-faster-inference-and-incident-diagnosis.md).
The draft contract accepts matched version 3 artifacts. The local and public
interfaces preserve the older artifact formats. The showcase explains the
algorithms with labeled illustrations.

The [follow-up report](followup/README.md) records the fixed-runtime T4
qualification, offline timing pilot, and fresh diagnosis holdout.

## Draft comparison

Qualify stock and draft-enabled vLLM servers separately with the same pinned
target, tokenizer, precision, engine, attention backend and GPU. Confirm the
draft configuration works, produces proposals and preserves greedy output on
fixed prompts, including early stops and caps. Use the engine's documented
draft-model settings for the pinned release.

From `backend/`, use the existing `fleet_release.inference_runner capture`
command for both warmed captures. Supply the same experiment and environment
JSON, with `--config '{"draft_width":0}'` for stock and a width of 2, 4 or 8
for draft. The environment contains the GPU, driver, runtime, model revision,
tokenizer revision, draft model and revision, attention and target precision.

```sh
cd backend
PYTHONPATH=. uv run --locked python ../benchmarks/inference/phase8/compare_draft.py \
  baseline.json candidate.json comparison.json --source gpu --workload mixed \
  --checks greedy-checks.json --counters draft-counters.json --min-improvement-ms 20
```

Generate `greedy-checks.json` with `check_greedy.py STOCK_URL DRAFT_URL MODEL OUTPUT`
while both qualified endpoints are available on loopback. Use
`summarize_draft.py OUTPUT PAIR_JSON...` to compare at least five pairs
from the same frozen workload.
Counters contain `proposed`, `accepted` and optional `verification_steps`.
Missing GPU counters or failed output checks make the report inconclusive.
The threshold in the example is a placeholder. Freeze it from pilot data
before measuring light, busy or mixed traffic. No Phase 8 GPU performance result was collected.

### T4 compatibility result

The stock arm returned token IDs and finish reasons for three greedy probes
on a Tesla T4 with driver 580.82.07, vLLM 0.10.2, Transformers 4.57.3,
PyTorch 2.8.0 and V1 Triton attention. The target was
Qwen2.5-1.5B-Instruct at `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`
with its tokenizer pinned to the same revision. The planned 4-token draft
used Qwen2.5-0.5B-Instruct at `7ae557604adf67be50417f59c2c2f167def9a775`.
Both arms used FP16, a 4,096-token context cap, eager execution, and
prefix caching disabled.

The candidate stopped during initialization with
`NotImplementedError: Speculative decoding with draft model is not supported yet.`
There were no candidate tokens, counters or comparative timings. This
qualifies the stock probe and establishes a blocker for this pinned draft
configuration. A different vLLM runtime needs a fresh qualification of both
arms. See the [versioned vLLM guide](https://docs.vllm.ai/en/v0.10.2/features/spec_decode.html).

The Colab probe log is `/content/fleet-phase8-gpu-probe.log` with SHA-256
`8220808f0c12c05a18bd492a0e53a7f936d2b6bc1ca15991658420052746b64a`.

## Diagnosis evaluation

Run from `backend/` with the [local Ollama setup](../../../docs/local-llm.md).
Start on development fixtures before scoring the holdout cases.

```sh
PYTHONPATH=. uv run --locked python ../benchmarks/inference/phase8/evaluate_incidents.py --split development
PYTHONPATH=. uv run --locked python ../benchmarks/inference/phase8/evaluate_incidents.py --split holdout
```

Each output row reports the control arm, cited evidence, decision, accuracy,
citation precision and recall, and total latency. The model receives only
its assigned facts. Python validates citation ownership, checks run identity
and matches aligned timestamps. The T4 example uses a sanitized fault and
reconstructed request timing. The other cases are synthetic. An initial real-model holdout ran on the local Mac with Ollama and
`llama3.2:latest` (digest beginning `a80c4f17acd5`). Both specialist roles
shared that model and host. See [per-case evidence](llama3.2-holdout.json).

| Arm | Correct | Median report latency | Appropriate abstentions | Healthy false accusations |
| --- | ---: | ---: | ---: | ---: |
| Combined | 2 of 5 | 3.19 s | 2 of 2 | 0 of 1 |
| Serial specialists | 2 of 5 | 4.80 s | 2 of 2 | 0 of 1 |
| Concurrent specialists | 2 of 5 | 4.31 s | 2 of 2 | 0 of 1 |

All three arms returned unknown on every case and missed both faults and
the healthy label. The five-case run supports no adoption or latency
claim. Development also returned unknown in all three arms, with two
deadline expirations. This pilot did not collect token usage.
