"""Cold checks for the QR/PNG intake and the authority boundary."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from babelfish import embed_text_chunk, mint_carrier
from onboarding import LOAD_KEY, LOAD_REQUEST, audit_readback, main, preview_image, preview_request

BOOT_DIR = Path(__file__).resolve().parents[2] / "boot"
if str(BOOT_DIR) not in sys.path:
    sys.path.insert(0, str(BOOT_DIR))

from mag_grow import apply_spec, run_doctor, synthesize_spec  # noqa: E402


def test_qr_request_returns_preview_without_authority(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--request", json.dumps(LOAD_REQUEST)]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["authorized"] is False
    assert preview["source"] == "request_only"
    assert [phase["id"] for phase in preview["phases"]] == [1, 4, 2, 8, 5, 7]
    assert len(preview["discovery"]) == 6


@pytest.mark.parametrize("request_text", [
    '{"schema":"sigma.load.v1","target":"sigma-os","mode":"apply"}',
    '{"schema":"sigma.load.v1","target":"sigma-os","mode":"preview","owner":true}',
    '{"schema":"sigma.load.v1","target":"sigma-os","mode":"apply","mode":"preview"}',
    "x" * 513,
])
def test_invalid_request_is_rejected(request_text: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--request", request_text]) == 2
    assert json.loads(capsys.readouterr().out)["authorized"] is False


def test_original_card_requires_matching_checkout_and_preview_mode(tmp_path: Path) -> None:
    repo = tmp_path / "source"
    repo.mkdir()
    source = repo / "README.md"
    source.write_text("# Example\n", encoding="utf-8")
    image = tmp_path / "babelfish.png"
    mint_carrier(repo, image)
    preview = preview_image(image, repo)
    assert preview["source"] == "checkout_metadata_matched"
    assert len(preview["source_root"]) == 64
    assert preview["authorized"] is False

    original = image.read_bytes()
    edited = {**LOAD_REQUEST, "mode": "apply"}
    image.write_bytes(embed_text_chunk(original, LOAD_KEY, json.dumps(edited)))
    with pytest.raises(ValueError, match="preview request"):
        preview_image(image, repo)

    image.write_bytes(original)
    source.write_text("# Changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="source metadata differs"):
        preview_image(image, repo)


def _trace() -> list[dict[str, object]]:
    return [
        {"id": "load", "phase": 1},
        {"id": "verify", "phase": 4, "previous": "load"},
        {"id": "discover", "phase": 2, "previous": "verify"},
        {"id": "plan", "phase": 8, "previous": "discover"},
        {"id": "approve", "phase": 5, "previous": "plan", "plan": "plan"},
        {"id": "receipt", "phase": 7, "previous": "approve", "plan": "plan", "approval": "approve", "outcome": "pass"},
    ]


def test_readback_distinguishes_a_stale_green_receipt(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    events = _trace()
    good = audit_readback(events)
    events[-1]["plan"] = "old-plan"
    trace_file = tmp_path / "trace.json"
    trace_file.write_text(json.dumps(events), encoding="utf-8")
    assert main(["--readback", str(trace_file)]) == 0
    stale = json.loads(capsys.readouterr().out)
    assert (good["claimed"], good["reported_passes"]) == (stale["claimed"], stale["reported_passes"]) == (1, 1)
    assert (good["gamma"], stale["gamma"]) == (0, 1)
    assert stale["continuity"] and stale["orientation"] and not stale["relationship"]
    assert stale["authorized"] is False


@pytest.mark.parametrize(("phase", "field", "value", "failed_axis"), [
    (2, "previous", "absent", "continuity"),
    (2, "phase", 8, "orientation"),
])
def test_readback_exposes_a_break_or_reversed_progress(phase: int, field: str, value: object, failed_axis: str) -> None:
    events = _trace()
    next(event for event in events if event["phase"] == phase)[field] = value
    result = audit_readback(events)
    assert result[failed_axis] is False and result["delivered"] == 0


def test_failed_receipt_can_return_to_a_new_plan() -> None:
    events = _trace()
    events[-1]["outcome"] = "fail"
    events += [
        {"id": "plan2", "phase": 8, "previous": "receipt"},
        {"id": "approve2", "phase": 5, "previous": "plan2", "plan": "plan2"},
        {"id": "receipt2", "phase": 7, "previous": "approve2", "plan": "plan2", "approval": "approve2", "outcome": "pass"},
    ]
    result = audit_readback(events)
    assert result["curvature"] == 1 and result["orientation"] is True
    assert (result["claimed"], result["delivered"], result["gamma"]) == (2, 1, 0.5)


def test_empty_and_duplicate_readback() -> None:
    empty = audit_readback([])
    assert empty["gamma"] is None and empty["continuity"] is None and empty["relationship"] is None
    events = _trace()
    events.append(events[-1])
    with pytest.raises(ValueError, match="unique"):
        audit_readback(events)


def test_mag_grow_emitted_events_feed_readback_directly_and_reject_stale_receipt(tmp_path: Path) -> None:
    repo = tmp_path / "seed"
    repo.mkdir()
    (repo / "README.md").write_text("# Seed\n", encoding="utf-8")
    image = tmp_path / "babelfish.png"
    mint_carrier(repo, image)

    load_ev = preview_request(json.dumps(LOAD_REQUEST))["event"]
    verify_ev = preview_image(image, repo, previous=load_ev["id"])["event"]
    discover_ev = {"id": "discover-1", "phase": 2, "previous": verify_ev["id"]}

    home = tmp_path / "workspace"
    spec1 = synthesize_spec({"ollama_models": ["gemma:2b"], "env_key_names": ["OPENROUTER_API_KEY"]}, mode="sovereign-fleet")
    dry1 = apply_spec(spec1, home, dry_run=True, previous=discover_ev["id"])
    app1 = apply_spec(spec1, home, dry_run=False, approved_plan=dry1["plan_id"], by="owner", previous=dry1["plan_id"])
    doc1 = run_doctor(home, expected_plan=dry1["plan_id"], expected_approval=app1["approval_id"], previous=app1["approval_id"])

    plan1_res = audit_readback([load_ev, verify_ev, discover_ev, dry1["event"], app1["event"], doc1["event"]])
    assert (plan1_res["claimed"], plan1_res["reported_passes"], plan1_res["delivered"], plan1_res["gamma"]) == (1, 1, 1, 0)
    assert plan1_res["relationship"] is True

    spec2 = json.loads(json.dumps(spec1))
    spec2["profiles"]["offline-local"]["model"] = "qwen2.5-coder:7b"
    dry2 = apply_spec(spec2, home, dry_run=True, overwrite_profiles=True, previous=discover_ev["id"])
    app2 = apply_spec(spec2, home, dry_run=False, overwrite_profiles=True, approved_plan=dry2["plan_id"], by="owner", previous=dry2["plan_id"])
    doc2 = run_doctor(home, expected_plan=dry2["plan_id"], expected_approval=app2["approval_id"], previous=app2["approval_id"])

    stale_doc = {**doc1["event"], "previous": app2["approval_id"]}
    stale_res = audit_readback([load_ev, verify_ev, discover_ev, dry2["event"], app2["event"], stale_doc])
    assert (stale_res["claimed"], stale_res["reported_passes"], stale_res["delivered"], stale_res["gamma"]) == (1, 1, 0, 1)
    assert stale_res["relationship"] is False

    cur_res = audit_readback([load_ev, verify_ev, discover_ev, dry2["event"], app2["event"], doc2["event"]])
    assert (cur_res["claimed"], cur_res["reported_passes"], cur_res["delivered"], cur_res["gamma"]) == (1, 1, 1, 0)
    assert cur_res["relationship"] is True

    wrong_target_doc = {**doc2["event"], "target": str(tmp_path / "other-workspace")}
    target_res = audit_readback([load_ev, verify_ev, discover_ev, dry2["event"], app2["event"], wrong_target_doc])
    assert (target_res["claimed"], target_res["reported_passes"], target_res["delivered"], target_res["gamma"]) == (1, 1, 0, 1)
    assert target_res["relationship"] is False

