# motion-posture-constraints Specification

## Purpose

Express reusable standing and movement posture intent in explicit spatial reference frames, solve it through the existing anatomical model, and verify the requested results from observed geometry.

## Requirements

### Requirement: Explicit posture reference frames

Posture intent SHALL use the existing right-handed meter space, with subject right +X, anterior +Y, superior +Z and floor Z=0. Direction targets SHALL declare an unambiguous reference frame and use its anatomical axes. Resolution SHALL be independent of sampling order and tempo.

#### Scenario: Distinguish fixed and moving references
- **Verification:** source validation, independent world-frame measurements and tempo/order invariance tests.
- **WHEN** a direction is authored in `world`, `initial`, or `torso` reference
- **THEN** it is expressed respectively in the canonical world axes, the axes of the declared initial character yaw, or the current T1 anatomical relative-to-neutral axes
- **AND** the torso reference uses the actual T1 carrier orientation multiplied by the inverse neutral T1 basis, including world-facing rotation
- **AND** changing torso action tracks changes a torso-relative direction as required by this transformation while world- and initial-relative directions are preserved
- **AND** a pure initial yaw changes initial-relative directions without changing world-relative directions.

#### Scenario: Resolve earlier pose reference causally
- **Verification:** frame and sequence boundary tests, reversed and direct sample requests.
- **WHEN** a direction track declares `previous_key_pose`
- **THEN** its key at beat 0 uses the initial reference and every later key uses the evaluated T1 anatomical orientation at that direction track's immediately preceding authored key
- **AND** the transformed endpoint vectors are interpolated in world space, independent of how many intermediate samples were requested
- **AND** references to an unspecified frame, unknown body or unavailable prior pose other than the explicit beat-0 rule fail with the affected constraint identifier.

#### Scenario: Preserve continuous paths
- **Verification:** schema checks and independent interpolation tests at keys, midpoints, dense samples and a negative antipodal case.
- **WHEN** supported direction or scalar targets vary across authored keys
- **THEN** the keys have integer beats, start at 0 and use the existing linear, ease-in-out or half-wave scalar timing semantics
- **AND** a single key is constant throughout the motion; multiple keys end at the sequence duration
- **AND** direction vectors follow shortest-arc spherical interpolation with the selected easing, in their declared frame except for the prior-pose case described above
- **AND** an ambiguous antipodal pair requires an explicit non-antipodal intermediate key
- **AND** a direction track is active for the whole motion including its endpoints.

### Requirement: Stance has defined anatomical and spatial measurements

The consumer SHALL be able to request a symmetric ankle-centered standing width, in meters, as a ratio of a neutral anatomical measurement, or as a named preset. Left and right toe-out SHALL be independently authored. The solved stance SHALL remain rigid and planted without changing the supplied width or yaw.

#### Scenario: Resolve stance dimensions from the neutral profile
- **Verification:** independent landmark arithmetic, multi-stature measurements and schema checks.
- **WHEN** a source requests absolute width, anatomical ratio or named preset
- **THEN** stance width is the absolute separation of left and right `talus` joint centers projected on initial-frame +X, with the requested centers symmetrically placed about the initial-frame sagittal plane, equal initial-frame Y and neutral ankle height
- **AND** the hip-width basis is the neutral `femur.L/R` joint-center X separation (0.110 H) and shoulder-width basis is the neutral `humerus.L/R` glenohumeral joint-center X separation (0.210 H); H is the selected stature
- **AND** the scapula/AC carrier width (neutral 0.200 H) and actual posed humeral and scapular center separations are separately identified measurements and do not redefine the neutral shoulder-width target
- **AND** the presets `feet_together`, `hip_width`, `shoulder_width`, and `wide` resolve to 0.050 H, 1.0 hip width, 1.0 shoulder width, and 1.25 shoulder width respectively; the first is the canonical visible foot width at zero toe-out (medial edges meet)
- **AND** a nonnegative absolute-meter target is preserved in meters across statures, while ratios and presets are computed from the scaled neutral profile
- **AND** the width residual is at most 1e-3 H and both independently measured ankle-center horizontal placement residuals are at most 1e-3 H.

