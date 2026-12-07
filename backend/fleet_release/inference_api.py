"""Local evidence import and review for inference benchmarks."""

from datetime import UTC, datetime
import hashlib

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from typing import Annotated, Literal

from .inference_benchmark import Comparison, evaluate, sample
from .inference_draft import DraftComparison, evaluate_draft
from .inference_multi import MultiComparison, evaluate_multi
from .inference_replay import sample_multi
from .investigator import ollama_json

router = APIRouter(prefix="/api/inference")
ARTIFACT = TypeAdapter(Annotated[Comparison | MultiComparison | DraftComparison, Field(discriminator="schema_version")])
MAX_BYTES = 2 * 1024 * 1024


def save(request, comparison):
    artifact = comparison.model_dump(mode="json")
    digest = hashlib.sha256(comparison.model_dump_json().encode()).hexdigest()
    if isinstance(comparison, DraftComparison):
        metrics = evaluate_draft(comparison)
    elif isinstance(comparison, MultiComparison):
        metrics = evaluate_multi(comparison)
    else:
        metrics = evaluate(comparison)
    record = {"id": digest, "artifact": artifact, **metrics}
    with request.app.state.fleet.storage.update() as state:
        # Keep derived history bounded, independent of the sensor rollout.
        reports = state.setdefault("inference_reports", {})
        if digest not in reports:
            if len(reports) == 10:
                reports.pop(next(iter(reports)))
            reports[digest] = record
    return reports[digest]


def lookup(request, report_id):
    record = request.app.state.fleet.snapshot().get("inference_reports", {}).get(report_id)
    if record is None:
        raise HTTPException(404, "Inference report not found")
    return record


@router.post("/sample")
def load_sample(request: Request):
    return save(request, sample())


@router.post("/sample/multi")
def load_multi_sample(request: Request):
    return save(request, sample_multi())


@router.post("/reports")
async def upload(request: Request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Maximum artifact size is 2 MiB")
        body.extend(chunk)
    try:
        comparison = ARTIFACT.validate_json(bytes(body))
    except ValidationError as error:
        issues = error.errors(include_input=False, include_context=False, include_url=False)
        raise HTTPException(422, "; ".join(issue["msg"] for issue in issues[:3])) from error
    return save(request, comparison)


@router.get("/reports/{report_id}")
def read(request: Request, report_id: str):
    return lookup(request, report_id)


class Proposal(BaseModel):
    experiment: Literal["repeat_mixed_load", "isolate_short_requests", "restore_baseline"]


@router.post("/reports/{report_id}/investigate")
def investigate(request: Request, report_id: str):
    record = lookup(request, report_id)
    try:
        result = ollama_json(Proposal.model_json_schema(),
                             "Choose one read-only follow-up experiment supported by these metrics. "
                             "Repeat mixed load, isolate short requests, or restore the baseline and compare.",
                             {key: record[key] for key in ("decision", "summaries")})
        proposal = Proposal.model_validate(result)
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise HTTPException(503, "Local investigator unavailable or returned an invalid proposal") from error

    with request.app.state.fleet.storage.update() as state:
        saved = state.get("inference_reports", {}).get(report_id)
        if saved is None:
            raise HTTPException(404, "Inference report not found")
        saved["followup"] = {"experiment": proposal.experiment, "approved_at": None}
    return saved["followup"]


@router.post("/reports/{report_id}/approve")
def approve(request: Request, report_id: str, proposal: Proposal):
    with request.app.state.fleet.storage.update() as state:
        saved = state.get("inference_reports", {}).get(report_id)
        if saved is None:
            raise HTTPException(404, "Inference report not found")
        followup = saved.get("followup")
        if followup is None or followup["experiment"] != proposal.experiment:
            raise HTTPException(409, "The selected proposal is no longer current")
        if followup["approved_at"] is None:
            followup["approved_at"] = datetime.now(UTC).isoformat()
    return followup
