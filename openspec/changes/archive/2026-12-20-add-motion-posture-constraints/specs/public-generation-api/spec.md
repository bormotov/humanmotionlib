# Spec Delta

## MODIFIED Requirements

### Requirement: Preparation accepts explicit generation parameters

Preparation SHALL accept a packaged profile, optional stature, diagnostic fixture subset or explicit consumer motion, requested BPMs, an explicit workspace and prepared-file destination. It SHALL validate sources and parameters and return a persisted, integrity-sealed prepared input plus structured poses, timelines and provenance. Preparation SHALL NOT require or probe Blender.

#### Scenario: Prepare the existing supported coverage
- **Verification:** all-fixture preparation comparison with existing preparation and installed host tests.
- **WHEN** preparation selects the default profile and leaves stature, fixtures, consumer motion and BPMs unspecified
- **THEN** it selects `adult-reference-v1`, the profile's reference stature, every packaged diagnostic and BPMs 60, 120 and 180
- **AND** returned prepared identity, solved poses, controls, rest policies, contacts and sampling match the existing pipeline for the active package identity
- **AND** the returned prepared-file path exists and can be passed directly to rendering.

#### Scenario: Override and validate request parameters
- **Verification:** parameter matrix with finite-value, unknown-ID, duplicate and empty-selection cases and spawn/write interception.
- **WHEN** preparation selects fixtures `neutral` and `arm-raise`, stature 1.50 m and BPMs 60 and 90
- **THEN** only those fixtures are prepared, dimensioned data scales under the existing profile contract, and both requested timelines are returned
- **AND** unknown profiles/fixtures, empty or duplicate selections, non-positive/non-finite stature or BPM, boolean numeric values and unsupported options fail explicitly before output creation or backend probing
- **AND** callers cannot substitute renderer settings, unvalidated source dictionaries or unsupported motion formats through this API.

#### Scenario: Prepare a consumer movement explicitly
- **Verification:** mapping/file installed API matrix, default/selection regression and write/process interception.
- **WHEN** preparation supplies a valid `motion` document or local document path, no fixture subset, and explicit BPM/stature overrides
- **THEN** only that resolved consumer movement has returned pose/timeline samples, while required packaged bases remain available as source dependencies
- **AND** supplied BPM and stature retain their existing meaning
- **AND** supplying both `motion` and `fixtures` fails as an invalid request before output creation
- **AND** malformed consumer sources fail as source-validation errors with source/field details, rather than being treated as packaged fixture identifiers.

#### Scenario: Prepare a posture motion through the existing API
- **Verification:** installed API signature and import assertions, source representation cases, existing command regression and write/process interception.
- **WHEN** an external application passes a supported v2 posture source to `prepare(motion=...)` with the ordinary explicit workspace, output, profile/stature and BPM options
- **THEN** preparation returns its solved pose samples, requested and measured posture records, and exact timelines without probing Blender
- **AND** the existing packaged-diagnostic `prepare-skeleton` command retains its current public API delegation and behavior; the prepared v2 file can enter the existing `run-blender` path
- **AND** rendering that prepared result or file through the existing `render` signature uses the same solved samples for all selected characters and retains the existing supported construction and render-only modes
- **AND** no extra step requiring private imports, changes to installed resources or Blender-specific code is necessary.

### Requirement: Results expose pose and exact playback context

Both result types SHALL provide ordered pose samples and per-fixture, per-BPM static and animation timelines referencing those samples. Each timeline entry SHALL identify its sample, sequence frame index, exact beat and exact seconds at that BPM. Pose records SHALL expose solved pose data, body group controls, rest policy and contact intent with declared units and conventions.

#### Scenario: Interpret returned frames without parsing pipeline JSON
- **Verification:** structured-result assertions and rational timing checks against the sampler.
- **WHEN** a four-beat arm raise is prepared at 60, 90, 120 and 180 BPM
- **THEN** every timeline entry resolves to exactly one returned pose, and every pose identifies its fixture, beat, action values, FK deltas and world root
- **AND** static timelines contain five count samples; animation timelines contain 21, 17, 13 and 13 entries respectively, including endpoints once
- **AND** each full beat has at least two in-between samples and intervals no longer than 200 ms
- **AND** the beat-2 sample reports seconds 2, 4/3, 1 and 2/3 respectively, rather than reusing the prepared sample's legacy 120-BPM timestamp
- **AND** static and animation entries at a shared beat reference the same pose identity.