#### Scenario: Resolve yaw and planted feet
- **Verification:** host and actual carrier/contact observations, bilateral and asymmetric positive controls and invalid-root cases.
- **WHEN** the standing stance specifies initial yaw and left/right toe-out angles
- **THEN** the new planted posture accepts only horizontal world-root translation, a valid pure-Z yaw quaternion and zero vertical offset/clearance
- **AND** positive toe-out rotates the right foot toward +X and the left foot toward -X in the initial reference; toe-in is negative
- **AND** measured foot forward is the horizontal normalized vector from that side's heel anchor to the midpoint of its medial and lateral forefoot anchors, rotated about world +Z by the negative signed angle of the same neutral landmark vector relative to +Y; this removes the profile's fixed asymmetric landmark offset so neutral foot orientation has zero toe-out
- **AND** signed toe-out is measured from initial +Y to that corrected direction with the mirrored outward sign, and independently cross-checked against the posed hindfoot anatomical +Y axis
- **AND** heading error is at most 0.5 degrees and the actual hindfoot and forefoot orientations remain within 0.5 degrees of their intended flat yaw orientations
- **AND** zero, equal nonzero, unequal, and negative signed headings receive the same feasibility checks without mirroring one side's request over the other
- **AND** each foot's three canonical contact anchors are pinned for the entire motion, including beat 0 and the terminal pose.

#### Scenario: Verify realizable width variants and reject invalid ones
- **Verification:** positive stance family and negative kinematic/floor checks.
- **WHEN** the neutral, extended-knee starting posture is requested at each named width with zero toe-out, or hip width with left 6 and right 12 degrees of toe-out
- **THEN** the target is realized with valid mobility, straight geometric knees, fixed whole-body scale, and both flat supports on the reference profile
- **AND** left and right contact footprints do not overlap in their interior; touching borders are allowed within 1e-4 H spatial tolerance
- **WHEN** a stance cannot be realized within the profile's joint, contact, support, placement or foot-foot clearance limits
- **THEN** it fails with the requested width and foot headings rather than narrowing, widening, moving or rotating them automatically.

### Requirement: Spatial upper-arm posture and elbow controls

Each arm SHALL independently accept a required upper-arm direction and an elbow anatomical flexion value. The direction SHALL be solved through total shoulder elevation and plane with existing shoulder-girdle and mobility coupling. Solving an arm SHALL NOT change torso, pelvis, head, or the other arm's authored actions.

#### Scenario: Author common and explicit directions
- **Verification:** schema, independent bone-center vectors, mobility and symmetry tests.
- **WHEN** a direction target requests down, forward, side, overhead or a unit direction vector
- **THEN** presets resolve to respectively [0,0,-1], [0,1,0], [sideSign,0,0], [0,0,1] in the declared frame, where sideSign is +1 for R and -1 for L
- **AND** each explicit vector is finite, with unit norm within 1e-6; an explicit bilateral vector is the same literal direction on each arm
- **AND** direction is measured as the normalized vector from posed `humerus.L/R` origin to the corresponding `elbow.L/R` origin, and the angle to the requested direction is at most 0.5 degrees at every checked sample
- **AND** the elbow target is verified independently using the hinge action extracted from actual relative humerus/elbow anatomical rotation within 0.1 degrees
- **AND** in the bilateral extension case with neutral forearm and wrist actions, the geometric angle between shoulder-to-elbow and elbow-to-wrist directions is at most 0.5 degrees.

