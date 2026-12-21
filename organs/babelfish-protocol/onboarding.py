#!/usr/bin/env python3
"""Preview a Babelfish load request or audit a local onboarding trace.

Consumer: START_HERE.md and the operator scanning babelfish.png.
Verifier: test_onboarding.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from babelfish import CHUNK_KEYWORD, build_payload, extract_text_chunk

LOAD_KEY = "sigma_load_request_v1"
LOAD_REQUEST = {"schema": "sigma.load.v1", "target": "sigma-os", "mode": "preview"}
MAX_REQUEST_BYTES = 512
MAX_CARD_BYTES = 8 * 1024 * 1024
REPO_ROOT = Path(__file__).resolve().parents[2]

PHASES = (
    (1, "Load", "Open a read-only preview."),
    (4, "Verify", "Compare the original carrier with a trusted local source checkout."),
    (2, "Discover", "Ask for the setup and boundaries that are still unknown."),
    (8, "Plan", "Review the local dry run, including the target and planned writes."),
    (5, "Approve", "The operator explicitly runs the reviewed local action."),
    (7, "Receipt", "Use the doctor result to close, correct, or revisit the plan."),
)
QUESTIONS = (
    "Coordination: hub and specialists, task graph, or worker queue?",
    "Approval: which actions require an explicit operator decision?",
    "Isolation: one host or multiple devices, and how are private areas isolated?",
    "Compute: which local, free, or paid lanes and quota windows are available?",
    "Lineup: which existing bots and roles should be carried forward?",
    "Privacy: what classes of data must stay local? Answer with categories only.",
)
NEXT_PHASE = dict(zip((None, 1, 4, 2, 8, 5), (1, 4, 2, 8, 5, 7)))
PHASE_IDS = {number for number, _, _ in PHASES}


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"duplicate request field: {key}")
        fields[key] = value
    return fields


def parse_request(raw: str) -> dict[str, str]:
    if len(raw) > MAX_REQUEST_BYTES or len(raw.encode("utf-8")) > MAX_REQUEST_BYTES:
        raise ValueError("load request exceeds the size limit")
    data = json.loads(raw, object_pairs_hook=_unique_fields)
    if data != LOAD_REQUEST:
        raise ValueError("expected a sigma.load.v1 SIGMA-OS preview request")
    return dict(LOAD_REQUEST)


def preview_request(raw: str, *, source: str = "request_only", previous: str | None = None) -> dict[str, object]:
    req = parse_request(raw)
    out: dict[str, object] = {
        "status": "preview",
        "request": req,
        "source": source,
        "authorized": False,
        "phases": [{"id": number, "name": name, "goal": goal} for number, name, goal in PHASES],
        "discovery": list(QUESTIONS),
    }
    if source == "request_only":
        canon = json.dumps(req, sort_keys=True, separators=(",", ":")).encode("utf-8")
        out["event"] = {"id": f"load-{hashlib.sha256(canon).hexdigest()[:12]}", "phase": 1, "previous": previous}
    return out


def preview_image(image: Path, repo: Path, *, previous: str | None = None) -> dict[str, object]:
    if not repo.is_dir():
        raise ValueError("checkout directory is missing")
    if not image.is_file():
        raise ValueError("expected a local PNG file")
    with image.open("rb") as stream:
        raw = stream.read(MAX_CARD_BYTES + 1)
    if len(raw) > MAX_CARD_BYTES:
        raise ValueError("load card exceeds the size limit")
    request = extract_text_chunk(raw, LOAD_KEY)
    preview = preview_request(request, source="checkout_metadata_matched", previous=previous)
    provenance = json.loads(extract_text_chunk(raw, CHUNK_KEYWORD), object_pairs_hook=_unique_fields)
    expected = build_payload(repo)
    if not expected["source_files"] or provenance != expected:
        raise ValueError("carrier source metadata differs from the checkout")
    preview["source"] = "checkout_metadata_matched"
    preview["source_root"] = expected["merkle_root"]
    preview["event"] = {
        "id": f"verify-{expected['merkle_root'][:12]}",
        "phase": 4,
        "previous": previous,
        "source_root": expected["merkle_root"],
    }
    return preview


def audit_readback(events: object) -> dict[str, object]:
    """Measure the intent-to-receipt line in one caller-supplied onboarding trace."""
    if not isinstance(events, list):
        raise ValueError("readback must be an array of events")
    seen: set[str] = set()
    previous_id = previous_phase = None
    plan_id = approval_id = plan_target = None
    continuous = oriented = True
    related = None
    returns = claimed = reported = delivered = 0
    last_delivered = False

    for event in events:
        if not isinstance(event, dict):
            raise ValueError("readback event must be an object")
        event_id, phase = event.get("id"), event.get("phase")
        if not isinstance(event_id, str) or not event_id.strip() or event_id in seen:
            raise ValueError("readback event IDs must be unique nonempty strings")
        if type(phase) is not int or phase not in PHASE_IDS:
            raise ValueError("readback event has an unknown phase")
        seen.add(event_id)
        continuous = continuous and event.get("previous") == previous_id
        plan_return = previous_phase == 7 and phase == 8 and not last_delivered
        oriented = oriented and (phase == NEXT_PHASE.get(previous_phase) or plan_return)

        if phase == 8:
            returns += int(continuous and oriented and plan_return)
            plan_id, approval_id, plan_target = event_id, None, event.get("target")
        elif phase == 5:
            claimed += 1
            target_ok = (plan_target is None and event.get("target") is None) or (event.get("target") == plan_target)
            bound = plan_id is not None and event.get("plan") == plan_id and target_ok
            approval_id = event_id if bound else None
            related = related is not False and bound
        elif phase == 7:
            outcome = event.get("outcome")
            if outcome not in ("pass", "fail"):
                raise ValueError("receipt outcome must be pass or fail")
            target_ok = (plan_target is None and event.get("target") is None) or (event.get("target") == plan_target)
            bound = approval_id is not None and event.get("plan") == plan_id and event.get("approval") == approval_id and target_ok
            related = related is not False and bound
            reported += int(outcome == "pass")
            last_delivered = continuous and oriented and bound and outcome == "pass"
            delivered += int(last_delivered)
            approval_id = None

        previous_id, previous_phase = event_id, phase

    return {
        "status": "readback",
        "authorized": False,
        "continuity": continuous if events else None,
        "orientation": oriented if events else None,
        "curvature": returns,
        "relationship": related,
        "claimed": claimed,
        "reported_passes": reported,
        "delivered": delivered,
        "gamma": 1 - delivered / claimed if claimed else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--request", help="Plain JSON from the QR scan.")
    inputs.add_argument("--image", type=Path, help="Original minted Babelfish PNG.")
    inputs.add_argument("--readback", type=Path, help="Local, observed onboarding event array.")
    parser.add_argument("--repo", type=Path, default=REPO_ROOT, help="Trusted source checkout for an original PNG.")
    parser.add_argument("--previous", default=None, help="Prior observed event ID for readback chaining.")
    args = parser.parse_args(argv)
    try:
        if args.readback:
            if not args.readback.is_file():
                raise ValueError("expected a local readback JSON file")
            events = json.loads(args.readback.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
            preview = audit_readback(events)
        else:
            preview = preview_image(args.image, args.repo, previous=args.previous) if args.image else preview_request(args.request, previous=args.previous)
    except (OSError, ValueError, KeyError, RecursionError) as error:
        print(json.dumps({"status": "rejected", "reason": str(error), "authorized": False}))
        return 2
    print(json.dumps(preview, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