#### Scenario: Read requested and achieved posture at a sampled beat
- **Verification:** installed typed-field and numerical comparison against independently reconstructed stance, arm and geometric knee measurements.
- **WHEN** a consumer prepares a posture motion that combines anatomical action targets and geometric posture targets
- **THEN** its `PoseSample.requested_actions` identifies explicit anatomical action values evaluated at that beat, including applicable authored anatomical targets with expanded channel identifiers
- **AND** its existing `PoseSample.actions` identifies the solved anatomical action values including constraint-owned channels
- **AND** `PoseSample.posture_constraints` contains the measured evidence for every required spatial target and applicable derived stance and planted-contact target of that sample, each with identity, quantity meaning, reference frame, requested and achieved values, residual, tolerance and units
- **AND** those collections contain no requested geometric angle masquerading as a solved action or an achieved measurement
- **AND** the associated sealed `consumer_motion` validation record summarizes checked dense samples and their worst residuals separately from the delivered pose records.

### Requirement: API failures are catchable and retain evidence

Public operations SHALL raise documented API exceptions for invalid requests, source/integrity failures and backend failures rather than exit the interpreter or return a success-shaped partial result. Backend errors SHALL expose a stable reason and available receipt/run paths, preserve the original cause and retain timeout, cancellation and cleanup evidence under the existing supervisor policy.

#### Scenario: Diagnose validation and backend failures
- **Verification:** host fault matrix with tampered prepared input, missing executable, mismatch, contention, timeout, spawn failure and invalid output.
- **WHEN** invalid input or a supervised backend failure occurs
- **THEN** a caller can catch the documented exception and inspect its reason without parsing console output
- **AND** preflight errors expose no invented receipt; failures after receipt creation expose the existing receipt and owning run
- **AND** no API failure calls `sys.exit`, retries automatically, downloads a backend, launches a GUI or treats partial images as a successful result
- **AND** cancellation terminates the owned child tree and preserves pending cleanup if termination is unconfirmed; `KeyboardInterrupt` is re-raised after cleanup.

#### Scenario: Diagnose an unsatisfied required constraint
- **Verification:** installed API negative cases and structured-error/projection checks with write/process interception, including dense-only failures.
- **WHEN** a constrained motion has incompatible writers, an unreachable target, missing or ambiguous frame, unsupported combination, unsatisfied required constraint or contact loss
- **THEN** preparation raises `GenerationError` with code `source-validation` and a documented `details.reason` distinguishing `conflicting-writer`, `unreachable-target`, `unresolved-reference`, `unsupported-combination`, `required-constraint-violation`, `required-contact-loss` and `solver-exhausted`
- **AND** `details` identifies `source_id`, `field`, `body_groups`, `constraint`, `beat` and `sample_id` where applicable, with the exact rational beat also available for time-specific failures
- **AND** available requested and measured values, residual, tolerance or applicable allowed range, quantity units and residual units are exposed without parsing message text
- **AND** unavailable evidence is explicitly absent or null according to the documented error record, without invented achieved values or a success result
- **AND** no output preparation or Blender launch occurs for a failing source, and a stale or falsified prepared source/solution/evidence presented to rendering instead produces `input-integrity` before backend work.

### Requirement: Public results have a documented portable projection

Results SHALL provide a documented JSON-compatible projection matching their typed fields, including consumer lineage and selected-character identity/provenance when present. Paths SHALL project as absolute strings, exact times as numerator/denominator pairs and collections deterministically. Returned metadata SHALL be independent snapshots whose modification cannot alter prepared files, resource identities or later rendering.