#### Scenario: Maintain orientation while the torso moves
- **Verification:** solved frame and dense direction measurements including asymmetric arm targets.
- **WHEN** an explicit upper-arm spatial direction is held or interpolated while the torso inclines or rotates
- **THEN** upper-arm target residual remains at most 0.5 degrees over the checked motion and the prescribed torso actions retain their measured values within the existing mobility tolerances
- **AND** a forward direction fixed in the world frame remains horizontal; a forward direction in the torso reference follows the measured T1 orientation
- **AND** separate side targets and elbow angles remain independent even when the other arm's target differs.

#### Scenario: Preserve shoulder operating limits when aiming vertically
- **Verification:** numerical positive and negative constraint cases with unchanged canonical mobility sources.
- **WHEN** vertical world-overhead directions are requested with an explicitly authored 15-degree thoracic extension, neutral pelvis/lumbar tracks, hip-width stance, zero toe-out and zero elbow flexion
- **THEN** the required world direction is realized within 0.5 degrees with 165-degree total shoulder elevation and valid shoulder-girdle coupling, without solving additional torso compensation
- **WHEN** the same vertical world-overhead directions are requested with an upright neutral T1
- **THEN** the required 180-degree total elevation is rejected against the existing maximum 168-degree operating bound, with requested direction, computed action and allowed range
- **AND** mobility sources, shoulder-girdle coupling, torso pose and target remain intact.

### Requirement: Geometric knee target and lower-limb tracking

Consumers SHALL be able to request geometric knee flexion in degrees for either or both legs with a planted stance. The solver SHALL resolve this through the existing anatomical flexion action and its dependent tracking, and SHALL validate knee travel relative to each foot's direction when required.

#### Scenario: Resolve the requested geometric flexion
- **Verification:** independent vector-angle measurements from observed joint landmarks and action measurements.
- **WHEN** a geometric knee flexion key or interpolated value is requested
- **THEN** geometric flexion is the angle between the thigh vector from `femur` to `knee` and the shank vector from `knee` to `talus` on that side (zero when both point in the same direction)
- **AND** its measured value satisfies the requested target within 0.1 degrees
- **AND** the existing knee action, coupled tibial rotation and knee/patellar translation remain anatomically valid and their independent measurements are recorded separately
- **AND** a zero geometric target produces an extended leg even when stance hip abduction changes.

#### Scenario: Track each planted foot through descent and return
- **Verification:** all delivered and dense independent knee, ankle and heel/forefoot observations.
- **WHEN** stance knee tracking is required
- **THEN** for each side the measured displacement of the horizontal knee-minus-ankle vector relative to its beat-0 value is resolved along and across that foot's measured forward direction
- **AND** the displacement across the foot direction is at most 0.022 H, the signed forward displacement is at least -0.001 H, and for forward displacements at least 0.040 H the direction of the horizontal displacement differs from foot forward by at most 15 degrees
- **AND** the starting absolute knee-to-ankle transverse offset is recorded separately so that the stance's natural abduction/adduction is visible and cannot be reported as zero knee displacement
- **AND** a changed geometric or anatomical knee-flexion trajectory requires knee tracking, and constraints apply to both sides throughout descent and return.

### Requirement: Planted supports and root placement remain valid

Posture-constrained motions SHALL keep their resolved flat contact witnesses fixed in the floor frame, preserve world-root placement, and obey existing anatomical rigidity, mobility, floor and applicable static balance checks for the new pose rather than reusing evidence from any base fixture.

#### Scenario: Verify independently measured contact and floor invariants
- **Verification:** host dense geometry, independently evaluated Blender frames and visible surface checks.
- **WHEN** constrained poses are evaluated
- **THEN** each heel and medial/lateral forefoot anchor is within 1e-3 H of its fixed target and slides at most 1e-3 H from its own initial observation
- **AND** all visible geometry stays above -1e-4 H and visible foot surfaces satisfy the existing sole-to-anchor distance bound of 1e-3 H
- **AND** body frame scale is one, rigid lengths meet 1e-6 H and all dependent articulation tolerances remain satisfied
- **AND** the declared world-root translation and yaw remain constant within 1e-4 H and 0.1 degrees
- **AND** the pelvis stays on its intended initial-frame sagittal plane within 1e-4 H; pelvis anterior/posterior and vertical motion for contact closure is explicitly reported as solved placement, including return error for loops.

