# Load SIGMA-OS

Attach [babelfish.png](babelfish.png) to a vision chat and ask, "Open a read-only SIGMA-OS onboarding preview." A phone scan shows a plain JSON request for the same preview. The seal pairs intent with proof. The cyan gate marks the operator's decision, and `142857` returns the receipt at step 7 to the next load.

## 1 Load

The BabelFish is an optical entry point. A chat can read its visible text and ask the discovery questions. A local reader can accept the exact scanned request:

```bash
python organs/babelfish-protocol/onboarding.py --request '{"schema":"sigma.load.v1","target":"sigma-os","mode":"preview"}'
```

## 4 Verify

Establish the expected source revision independently. Keep the original PNG for local checks. To check its embedded request and its correspondence to that checkout:

```bash
python organs/babelfish-protocol/onboarding.py --image babelfish.png --repo .
```

A scan or re-encoded screenshot can still supply the preview request. Its original PNG metadata may be absent. This preview compares the metadata to the checkout. Use the existing `babelfish.py verify` command for full carrier verification. Establish publisher identity independently.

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
python boot/mag_grow.py --spec mag_spec.json --home sigma-workspace --dry-run
```

The probe checks the local Ollama endpoint. The second command writes the starter spec locally. Use `--mode aos-guardrails --aos-profiles <dir>` for an existing AOS setup. Review the actual spec and planned file actions, including provider and paid-fallback settings, before approving the local target.

## 5 Approve

For the approved local seed only, use the reviewed spec and the same target:

```bash
python boot/mag_grow.py --spec mag_spec.json --home sigma-workspace --apply
```

Hardware enrollment is a separate owner decision with live proof. Follow [Fleet](fleet/README.md) for that step.

## 7 Receipt

Run the doctor against the same target and reference checkout:

```bash
python boot/mag_grow.py --doctor --repo . --home sigma-workspace --json
```

Record the chosen path, source revision, local action, and doctor outcome. Keep the target path in the local record. A doctor failure returns to the plan with the observed cause. A pass makes the verified setup available for the next seat. A useful discrepancy can become a self-steal proposal with a source receipt, one scoped change, and a falsifier.

### Read back the line

The Thin Line hypothesis supplies four checks for a local trace. Steiner's warning about blending an observation with details added in description supplies the recording discipline. Preserve the observed IDs and outcome before interpreting the trace. [The Way of Initiation](https://www.gutenberg.org/cache/epub/39986/pg39986-images.html)

| Property | Recorded check |
| --- | --- |
| Continuity | Each event references its observed predecessor. |
| Orientation | The events follow `142857`. An observed undelivered receipt can lead to a fresh plan. |
| Curvature | Count the connected returns from receipt to plan. |
| Relationship | Approval and receipt identify the exact plan, and the receipt identifies the approval. |

Supply one local event array, in observed order. Each event has `id`, `phase`, and `previous` (omit `previous` or use `null` for the first event). Phase 5 carries `plan`. Phase 7 carries `plan`, `approval`, and `outcome` (`pass` or `fail`). Use the IDs of those observed events for the references. A minimal synthetic happy path is:

```json
[
  {"id":"load","phase":1},
  {"id":"verify","phase":4,"previous":"load"},
  {"id":"discover","phase":2,"previous":"verify"},
  {"id":"plan","phase":8,"previous":"discover"},
  {"id":"approve","phase":5,"previous":"plan","plan":"plan"},
  {"id":"receipt","phase":7,"previous":"approve","plan":"plan","approval":"approve","outcome":"pass"}
]
```

```bash
python organs/babelfish-protocol/onboarding.py --readback trace.json
```

The readback uses the estate Smith Chart convention `Gamma = 1 - delivered / claimed`. A claim is a phase 5 event. Delivery requires a connected, correctly ordered passing receipt bound to the current approval and plan. Zero claims returns `null`. Retain both the raw passing count and the qualified delivery count. The falsifier is a passing receipt for an old plan clearing the same check as a correctly bound receipt.

For additional operating details, see [README](README.md), [Constitution](CONSTITUTION.md), [Laws](LAWS.md), and the [agent index](llms.txt).
