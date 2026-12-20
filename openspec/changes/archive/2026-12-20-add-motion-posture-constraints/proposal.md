# Proposal

## Why

An external 0.3.4 consumer reported that a stable squat missed its choreography. Upper arms fell from about 10° to 33° below horizontal, ankles were 187 mm apart against a 343 mm shoulder span, feet stayed parallel, and 60° and 45° knee actions yielded about 59.365° and 44.481° geometric flexion.

## What Changes

- Let a consumer combine a standing posture, reference frames, required spatial targets, anatomical actions and timing in one versioned source. Retain the existing action-based sources and approved diagnostic poses.
- Solve stance, bilateral planted contacts, knee tracking, geometric depth and arm orientation together on the existing skeleton. Check intermediate poses and explain any failure before accepting a movement.
- Expose requested actions and targets, solved actions, measured results and residuals through the installed Python API and its portable results.
- Deliver the complete four-count consumer squat first, including deterministic repeat A2 and the depth/tempo-only variant B. In the same change verify reuse with a second movement, changed stance, independent arm constraints and deliberate failures. Both demonstrations use the same solver and backend. Benchmark inputs confer no exercise recommendation.
- Require a bounded early visual decision, independent numerical verification and separate final human review.

## Capabilities

### New Capabilities

- `motion-posture-constraints` defines posture intent, supported combinations, deterministic resolution, measurement and acceptance across movements.

### Modified Capabilities

- `consumer-motion-sources` extends the closed authoring language, validation, lineage and sealed replay while preserving v1.
- `public-generation-api` exposes constraint evidence and actionable failures through the existing preparation and rendering workflow.

## Impact

The change affects packaged schemas and resources, host-side diagnostic evaluation and verification, prepared and public data, review tooling, tests and `docs/usage.md`. The first usable increment spans authoring through installed rendering because each layer is needed to assess the same solved samples. The reuse cases are required before completion. The proposed release is 0.4.0 under the current minor-version policy, subject to the version at integration.

Keep CPython 3.14, the existing mobility and mass profiles, supervised external Blender, workspace isolation, integrity and publication rules. No new skeleton, character model, camera control, style, player, mobile integration, machine learning, distribution export, clinical validation or dynamic simulation is proposed. The measurements above are user-reported motivation, not independently verified baseline evidence.