#### Scenario: Reevaluate balance with posture and stance changes
- **Verification:** independent 16-segment mass and support measurements at delivered and dense times.
- **WHEN** a posture-constrained planted stance or movement is evaluated at a supported stature
- **THEN** all six actual support anchors and actual carrier-bound mass positions determine the current XY support hull and weighted COM
- **AND** the reference weighted margin is at least 0.010 H and the minimum of reference, male-weight and female-weight margins minus the 0.005 H uncertainty allowance is at least 0.005 H
- **AND** the report retains all mass variants and margins with sample identity, and labels them approximate static plausibility
- **AND** forged, absent or degenerate support, failed contact/floor measurements or balance below the bound fails acceptance even if the requested posture geometry passes.

### Requirement: Explicit writer and constraint ownership

Posture definitions SHALL have a single owner for each written independent action. Required controls SHALL include every written group, including derived placement and coupled body groups. Fixed anatomical tracks and required spatial constraints SHALL cooperate only where their channels and conditional relationships are compatible.

#### Scenario: Resolve supported fixed and solved combinations
- **Verification:** schema/semantic ownership matrix and independent solved measurements.
- **WHEN** a complete planted posture is authored against its explicit neutral base
- **THEN** the stance owns pelvis X/Y/Z, hip actions, hindfoot inversion and untracked ankle dorsiflexion on both sides, while setting forefoot extension to zero
- **AND** checked scalar tracks can author pelvis rotations, spinal actions, knee anatomical flexion when not geometrically constrained, ankle dorsiflexion, shoulder external twist, forearm, wrist and unowned upper-arm/elbow actions inside their group and mobility bounds
- **AND** each arm-direction constraint owns that arm's shoulder elevation and plane, each geometric-knee constraint owns its knee flexion action and each elbow-flexion constraint owns its elbow flexion action
- **AND** unmentioned channels follow the declared neutral base; no solver adjusts authored fixed values or unowned groups.

#### Scenario: Reject invalid overlaps and missing contexts
- **Verification:** source mutation matrix and failure record assertions.
- **WHEN** there is an overlapping bilateral and unilateral target, duplicate target or track writer for a solved channel, a caller write to a dependent channel, a missing required control group, a missing reference or a hold/free context without an explicit supported composition
- **THEN** the definition fails with each conflicting identifier or missing context before a successful sample is produced
- **AND** unsupported contact rolling, heading/width changes during the active planted interval, root pitch/roll, unbounded targets and unsupported spatial target kinds cannot be silently interpreted as the nearest supported constraint.

### Requirement: Deterministic constrained evaluation and measurable failure

Required posture constraints SHALL be evaluated deterministically within the rigid canonical anatomy at every delivered and validation sample. Compatible targets SHALL pass only when each required residual is within its specified tolerance. Conflicts, unreachable targets, lost contacts, and between-key violations SHALL cause explicit failure.

#### Scenario: Measure and report the actual result
- **Verification:** independent numerical values and fault injection with altered geometry, requested targets and residual records.
- **WHEN** a pose is solved or rejected
- **THEN** its report distinguishes authored anatomical action values, requested geometry, solved independent action values and independently measured actions/geometry
- **AND** each active target record identifies motion, stable constraint identifier, relevant body group/side, sample/beat, frame, units, requested, achieved and residual values, limit and status where available
- **AND** generated stance/contact/tracking/balance targets have deterministic identifiers and explicit required residual records
- **AND** a schema or solver failure before an achieved value exists records that field as unavailable and carries the applicable condition rather than inventing a measurement
- **AND** solver exhaustion is identified as inability to satisfy the bounded resolution procedure, not proof of global anatomical impossibility.

