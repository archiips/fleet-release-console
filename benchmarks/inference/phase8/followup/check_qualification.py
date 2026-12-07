"""Compare two greedy qualification records before any timing run."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("draft", type=Path)
    args = parser.parse_args()
    stock, draft = (json.loads(path.read_text()) for path in (args.stock, args.draft))
    fixed = ("target", "target_revision", "draft", "draft_revision", "runtime",
             "gpu", "attention", "serving", "compact")
    if any(stock[key] != draft[key] for key in fixed):
        parser.error("Qualification fingerprints differ")
    if (stock["arm"], draft["arm"], stock["draft_width"], draft["draft_width"]) != ("stock", "draft", 0, 4):
        parser.error("Expected one draft-disabled and one four-token arm")
    if len(stock["outputs"]) != 3 or len(draft["outputs"]) != 3:
        parser.error("Require all three qualification outputs per arm")
    exact = [before == after for before, after in zip(stock["outputs"], draft["outputs"])]
    draft_tokens = draft["draft_metrics"].get("vllm:spec_decode_num_draft_tokens", 0)
    accepted = draft["draft_metrics"].get("vllm:spec_decode_num_accepted_tokens", 0)
    active = 0 < accepted <= draft_tokens
    passed = all(exact) and active
    print(json.dumps({"passed": passed, "exact": exact, "proposed": draft_tokens, "accepted": accepted}, indent=2))
    if not passed:
        parser.exit(1, "Greedy qualification did not pass\n")


if __name__ == "__main__":
    main()