#### Scenario: Consume and serialize a result safely
- **Verification:** JSON serialization, deterministic ordering, deep-mutation and artifact-hash tests.
- **WHEN** a caller serializes a result projection or modifies a returned nested mapping
- **THEN** standard JSON serialization succeeds without a custom encoder and preserves exact timing/provenance links
- **AND** the same request has stable sample/timeline/image ordering
- **AND** prepared-file bytes and package resources remain unchanged, and rendering revalidates the persisted prepared input rather than trusting modified result metadata.

#### Scenario: Join consumer poses with existing result types
- **Verification:** typed-field/projection parity and image/timeline reference assertions.
- **WHEN** a consumer movement with a distinct valid identifier is prepared and rendered
- **THEN** existing `fixture_id` fields carry that consumer movement identifier and remain joinable with pose, timeline and image records
- **AND** an additive optional `consumer_motion` record exposes submitted/resolved hashes, submitted document, resolved definition and base lineage consistently in typed results and their projections
- **AND** diagnostic-only requests expose no invented consumer source and keep existing fields and ordering.

#### Scenario: Join several appearances to one exact timeline
- **Verification:** result/projection parity, deterministic ordering and mutation tests.
- **WHEN** a complete-character result is serialized or its returned nested metadata is modified
- **THEN** every image remains joinable by explicit character/sample/view identity to the shared exact timeline, without tripling or renaming pose IDs
- **AND** character order is registry order regardless of request order
- **AND** projected character/artifact/provenance records match typed values and all paths are absolute
- **AND** modifying returned metadata cannot change request seals, package resources, prepared content or later rendering.

#### Scenario: Project posture evidence without altering earlier callers
- **Verification:** ordinary and posture-source portable result equality, JSON serialization, deep mutation and sealed artifact checks.
- **WHEN** a caller serializes posture samples or modifies returned posture annotations
- **THEN** the portable projection exposes the added requested-action and posture-constraint fields with the same values, canonical constraint ordering and exact sample joins as the typed results
- **AND** modifying a returned target, measurement or dense summary does not change the prepared file or the evidence returned by a subsequent render
- **AND** for packaged diagnostics and v1 consumer sources the new optional fields are absent from the portable projection, and pre-existing typed fields and values keep their documented meaning.

## ADDED Requirements

### Requirement: Posture evidence describes comparable measured values

Each delivered posture constraint record SHALL identify its required target and affected body groups and expose the requested and measured values in a common named frame, their residual against the required target or bound, applicable tolerance or allowed condition and units. Requested anatomical actions and requested geometric targets SHALL be explicitly distinguishable. The result SHALL retain exact pose and timeline sample joins for all characters.

#### Scenario: Interpret an arm direction and geometric knee residual
- **Verification:** public record contract, independent geometric measurement and reference-frame transformation tests.
- **WHEN** the caller examines a posture sample with a vector direction target and a scalar geometric flexion target
- **THEN** each record exposes `constraint_id`, `kind`, `side`, `body_groups`, `target_kind` (`anatomical-action` or `geometric-target`), `reference_frame`, `comparison_frame`, `requested`, `measured`, `residual`, `tolerance` or allowed range, `value_unit`, `residual_unit` and `status`
- **AND** bound checks record the actual allowed condition and retain the declared signed or absolute residual semantics; an observed value that exceeds a required minimum is not treated as an out-of-tolerance target
- **AND** for direction vectors, vector values are dimensionless and angular residuals and tolerances are in degrees; for scalar geometric angles, angle values and residuals are in degrees; for width and contact displacement, physical quantities and their resolved tolerances are in meters
- **AND** previous-key evidence identifies the referenced key beats and the declared initial fallback when relevant to the interpolated target
- **AND** derived required targets use stable identifiers and the dense summary identifies their worst residual beat with the same measurement semantics.

#### Scenario: Preserve the distinction between preparation and acceptance
- **Verification:** installed result inspection for preparation, construction without images, normal render and render-only.
- **WHEN** successful preparation/render results expose a passing kinematic preflight for a v2 source
- **THEN** those records identify host-model evidence, and do not claim independent evaluated-geometry, mesh, clinical or human visual acceptance
- **AND** the existing generation numerical acceptance and visual acceptance fields keep their separate not-run/pending semantics until the corresponding verification gates.