#### Scenario: Reject violations between authored keys and preserve continuity
- **Verification:** independent dense and exact event grid with negative between-key controls.
- **WHEN** endpoints pass but any delivered, key, or additional dense sample at steps no greater than 0.01 beats fails a required constraint, contact, balance or mobility check
- **THEN** the motion fails with the failing sample and target; endpoint success and low residual on unrelated targets do not remove the failure
- **AND** the dense verification grid also resolves any greater canonical angular driving change by subdividing until consecutive meaningful independent angle steps are at most 0.25 degrees, with a finite budget failure if necessary
- **AND** consecutive body-origin changes are bounded by 0.02 H and orientation changes by 5 degrees on that dense grid; periodic selector representations use equivalent wrapping and undefined pole azimuth is not treated as a physical jump
- **AND** declared loops close within 1e-4 H and 0.1 degrees for body frames, and a repeated direct sample, reordered sample sequence and different tempo agree at the same beat within 1e-6 H and 1e-6 rotation-matrix element error.

#### Scenario: Verify mirrored constraints
- **Verification:** mirrored source and independent frame comparisons including asymmetric sides and nonzero initial yaw.
- **WHEN** a posture is mirrored across the initial character sagittal plane
- **THEN** side identifiers, side-dependent presets, toe-out signs in anatomical magnitude conventions, world-transformed target vectors, actions and contact targets reflect consistently
- **AND** measured mirrored landmark and orientation errors stay within 1e-4 H and 0.1 degrees, and a second mirror reconstructs the original to the same limits
- **AND** no negative bone scale or changed anatomical mobility model is used.

### Requirement: Consumer squat benchmark has exact geometric and timing intent

The system SHALL support one reusable consumer-authored four-beat squat definition with explicit geometric knee-depth and tempo inputs. It SHALL retain exact beat sampling and satisfy all required posture, mobility, contact and static-balance conditions at key, intermediate and dense samples.

#### Scenario: Generate Trial A
- **Verification:** non-editable installed-wheel consumer example, independent landmark measurement, native evaluated geometry, dense audit and exact rational timeline checks.
- **WHEN** a consumer requests the benchmark from an upright, forward-facing standing posture, with neutral forward head, shoulder-width feet, bilateral 12-degree toe-out, horizontal forward arms, extended elbows and both feet in full flat contact
- **AND** geometric knee flexion keys are 0, 30, 60, 30 and 0 degrees at beats 0, 1, 2, 3 and 4, using the existing `ease_in_out` easing for depth, and BPM is 48
- **THEN** the timeline contains five static entries and exactly 29 ordered animation entries at beats `i/7` for integer `i=0..28`, with exact elapsed seconds `5i/28`, total duration 5 seconds and shared sample IDs at count boundaries
- **AND** both independently measured geometric knees satisfy the interpolated geometric targets, including all five count poses, within the geometric knee tolerance of this capability
- **AND** the floor-relative arm directions, elbow extension, shoulder-width stance, toe-out, knee alignment and planted heel and both forefoot anchors satisfy their declared measurement bounds throughout the cycle
- **AND** the same measurements hold for the `skeleton`, `male` and `female` renders at H=1.70 m, with host-solved and native surface evidence distinguished
- **AND** pelvis height decreases during descent and returns during ascent, geometry is symmetric, loop closure satisfies `0.1 degrees` and `1e-4 H`, the world root transform remains fixed while the pelvis follows the solved sagittal and vertical path, and whole-body static-balance, anatomical mobility, coupling, rigidity, contact and floor bounds pass at every applicable sample
- **AND** the result and evidence identify this benchmark as a technical input.

