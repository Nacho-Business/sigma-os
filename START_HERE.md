# Load SIGMA-OS

Attach [babelfish.png](babelfish.png) to a vision chat and ask, "Open a read-only SIGMA-OS onboarding preview." A phone scan shows a plain JSON request for the same preview. The seal pairs intent with proof. The cyan gate marks the operator's decision, and `142857` returns the receipt at step 7 to the next load.

## First quest - Bring one export home

Before running full setup, you can optionally save a copy of one export in a local folder you control and inspect it offline with metadata only:

```bash
python organs/babelfish-protocol/local_inventory.py "my-exports"
```

The round closes when the inventory finds a recognized export or document format. You get the count, size, and formats from filesystem metadata without opening file contents. An empty folder keeps the quest open. A ZIP counts as one archive. Use `--json` if you want to keep a structured summary with your copy.

## 1 Load

The BabelFish is an optical entry point. A chat can read its visible text and ask the discovery questions. A local reader can accept the exact scanned request:

```bash
python organs/babelfish-protocol/onboarding.py --request '{"schema":"sigma.load.v1","target":"sigma-os","mode":"preview"}'
```

The output includes a phase-1 `event` object with a deterministic `id`.

## 4 Verify

Establish the expected source revision independently. Keep the original PNG for local checks. To check its embedded request and its correspondence to that checkout:

```bash
python organs/babelfish-protocol/onboarding.py --image babelfish.png --repo . --previous <load_event_id>
```

The output includes a phase-4 `event` object anchored to `source_root`. A scan or re-encoded screenshot can still supply the preview request. Its original PNG metadata may be absent. This preview compares the metadata to the checkout. Use the existing `babelfish.py verify` command for full carrier verification. Establish publisher identity independently.

## 2 Discover

Use answers the operator has already provided. Ask only for missing information and label unknowns.

| Question | What it changes |
| --- | --- |
| Hub and specialists, task graph, or worker queue? | Coordination path |
| Which actions require an explicit owner decision? | Approval scope |
| One host or multiple devices? How are they isolated? | Machine and filesystem boundaries |
| Which local, free, or paid lanes and quota windows are available? | Resource and spend limits |
| Which existing bots and roles should carry forward? | Roster and integration path |
| What classes of data stay local? | What may be shared across seats |

Share roles, limits, and privacy categories in chat. Keep credentials, personal paths, and specific private records on the operator's machine.

## 8 Plan

For a **chat-only preview**, return the setup, unresolved questions, a proposed first action, and how to verify it. The operator can stop here.

For **AOS or UCF**, keep the operator's existing coordination and approval model. Start with the read-only profile drift check described in [AOS Interop](interop/AOS_INTEROP.md). Treat sealing profiles or changing routing as separate decisions.

For a **local seed**, inspect the trusted checkout and run the workspace preview:

```bash
python boot/mag_grow.py --probe --repo .
python boot/mag_grow.py --init-spec mag_spec.json --mode sovereign-fleet
python boot/mag_grow.py --spec mag_spec.json --home sigma-workspace --dry-run --previous <discover_event_id>
```

The probe checks the local Ollama endpoint. The second command writes the starter spec locally. Use `--mode aos-guardrails --aos-profiles <dir>` for an existing AOS setup. The dry run writes no files and emits `plan_id`, `target`, and a phase-8 `event`. Review the actual spec, target, and planned file actions, including provider and paid-fallback settings, before approving.

## 5 Approve

For the approved local seed only, bind `--apply` to the reviewed `plan_id` and the same target:

```bash
python boot/mag_grow.py --spec mag_spec.json --home sigma-workspace --apply --approved-plan <plan_id> --previous <plan_id>
```

If the spec, target, or overwrite mode differs from the dry run, `--apply` fails closed without writing files. On success, it records `plan_id`, `approval_id`, and `target` in `.config_seal.json` and emits a phase-5 `event` referencing `plan` and `target`.

Hardware enrollment is a separate owner decision with live proof. Follow [Fleet](fleet/README.md) for that step.

## 7 Receipt

Run the doctor against the same target, reference checkout, and bound IDs:

```bash
python boot/mag_grow.py --doctor --repo . --home sigma-workspace --expected-plan <plan_id> --expected-approval <approval_id> --previous <approval_id> --json
```

The doctor checks the seal, organs, permissions, target, plan binding, and approval binding, and emits `receipt_id` plus a phase-7 `event` carrying `plan`, `approval`, `target`, and `outcome`. Keep the target path in the local record. A doctor failure returns to the plan with the observed cause. A pass makes the verified setup available for the next seat. A useful discrepancy can become a self-steal proposal with a source receipt, one scoped change, and a falsifier.

### Read back the line

The Thin Line hypothesis supplies four checks for a local trace. Steiner's warning about blending an observation with details added in description supplies the recording discipline. Preserve the observed IDs and outcome before interpreting the trace. [The Way of Initiation](https://www.gutenberg.org/cache/epub/39986/pg39986-images.html)

| Property | Recorded check |
| --- | --- |
| Continuity | Each event references its observed predecessor. |
| Orientation | The events follow `142857`. An observed undelivered receipt can lead to a fresh plan. |
| Curvature | Count the connected returns from receipt to plan. |
| Relationship | Approval and receipt identify the exact plan and target, and the receipt identifies the approval. |

Collect the `event` objects emitted directly by `onboarding.py` (phases 1 and 4), your discovery record (phase 2), and `mag_grow.py` (phases 8, 5, and 7) into one local JSON array in observed order:

```bash
python organs/babelfish-protocol/onboarding.py --readback trace.json
```

A minimal synthetic happy path is:

```json
[
  {"id":"load","phase":1},
  {"id":"verify","phase":4,"previous":"load"},
  {"id":"discover","phase":2,"previous":"verify"},
  {"id":"plan","phase":8,"previous":"discover","target":"sigma-workspace"},
  {"id":"approve","phase":5,"previous":"plan","plan":"plan","target":"sigma-workspace"},
  {"id":"receipt","phase":7,"previous":"approve","plan":"plan","approval":"approve","target":"sigma-workspace","outcome":"pass"}
]
```

The readback uses the estate Smith Chart convention `Gamma = 1 - delivered / claimed`. A claim is a phase 5 event. Delivery requires a connected, correctly ordered passing receipt bound to the current approval, plan, and target (when `target` is present). Zero claims returns `null`. Retain both the raw passing count and the qualified delivery count. The falsifier is a passing receipt for an old plan or different target clearing the same check as a correctly bound receipt.

For additional operating details, see [README](README.md), [Constitution](CONSTITUTION.md), [Laws](LAWS.md), and the [agent index](llms.txt).
