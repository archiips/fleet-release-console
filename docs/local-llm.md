# Run the local incident investigator

Fleet Release Console can ask a local language model to explain a paused
rollout. This is optional. The console can run a rollout, detect a regression,
and roll back with no model installed.

## Set up Ollama

1. Install and start [Ollama](https://ollama.com/download). If Ollama is
   already running, use the existing instance. For a CLI-only installation,
   run `ollama serve` in another terminal.
2. Download a model to your machine. The console defaults to `qwen3:4b`.

   ```sh
   ollama pull qwen3:4b
   ollama list
   ```

3. Start the backend from the repository root.

   ```sh
   cd backend
   uv sync --locked
   FLEET_OLLAMA_MODEL=qwen3:4b uv run --locked uvicorn fleet_release.api:app
   ```

4. Start the frontend using the [simulator instructions](../README.md#run-the-simulator).
   Select **Measured regression**, click **Start rollout**, then choose
   **Investigate incident** once it pauses. Open a cited measurement to see
   the original record.

The repository contains the integration code and prompt. Ollama downloads and
stores the model weights outside the repository. The backend sends requests to
`http://127.0.0.1:11434/api/chat`. No API key is needed for the local path.

## Choose and check a model

Ollama is the runtime. Qwen and Phi are examples of models it can run.
Set `FLEET_OLLAMA_MODEL` to the exact tag from `ollama list` to try another
locally runnable model. Start with the configured Qwen default or use
`phi4-mini:latest`, which passed the recorded three-case smoke run. A different
model may trade response time or memory use for explanation quality. The current
adapter expects Ollama's local chat endpoint and schema-constrained responses.
A hosted model API would need a separate adapter and data-handling decision.
[Qwen3 model variants](https://ollama.com/library/qwen3), [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

From `backend/`, replay the same three synthetic cases with your chosen tag:

```sh
FLEET_OLLAMA_MODEL=qwen3:4b uv run --locked python -m fleet_release.investigator.evaluate
```

The script prints the expected cause, response status, report, and elapsed time
for a measured regression, a missing acknowledgment, and missing measurements.
Compare the explanation with the known scenario. Check for unsupported claims
and inspect the cited records. Rule-based summaries provide a comparison point.
A syntactically valid report with real evidence IDs can still make a factual
error. See the [investigator checklist](plans/03-local-investigator.md) for the
recorded run and remaining evaluation work.

## What the model can do

The model sees the pause reason, relevant rollout policy, and a bounded set of
incident records. It returns a likely cause category, an explanation, evidence
IDs, and a suggested next check. The backend validates the format and evidence
membership and stores the result with the matching rollout.

Rollout rules decide whether to pause or promote. An operator approves
rollback. The current integration passes evidence in the request, and live
lookup tools are still a follow-up. If the model is unavailable or its output
fails validation, the dashboard retains the rule-based summary and the
rollout controls.

## Troubleshooting

- **Local model unavailable:** Check that Ollama is running, confirm the tag in
  `ollama list`, and restart the backend after changing its environment. The
  adapter uses a 20-second HTTP timeout. A slow first run may benefit from a
  smaller local model.
- **Report failed evidence validation:** Rerun the smoke cases with the selected
  model and inspect the response. Try a known working tag if the model
  repeatedly generates invalid fields or unrelated record IDs.