#### Scenario: Repeat Trial A from clean outputs
- **Verification:** independent clean preparation and real-backend rerender on the pinned reference renderer/platform with candidate identity held constant.
- **WHEN** Trial A2 repeats exactly Trial A in distinct fresh, initially empty preparation and rendering roots
- **THEN** the canonical resolved motion, solved action values, requested targets, measured residual records, sampled frame IDs, rational timing and canonical pose transforms agree exactly after excluding only run identity and operational path/time metadata
- **AND** corresponding decoded images of each character and view agree pixel-for-pixel and native evaluated rest/posed vertices agree within `1e-6 H`
- **AND** package, scene, source, backend, characters, height, and output inventory match, with no input or image reuse from Trial A.

#### Scenario: Generate Trial B by varying depth and tempo
- **Verification:** same installed consumer example, semantic input diff, exact timeline and independent measurement checks.
- **WHEN** the consumer invokes the Trial A definition with only peak geometric knee flexion changed to 45 degrees and BPM changed to 60
- **THEN** the same definition derives geometric knee keys 0, 22.5, 45, 22.5 and 0 degrees at beats 0 through 4, with every other posture, alignment, ownership, contact and interpolation setting unchanged
- **AND** the timeline contains five static entries and exactly 21 ordered animation entries at beats `i/5` and exact elapsed seconds `i/5` for `i=0..20`, counting each endpoint once
- **AND** all three H=1.70 m characters meet the same geometric, spatial, stance, mobility, contact, floor, continuity, symmetry, static-balance and loop limits as Trial A
- **AND** changing tempo alone in a host check preserves the solved beat-relative geometry at coinciding times, including key and dense samples.

### Requirement: Constraint verification covers movement reuse and rejected intent

The same declarative constraints and solver SHALL support an independent consumer movement, different stance and explicit left/right intent. The supported domain and its invalid cases SHALL be checked with actual solved geometry and retained evidence.

#### Scenario: Compare world and body referenced arms
- **Verification:** consumer-authored non-squat diagnostic, independent frame transforms, dense checks and fixed front/side comparison.
- **WHEN** a two-beat, BPM 60, stationary torso movement is authored in paired requests with identical hip-width stance, zero toe-out, zero geometric knee flexion, flat planted feet, extended elbows, and `lumbar.flexion` anatomy keys 0, 20 and 0 degrees at beats 0, 1 and 2 using `ease_in_out`, but with arms targeting anterior in the `world` and `torso` frames respectively
- **AND** the exact timeline contains three static entries and 11 animation entries at beats `i/5` and elapsed seconds `i/5` for `i=0..10`
- **THEN** the world-referenced arm vectors remain world-horizontal, while the torso-referenced arm vectors preserve their authored directions in the actual moving torso frame at every sample, within the same applicable angular tolerance
- **AND** corresponding world-space arm directions differ at beat 1 by `20 ± 1 degrees`, with the predicted separation computed from independent torso transforms
- **AND** preserved torso tracks, lower-limb contacts, root placement and all applicable mobility, floor and balance checks demonstrate that the arm solver did not change unrelated anatomical action intent
- **AND** both variants, an alternative feet-together stance and the asymmetric hip-width stance with left/right toe-out of 6/12 degrees are exercised through the installed API, using the same skeleton and posture system as the squat.

#### Scenario: Distinguish legitimate and invalid configurations
- **Verification:** positive/negative contract cases and independent measurement faults.
- **WHEN** the supported posture matrix is tested
- **THEN** reachable feet-together, hip-width, shoulder-width and wider stances, relative and absolute widths, bilateral and independent toe-out/arm inputs, arm directions, elbow angles and supported reference frames have positive controls with measured results
- **AND** anatomically unreachable targets (including exact world-up arms from the neutral upright torso if prohibited by the supported shoulder bound) and competing required targets (including forward and lateral directions for the same arm and beat), malformed or unavailable frames, unsupported ownership/combinations, and violations confined to interior samples fail with the offending constraint/body group/sample and requested versus achieved values wherever defined
- **AND** a geometrically valid but altered foot yaw or moved heel/forefoot witness, forged target-as-measurement result, missing interior evidence or frozen required shoulder coupling cannot yield a verified pass
- **AND** mirrored asymmetric requests swap the appropriate sides and reflect direction/placement, and reversing the mirror reproduces their geometry within `0.1 degrees` and `1e-4 H` under the canonical mirror contract.

