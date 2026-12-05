# Local investigator evaluation

The extended suite replays six synthetic incidents through the rollout service.
It compares the stored pause reason and rule-based summary with the optional
local model report. These are synthetic cases with an expected observed
symptom. They do not establish that the model can discover an unknown root cause.

## Reproduce

From `backend/`, with Ollama running and the selected model installed:

```sh
FLEET_OLLAMA_MODEL=phi4-mini:latest uv run --locked python -m fleet_release.investigator.evaluate --suite extended
```

The JSON includes the independent expected reason, the rule outcome, whether the
validated model category matches, and wall-clock time for each investigation.
References are checked against the incident records. Judge the explanation's
claims separately.

## Recorded run

December 5, 2026. Local Ollama, `phi4-mini:latest`, one request per case. The
order shown is the run order. No controlled warm-up or repeated timing trials
were used.

| Case | Expected pause reason | Model result | Seconds |
| --- | --- | --- | ---: |
| Regression | Deadline regression | Matching category and valid references | 19.17 |
| Missing acknowledgment | Acknowledgment timeout | Matching category and valid references | 4.38 |
| Missing measurements | Insufficient evidence | Matching category and valid references | 11.78 |
| Short measurement window | Insufficient evidence | Matching category and valid references | 7.78 |
| Unmatched measurement windows | Insufficient evidence | Report failed validation | 7.91 |
| Stale acknowledgment | Acknowledgment timeout | Matching category and valid references | 8.45 |

Rules matched six of six. The model produced five accepted reports out of six,
all with the expected category. The pause reason is supplied to the model, so
the category score measures whether it preserves the known reason. It is not an
independent diagnostic accuracy score.

The regression report accurately surfaced 8 late readings out of 20 against a
zero-miss baseline, though its prose used a shorthand record label. The
missing-measurements report counted a confirmed command as one sample. The
short-window report treated two measurement records as two completed samples,
even though each record summarized five completions. These examples passed
reference validation while misstating a fact. The rule summary remains the
authoritative explanation of why the release stopped.