### Requirement: Posture verification uses independent evidence and existing invariants

Verification SHALL independently reconstruct measurements from posed landmarks and native geometry, retain per-sample evidence and identify its numerical scope. Existing limits for rigid structure, coupled actions, contact/floor, continuity, surface conformity, loop closure and applicable static-balance checks SHALL be enforced on constraints and remain valid for legacy diagnostics.

#### Scenario: Verify complete benchmark geometry and native surfaces
- **Verification:** independent host reconstruction and native evidence audit on the declared candidate.
- **WHEN** the constrained squat trials and paired reuse movements are evaluated
- **THEN** every delivered/static sample, constraint/action/contact key and interval endpoint, each adjacent delivered-interval midpoint, and the dense host grid with spacing at most `0.01 beats` are checked, with subdivision as needed to preserve the existing `0.25 degree` driving-action step bound
- **AND** the independent check recomputes requested targets from the consumer sources and measured values from actual posed carriers, landmarks and attached anchors instead of reading requested values or a solver pass flag as measurements
- **AND** native evaluated skeletal transforms and all applicable surface vertices at delivered samples and sealed midpoints agree with the canonical source-bound reference within existing applicable tolerances; dense floor/surface/contact evidence preserves whole-geometry coverage
- **AND** all primary and reuse movement checks include H=1.70 m with native skeleton/male/female, while additional complete host dense checks at H=1.50 m and H=1.90 m measure relative scaling against the scaled anatomical landmarks and absolute physical units against the same requested meters
- **AND** the existing `1e-6 H` rigid skeletal dimensions, `1e-3 H` contact target/sliding and sole-distance, `-1e-4 H` floor and `1e-5 H` surface conformity limits remain applicable, and static-balance checks for stationary planted motions report the existing reference margin >=`0.010 H` and minimum margin across reference/male-weight/female-weight variants minus `0.005 H` placement allowance >=`0.005 H`
- **AND** the evidence retains motion/character/stature, sample ID/beat, requested and measured quantities, units, bound and signed or absolute residual as defined, worst per-constraint residual and beat, actual measured support/mass observations and corresponding render references when available, explicitly labeling dense contextual links as nearest-image rather than exact-image evidence
- **AND** missing, incoherent, tampered or nonfinite evidence fails regardless of whether the images look plausible.

#### Scenario: Preserve existing diagnostic regression
- **Verification:** source, host, installed package and approved legacy real-backend checks against existing requirements.
- **WHEN** the candidate is independently verified after the early visual decision
- **THEN** all existing packaged diagnostics and action-based consumer-source examples remain schema-valid and preserve prior action/pose/timing/contact semantics, including the packaged 90-degree squat, forward arm raising and walking in place
- **AND** existing action, coupling, balance-fault, contact/floor, rigidity, density, mirror, timing, character selection, workspace/supervision, schema/snapshot integrity, matrix and public API/CLI regression checks retain their applicable acceptance criteria
- **AND** the existing approved legacy real-backend diagonal (skeleton H=1.50 m, male H=1.70 m, female H=1.90 m) and its previously agreed diagnostic scope remain independently verified
- **AND** new H=1.70 m all-character constrained-motion coverage is reported separately from that diagonal; unassessed native cross-product pairs and any unassessed native batch/singleton comparisons remain explicitly listed.

### Requirement: Installed external consumer acceptance preserves product contracts

The complete benchmark SHALL work through documented public APIs and packaged sources in a clean, non-editable Python 3.14 wheel installation without access to the HumanMotionLib checkout. Existing backend, resource closure, workspace, integrity, provenance and release requirements SHALL apply.

#### Scenario: Complete the external asset-generation workflow
- **Verification:** reproducible wheel build, clean environment audit, unrelated external caller, live supervised Blender, schema and integrity negatives.
- **WHEN** fresh CPython 3.14 environments install the exact candidate wheel and its supported pinned dependencies, and the external example runs using the documented public API and an explicit independent workspace with the checkout inaccessible to that workflow
- **THEN** the example can prepare, inspect portable results and render Trials A/A2/B and both reuse variants without editing installed resources, importing private modules, requiring Blender-specific consumer code or implementing joint-angle inversion
- **AND** all runtime resources and schemas resolve from the installed distribution, the documented source can be supplied as mapping or supported local YAML/JSON, and sealed consumer replay works after the original source is removed
- **AND** package, source, environment/import origins, backend and output integrity evidence is retained; incorrect source or snapshot mutation, missing resources, invalid selection and unsafe workspace/input/output requests fail within the existing contract
- **AND** no incompatible external tooling path or installation fallback is required, existing supported versions and consumer formats retain their contract, and the version and release evidence follow the existing minor-version publication policy
- **AND** provenance covers each authored test motion and its inherited sources, and every actually used external material has commercial/derivative clearance in the existing register before use.

### Requirement: Human review presents complete constrained movement and its baseline

The independent review SHALL produce a traceable visual comparison pack for the new constrained motions and report numerical acceptance independently from the explicit human visual decision. The early preview SHALL follow the approved bounded visual plan before expensive verification.

#### Scenario: Present the independently verified final pack
- **Verification:** independent clean backend run, media/metric coverage and link audit, exact playback checks and explicit Human Gate 2 decision.
- **WHEN** the frozen candidate's constrained motions are independently checked
- **THEN** the final review links full unannotated front and side views for skeleton, male and female at H=1.70 m, including five count-pose contact sheets, all ordered intermediate and endpoint PNGs and authored-speed GIFs for Trials A and B, and corresponding complete timelines for both torso reuse variants
- **AND** the pack links registered, fixed-camera key-to-key onion-skin overlays distinguishing descent and ascent, measured arm/elbow/stance/knee/anchor and support/COM annotations, shoulder/hip/knee/sole details derived from fixed views, and residual tables with limits, extrema and beats
- **AND** matched same-height, same-character, same-view and same-beat before/after count comparisons identify the existing v1 squat with nominal anatomical depths of 60 and 45 degrees separately from the new geometric target; the old packaged 90-degree squat remains separately identified as a regression
- **AND** A2 has complete generated image inventory and exact decoded-pixel match evidence, with corresponding Trial A images available for visual inspection
- **AND** results retain exact playback interval and GIF timing evidence, source/scene/backend identity, measured outcomes, explicit unsupported or unassessed scopes, unresolved findings and separate technical, numeric and visual verdicts
- **AND** `review.md` names any violated requirements/scenarios and links the independent verification and media runs; missing evidence or numeric failure prevents a technical acceptance verdict, and archive requires explicit final human visual approval.

#### Scenario: Preserve the scope of the early visual decision
- **Verification:** preview artifact inventory, source identity and change hand-off audit.
- **WHEN** development first creates the bounded preview specified by the approved design
- **THEN** only its authorized Trial A and matched legacy count-pose comparison at one height and tempo, fixed scene/views and all visible variants are produced, using shared source semantics and exact sampled times
- **AND** selected motion, render and preview evidence are identified as development preview with full consumer validation, independent verification and final visual gate pending
- **AND** public preparation and replay retain mandatory dense validation and reject preview-only artifacts as production prepared input
- **AND** rejection or absence of an explicit recorded early acceptance leaves expensive verification pending; later visual-affecting changes require a renewed scoped preview and decision.
