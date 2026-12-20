# Design

## Context

See the proposal for the reported external benchmark. The current public preparation path accepts a complete diagnostic or an installed-fixture variant through `consumer_motion.py`. It resolves the consumer source, scales the profile, mobility and diagnostic data, preflights the union of exact delivery times and a 0.01-beat grid, and serializes anatomical actions, solved carrier frames, guides and FK deltas in `prepare_skeleton.py`. External Blender consumes these solved records. The package already has an independent action measurement path and a separate native carrier, surface and contact measurement path.

The existing `DiagnosticEvaluator.flat_leg` analytically closes one leg in a neutral-width, parallel-foot configuration. The `squat_closed` constructor uses the right-leg solution for both sides and derives pelvis Y/Z. It treats knee action as the authored flexion value and cannot maintain an independent world arm orientation. `contacts.solve_contacts` provides a bounded deterministic numerical contact solution with free independent actions, but its current residual is restricted to positional pins and its original seed rules are tied to action intent. `KinematicModel`, `ActionEvaluator` and `articulation.py` provide the canonical FK and coupled anatomy, including shoulder girdle, knee rollback and tibial twist.

The adult profile already defines neutral humeral centers at X=±0.105 H, scapula/AC carrier centers at ±0.100 H, femoral and talus centers at ±0.055 H. `humerus`, `elbow`, `knee`, `talus` and the rigid heel/forefoot attachments identify the necessary geometry. The reference width 0.210 H is 357 mm at H=1.70 m. The neutral scapula/AC span is 340 mm at the same stature and moves with the shoulder girdle. The two definitions will be measured separately in the baseline and the new result; the consumer-reported 343 mm may be a posed carrier span.

## Goals / Non-Goals

**Goals**

- Add one host-side posture resolution stage and one explicit bounded authoring language that cover the primary installed-consumer exercise and the independent torso demonstration.
- Preserve geometric intent as data until resolving it into the existing anatomical action model. Measure actual poses independently and bind observations to the source, profile and exact beat.
- Keep compatible poses, contacts and the renderer's current skeleton and surface implementation shared by old and new motions.
- Limit initial support to fixed standing contacts, resolved stance, upper-arm vectors, elbow flexion and anatomical/geometric knee flexion with existing independently authored action tracks.

**Non-Goals**

- Whole-body arbitrary IK targets, moving or rolling stance contacts within the new planted format, free end-effector paths, arbitrary reference-frame graphs and general composition operators.
- New anatomical bounds, skeleton, runtime, dynamic balance, independent wrist/palm spatial orientation or full-body collision simulation.

## Decisions

### 1. Closed, versioned posture source and ownership

Keep the old installed source and variant language and its evaluation unchanged. Add `hml-consumer-motion/v2` with one complete `skeleton-posture-motion/v1` (`kind: skeleton-posture-motion`, inner `schema_version: 1`). It includes identity, provenance, duration, controls, `rest_policy: {policy: base, base_fixture: neutral}`, existing independent-action tracks, world-root placement, `procedural` disabled and a closed `posture` object. The new motion description is an independently authored motion; repeated consumer patterns use a documented ordinary mapping factory or template to derive numeric keys from consumer parameters. This provides reuse without expressions, a new composition engine, privately importing source internals or mutating packaged data.

Illustrative motion fragment (only the posture portion is shown):

```yaml
posture:
  stance:
    width: {kind: preset, value: shoulder_width}
    toe_out_deg: {L: 12, R: 12}
    contact: flat
    knee_tracking: true
  constraints:
  - id: arms-forward
    kind: arm_direction
    side: bilateral
    frame: world
    easing: ease_in_out
    keys: [{beat: 0, value: forward}]
  - id: elbows-straight
    kind: elbow_flexion
    side: bilateral
    easing: ease_in_out
    keys: [{beat: 0, value: 0}]
  - id: squat-depth
    kind: geometric_knee_flexion
    side: bilateral
    easing: ease_in_out
    keys:
    - {beat: 0, value: 0}
    - {beat: 1, value: 30}
    - {beat: 2, value: 60}
    - {beat: 3, value: 30}
    - {beat: 4, value: 0}
```

The stance record is required and contains the four shown fields. Width is a discriminated union:

| kind | fields beyond kind | interpretation |
|---|---|---|
| `preset` | `value` in `feet_together`, `hip_width`, `shoulder_width`, `wide` | Profile-relative values in the capability spec. |
| `absolute-m` | finite nonnegative number `value` | Meter distance at the chosen stature. |
| `anatomical-ratio` | `relative_to` of `hip_width` or `shoulder_width`, finite nonnegative numeric `value` | A multiplier of the selected scaled neutral joint-center spacing. |

Zero width is a well-defined requested distance which cannot pass the foot-foot clearance check. No minimum or maximum is silently substituted. The feet-together preset is the authored normalized 0.050 H canonical visible foot width, with parallel foot medial surfaces intended to touch at zero toe-out. The independently measured contact footprint is the XY triangle of each foot's three witnesses. Check for interior overlap of the two triangles. This is a support-foot placement guard, alongside existing skeletal and surface floor checks, rather than a general collision detector.

Each constraint has a unique caller-selected kebab-case ID plus `kind`, `side` (L, R or bilateral), `easing` and a nonempty `keys` array of exact integer `beat` and `value` objects. Direction records also require `frame` and each value is one of `down`, `forward`, `side`, `overhead`, or a numeric unit vector as specified. Elbow flexion is an anatomical action target in degrees and geometric knee flexion is a spatial angle in degrees; neither includes a vector reference frame. Reject frame fields on scalar targets. Constraint keys start at 0, hold if a single key, and otherwise end at duration. Their entire active time is the sequence. The v2 source rejects hand-authored `contacts`, `terminal_contacts` and v1 `construction` fields; derive the single planted construction and fixed contacts internally.

For v2 use the existing world-root shape, with the `identity` mode (meaning no clearance staging), a fixed horizontal translation in world meters, a pure yaw unit quaternion and zero clearance/height offset. Validate the transform and its numerical yaw-only form. Explicit v2 positional intent uses physical meters at the requested stature. Resolve width and anchors after scaling the anatomy. Do not pass physical v2 world-root or absolute-meter intent through the generic v1 `*_m` scaling pass. Retain the v1 scaling behavior for installed diagnostics and variants. The absolute width remains unchanged in the submitted and resolved intent and measured output.

| Writer | Channels and ownership |
|---|---|
| Plant stance | pelvis.x (zero relative to initial frame), pelvis.y/z, hip flexion/adduction/external rotation for both sides, both hindfoot inversions, both mtp extensions (zero), both ankle dorsiflexions unless explicitly tracked. Necessarily controls pelvis and both leg groups. |
| Geometric knee flexion | the named knee action on each selected side. A fixed anatomical knee track is allowed only on sides without this writer. |
| Arm direction | the selected arm group's total shoulder elevation and plane; shoulder twist comes from explicit anatomical track or neutral. |
| Elbow flexion constraint | the selected arm's elbow flexion. |
| Independent scalar tracks | pelvis pitch/lateral tilt/yaw, spinal actions, unclaimed anatomical knee/ankle/arm actions and forearm/wrist channels, constrained to declared control groups and existing mobility. |

Expand bilateral writers to sides first. Reject duplicates or any competing writer for an owned channel even if values agree at one beat. Other channels are the explicit neutral base. The stance's solver cannot adjust a fixed ankle track, an authored rotation of the pelvis, spine, arm, head, or any undeclared group to obtain a lower residual. Geometric knee and anatomical knee movement require enabled knee tracking. The source includes explicit head-neck tracks only when desired; neutral initial head faces with the root. This avoids implicit torso or head compensation.

### 2. Resolve directions in explicit anatomical frames

The canonical world and the initial yaw frame are fixed. A body reference uses the actual T1 anatomical transform, obtained as its posed carrier rotation times inverse neutral carrier basis, including the root yaw. Existing spinal and pelvis rotation actions alone determine this orientation, so no arm-direction resolution cycle is introduced. A `previous_key_pose` direction's first key uses initial yaw; each later key uses T1 at that direction track's preceding authored key. Transform these endpoints to world before interpolation. Evaluate this reference from authored key times, not from previously generated output or a sample-dependent state.

Spherical-interpolate direction endpoints with existing easing, using constant interpolation for equal directions and rejection for antipodal directions without an explicit intermediate key. For `torso`, first interpolate in anatomical T1 coordinates and transform by current T1; for other references apply their fixed world conversion. This preserves smooth spatial intent across keys. Use actual angular distance (`atan2(norm(cross), dot)`) for residuals; avoid componentwise Euler interpolation and normalize only within the declared input norm tolerance.

Compute a world target unit vector `d`, transform it to T1 anatomical axes, and invert existing total shoulder action analytically. For torso-local vector `(x,y,z)`, total elevation is `atan2(hypot(x,y), -z)`, plane is `atan2(sideSign*x, y)`, all in degrees. Use canonical plane zero at the neutral pole. Preserve the authored shoulder twist (or its neutral value). The existing shoulder solver rotates the initial distal -Z direction with this swing while the independent twist about Z preserves that direction; it supplies the dependent clavicle, scapula, glenohumeral position and rotation. Verify dependent coupling and guard conditions with existing mobility. At a representable plane wrap, use the same direction and physical matrix and canonical wrapping. Do not approximate invalid targets by shortening elevation or turning the torso. The legacy elevation/sector limit is 168 degrees in the forward plane. Exact vertical world-overhead needs a feasible torso orientation. The positive fixture with explicit thoracic extension 15 degrees requires elevation 165 degrees (forward plane); the neutral upright version requires 180 degrees and must fail. Both receive static support checks.

### 3. Recover geometric knee flexion without modifying knee anatomy

For each side let `v` be the neutral femoral-center to knee-center vector, `w` the neutral knee-center to talus-center vector, `s(k)` the existing knee translation and `K(k)` the existing knee tracking rotation for action angle `k`. Geometric flexion is `angle(v+s(k), K(k)w)`. Bone-frame transforms cancel out because the whole expression is rotated by the same anatomical hip transform. This is the geometric angle that an observer measures from the three posed centers independently of the anatomical knee action.

Invert the one-dimensional map on the declared non-hyperextension action interval. Use stable cross/dot angle evaluation and deterministic bounded bisection to a target residual below 0.01 degrees on a validated monotone bracket. Check endpoints explicitly (especially zero), ensure finite samples and a monotone bracket over the declared domain using at most 0.25-degree spacing, and fail unreachable targets with the attainable geometric range. If a nonmonotone profile ever invalidates that procedure, report unsupported resolution until its branch policy is separately specified. Accept only independently measured geometric residual at most 0.1 degrees and validate the existing tibial/patellar coupling. Retain both the requested geometric target and the resulting solved anatomical action; the legacy anatomical knee track remains supported as a fixed action.

### 4. Construct fixed feet and solve the planted lower body

Resolve the desired ankle pivots in initial-facing canonical coordinates at `(±width/2, 0, neutral ankle Z)`. Foot rotation `F_s` is a pure yaw about the corresponding pivot, `Rz(-sideSign*toeOut)`. Apply that rigid transform to the neutral hindfoot and forefoot attached landmarks and convert to world with the root transform. Generate each side's flat contact interval and terminal state, including a zero-duration standing pose. Require all anchors on the floor within the existing tighter floor bound and retain the resolved targets. The raw heel-to-forefoot-midpoint landmark vector has a small baseline azimuth bias from unequal medial/lateral ball X offsets (about 0.57 degrees for the right profile). Subtract that side's neutral bias from the measured raw heading so a neutral foot has zero toe-out and the measured heading agrees with the anatomical carrier +Y. This calibration is source-derived and fixed, not a fitted pose correction.

Solve the foot orientation analytically and eliminate the three hip rotation variables from the contact closure. For each side, with `P` the authored pelvis anatomical rotation, `A(a)` the ankle rotation and `I(i)` the existing oblique hindfoot articulation, the absolute femoral anatomical rotation in initial-facing space is:

```
G = F_s * inverse(K(k) * A(a) * I(i))
D = G * (v + s(k) + K(k)*w)
C_s = target_ankle_s - D - P * neutral_pelvis_to_hip_s
hip_relative = inverse(P) * G
```

Use canonical mirrored conventions for side-specific actions and decompose the last matrix with the existing hip action order. Both computed pelvis centers `C_s` must agree and lie on the fixed initial sagittal plane (X=0), while Y and Z are solved placement. Since the hindfoot and talus centers coincide in the approved profile, this construction fixes the hindfoot pivot and heading directly; forefoot extension zero keeps the forefoot pins rigid to the same flat stance. Check the coincidence against the actual selected profile and reject unsupported geometry. Recompute all frames through `KinematicModel` after resolving actions. The elimination is only a proposal for efficient solution construction; independent observation of all three contact pins, rotation, rigid lengths and floor decides success.

For symmetric facing-space targets and actions, a single right-side inverse with the existing bounded inversion interval can solve transverse closure, and the left side follows the canonical reflection. With fixed tracked ankle action, evaluate the inversion residual across the permitted interval (existing sign-change/single-crossing strategy with 61 ordered samples and 60 bisection iterations), retain its unique bounded solution and verify coupled envelopes and both side closures. An explicitly tracked ankle cannot be moved to rescue alignment. Initial standing geometry for unequal toe-out at hip width and zero knee action includes a simple positive case: all ankle and inversion angles zero, hip external rotations matching the headings, and equal pivot heights. More general asymmetry keeps side-specific knee/ankle values and solves both closure systems.

For free ankles or asymmetric lower-body closure, extend the existing bounded damped contact-solving machinery to the reduced residual described above, with sorted variables, fixed seed order and finite work. Reuse its small linear-system solver and bounded backtracking. Avoid a second skeleton or a general optimization dependency. Candidate variables are only untracked ankle actions and hindfoot inversions on their controlled sides. Eliminate hip/placement as above and check both pelvic center agreement in all three coordinates, fixed X, foot target residuals, valid bounds/couplings and required knee tracking and balance. The objective uses dimensionless residuals (positions normalized by H, angular residuals by their own tolerance). Use actual geometric constraints as hard final conditions; balance/tracking slack is zero inside the accepted interval and penalizes violations outside it. Within feasible solutions prefer the smallest normalized departure from canonical neutral free actions, with a symmetric deterministic candidate tie rule. Never use previous output poses as seeds. Use canonical neutral, then a fixed ordered set of free ankle positions at their lower/zero/mid/upper operating points and inversion candidates derived from the contact bracket. Stop at a validated feasible solution or a deterministic bounded failure. Cap each nonlinear attempt at the existing 100 iterations and use the existing deterministic damping/backtracking sequence; a finite seed set and sample budget bound total work. Projection of candidate solver variables onto their permissible ranges does not alter fixed authored values or requested targets. Numerical exhaustion reports `solver-exhausted` with best residual vector; it does not certify impossibility.

The lower-body solver does not set pelvis pitch or move the torso to manufacture balance. Evaluate COM with final arm intent and fixed torso actions, including all 16 actual mass carriers. Check applicable support conditions for every new planted sample rather than branching on the literal fixture ID `squat`. Knee tracking measures each horizontal knee-minus-ankle displacement relative to its initial value, decomposed in measured foot axes. This allows the geometric baseline abduction of a wide stance and retains its absolute initial transverse offset in evidence. The along/across bounds and angular threshold in the spec make changes auditable. No general guarantee of arbitrary asymmetric stance or knee trajectory feasibility is made. The approved asymmetry, width and orientation controls must pass; other incompatible combinations must fail with their conditions.

### 5. Benchmark parameters and feasibility

Author Trial A/B from the same explicit standing intent and depth parameter. The helper derives the five geometric depths `d=[0, peak/2, peak, peak/2, 0]` and authors symmetric pelvis pitch `25*d/90`, lumbar flexion `10*d/90` and ankle dorsiflexion keys `20*sin(pi*d/120)` degrees for the benchmark depths. All these scalar tracks use `ease_in_out` between the same count keys. This makes the pitch, lumbar and ankle trajectory an explicit consumer choice derived from one depth argument, with no depth-specific branch in the solver. Trial B changes only depth and BPM arguments. The sample depth interpolates from the geometric keys, and the action keys interpolate in their own action space. This helper describes the two benchmark amplitudes; it is not a general squat recommendation or a library-internal preferred movement policy.

The ankle curve is an authored benchmark choice to address the changed stance. A provisional analytical calculation using the profile's knee and oblique hindfoot formulas, width 0.210 H and 12-degree toe-out suggests that the former ankle ratio 20/90 would yield about 0.024 H transverse knee excursion and 22 degrees angular deviation at the 60-degree bottom. At 20-degree ankle dorsiflexion it instead predicts about 0.0208 H transverse excursion and 14.4 degrees angular deviation. A scratch mathematical sweep of the resulting piecewise depth/ankle relation (1,001 values from zero to peak per trial) predicts maximum transverse excursion of 0.02077 H for A and 0.01648 H for B, directional error up to 14.403 and 12.773 degrees respectively where forward travel is at least 0.040 H, no negative forward travel and no failed inversion bracket. The proposed transverse bound 0.022 H and directional bound 15 degrees keep a strict, measurable diagonal excursion limit without treating standing abduction as a moving knee error. For example, the anatomical knee actions inferred for geometric depths of 60 and 45 degrees are approximately 60.64 and 45.52 degrees using the current translation model. These calculations are a planning feasibility estimate. The bounded preview and subsequent independent full audit must establish the actual pose, contact, balance, floor, anatomical and intermediate acceptance on the candidate.

The reuse movement uses hip-width parallel feet, geometric knees zero, elbow extension and the same two-beat lumbar flexion 0/20/0 degrees path at BPM 60 for both arm modes. `world: forward` remains horizontal while `torso: forward` tilts with T1. Independent torso and arm evidence must show the 20-degree difference at beat 1. Parallel feet-together and wide poses, asymmetric 6/12-degree toe-out, independent arm targets and the explicit feasible overhead case broaden the positive matrix beyond squats.

### 6. Solved sample, dense evidence and failures

Use one constraint evaluator invoked by the host preparation and verifier at exact beat, after scale and source resolution. Retain v1 shape, timing and verification. Extend v2 preflight to union exact delivered beats, all authored action/constraint keys and contacts, adjacent delivery midpoints, and an ordered 0.01-beat-or-finer dense grid. Use deterministic subdivision for changed angular independent inputs above 0.25 degrees until the limit is satisfied, with a maximum of 100,000 unique checked beat values per request analogous to the existing delivery budget. Fail on exhaustion without silently dropping samples. Use exact rational sample identity where possible and report all numeric residuals with their beat. A dense grid checks a stated finite sampling domain, not proof over every real-valued instant.

Keep host preflight fail-closed. Source validation and replay share v2 schema, semantic writer ownership and source-bound resolved posture construction. Preparation seals the derived stance and contacts, source/lineage, requested actions, geometry targets, canonical solved actions, independently reconstructed host observations and the sample inventory. The typed pose adds `requested_actions` and ordered `posture_constraints`; `actions` retains the canonical solved action semantics. Use the field contract from the public API delta, measuring a vector target in the declared comparison frame and storing the corresponding angular residual in degrees; preserve units for raw position/vector data. Derived records have deterministic reserved identifiers (for example `stance.width`, `stance.foot-heading.L`, `stance.contact.heel.L`, `stance.knee-track.R`, `stance.balance.reference`) distinct from caller kebab-case IDs. Include one record per applicable measured quantity and side, with exact worst beat in the v2 snapshot. Do not replace independently measured values with source intent at report time. Render returns host evidence without promoting it to independent backend acceptance.

Map source shape and unavailable reference failures, competing writers, unsupported controls/domain, analytic unreachability, required measured residual violations, contact loss, and solver exhaustion to the existing source-validation error contract with the documented `details.reason` codes. Include all source/sample/constraint details available, including requested, measured, residual and bound, and `null` measured when solving never produced a candidate. Native replay integrity failure remains separate from source validation. V1 source and prepared records keep their existing meaning.

Independent checks use the existing actual posed carrier rotation/landmark geometry, source-based attachment measurements and backend mesh evaluation. The verifier recomputes geometry targets from authored keys and actual reference poses and all geometric measurements from posed frames. Its residuals cannot be copied from the solver's report. Extend existing prepared-content checks, native midpoints and dense surface/floor pipeline to the new construction and include constrained full samples and midpoints in the native measurement inventory. Keep exact timeline and fixed scene. Mirror complete source intent in the initial character's sagittal plane, preserving anatomical side sign conventions and reflecting world targets about the translated plane. Prefer exact bilateral solutions on symmetric input, and test the asymmetric solver's reflection equivalence inside existing tolerances. Reversed order, direct-time and tempo tests compare the same beat's result. Full suite, dense matrix and installed-wheel rendering happen after early visual acceptance per the approved plan.

## Risks / Trade-offs

- Closed analytical closure is efficient for symmetric flat feet but explicit combinations can overdetermine the available independent actions. The reduced bounded contact path handles supported asymmetry and free ankles, and fails with residuals when it cannot satisfy hard constraints.
- Shoulder elevation and plane are a singular representation at zero elevation. Preserve a canonical plane there, verify the physical carrier orientation across direction interpolation and report an unsupported or discontinuous trajectory instead of concealing a branch jump.
- Correct spatial knee flexion differs from the anatomical action because of model rollback. Measuring center-to-center geometry and action separately prevents inherited action values from being reported as achieved geometry.
- The broad verification workload is required because stance and arms change actual balance, contact and appearance. The early bounded preview and independent full pack have distinct gates. Neither preliminary analytical estimates nor numerical pass flags establish visual approval.
- Parametric posture intent may be possible on one stature but not on another for fixed absolute width. Report exact meters and the selected profile/stature; relative widths use neutral landmarks.

## Migration Plan

Introduce the v2 source, optional posture result records and their validated replay as additive, version-dispatched capabilities. Preserve v1 source validation, constructors, scaled inputs, and existing public entry points and timings. Keep backend input limited to sealed prepared records from the installed package; extend the identity/registry and standard-library replay closure only as required. Update the public usage guide with the parameterized benchmark, torso reference comparison, supported combinations, measurement semantics and error handling. No new runtime dependency or skeleton format is required. Publish under the existing minor-version policy after the accepted candidate has passed independent verification and final human visual review. Existing v1 documents require no migration.

All fixture values and tolerances in this design are project-authored technical acceptance choices. Reuse the existing cleared packaged anatomy, mobility and mass sources under their recorded provenance. Register any additional material actually used and verify commercial and derivative permission before adopting it.

## Proposed Gate 1 bounded early visual preview

Approve this plan together with the change before implementation. The preview demonstrates the primary squat's visual direction and includes all three existing appearances, but its limited evaluation scope carries no numerical, installed-consumer or final visual verdict.

**Fixture and exact scope.** Render Trial A from the same versioned consumer source and parameterized request used for final acceptance. Use the current canonical adult-reference profile scaled to H=1.70 m, identity forward orientation, bilateral 12-degree outward feet at shoulder width, full flat contacts (heel, medial ball and lateral ball on each foot), forward-facing neutral head, extended elbows and both upper-arm vectors authored anterior in the world frame. Geometric knee targets are 0/30/60/30/0 degrees at beats 0/1/2/3/4 with `ease_in_out`, 48 BPM and samples at `i/7` for `i=0..28`. The exact elapsed time is `5i/28` seconds. The matched baseline is the legacy v1 documented `shallow_squat_source(60)` invocation, which scales the original packaged knee/ankle/pelvis/lumbar action tracks by 60/90 and preserves the old stance, arm action and contact semantics. Evaluate the baseline at the five count positions only, 0 through 4, at the same H and BPM. Baseline depth is an anatomical action, whereas the new source targets geometric flexion. Label the distinction and measure both using the same landmark definitions.

Render `skeleton`, `male` and `female` in the fixed `front` and `side` views from the pinned 1024 × 1024 review scene with its 4 m orthographic scale and fixed floor. This is one changed cycle of 29 positions (174 PNGs) plus five baseline count positions (30 PNGs), totaling exactly 204 unannotated source views with the existing skeleton contact-marker policy. No new camera, rear/thorax views, character model, alternate appearance, second clean renderer pass or fixture sweep. Preserve the actual evaluated count and intermediate pose identities in the manifest.

**Bounded route.** Existing installed `prepare` and the host `read_prepared` path call consumer dense preflight, and reconstruction on replay also requires the dense preflight. They are the eventual acceptance route. Do not weaken those calls or produce a superficially valid production preparation with the dense flag omitted. Implement the selected preview as a developer-only orchestration under `tools/`, excluded from the installed consumer API/CLI and distribution. Factor shared source resolution, pose evaluation and native scene construction at internal boundaries as needed. A preview invocation shall:

1. Verify all used material clearances and provenance before use, validate only the essential canonical sources, consumer source schema, ownership, finite inputs, active constraint targets and package/source identities needed for the selected evaluation. One candidate wheel packaging/installation step is allowed for this route. Where an isolated environment is created, use `uv venv` and `uv pip`, record interpreter/prefix, all import origins and versions, package identity, cache, `.pth` contents and `uv pip check` immediately after installation and before testing. Verify backend process visibility under the same privileges and the pinned Blender version/build.
2. Use the same source resolution, stature scaling, posture solver, mobility, contact and coupling evaluation and exact-time evaluator as eventual public preparation. The only time inventory is the 29 Trial A samples and five matched baseline samples. Check required target residuals and selected-pose mobility, rigidity, declared contacts, floor and applicable static-balance plausibility through focused checks on those samples, and stop on failed required constraints. Include selected source/identity and integrity-boundary checks required for this workflow. Do not invoke dense consumer preflight, dense surface/geometry audits or the total-domain fixture verifier for this preview.
3. Bind that exact selected-pose payload to a private, explicitly preview-only identity derived from the canonical consumer documents, resolved source hashes, candidate wheel/resource/implementation identity, fixed scene, chosen characters, stature, beat inventory, sample transforms, targets and provenance. The developer-only transport/manifest is evidence for this run, outside the public prepared/result interchange contract. Use a distinct preview-only format marker and reject it from normal public prepare/replay/render entry points before backend launch. Do not emit a production `PreparedResult`, `RenderResult`, valid public prepared snapshot/receipt or acceptance manifest from this route. No public flags or environment switches waive required validation. Test rejection of preview input with a regular public render invocation before making the images.
4. Dispatch only the bounded selected samples through the existing native Blender scene/character construction and sample application/render methods, using the existing pinned Blender discovery, clean `--background --factory-startup` execution, process supervision, workspace containment, immutable package and character binding/resource closure checks. The developer launcher explicitly loads the identified candidate package rather than broadening Blender import paths or using checkout imports. Recheck preview content/selection and package identity before scene creation, compare exact expected image inventory and validate native execution completion against the bound preview identity. Keep preparation, native render and presentation roots fresh, disjoint and inside the assigned build area. No alternate skeleton, solve logic, camera or renderer. Render-only execution produces no independently verified native geometry verdict. If a safe bounded route preserving these boundaries cannot be implemented, stop and return to the architect before any full consumer preflight or expensive verification.

**Presentation.** Derive all media from those source images in a separate fresh presentation run with the existing review helpers. Provide six before/after contact sheets, one per character and fixed view, with columns arranged at beats 0/1/2/3/4 and two rows for baseline and Trial A. Show the complete Trial A animation as six GIFs (three characters × two views) at the authored interval of `5/28 s`. Use the existing cumulative centisecond duration rounding for GIF and verify a five-second loop to within the existing <10 ms timing bound. Its 28 intervals coalesce the terminal duplicate into the next cycle's first frame, while all 29 source PNGs and the terminal count remain available. Use one registered transition onion skin per character/view at changed beats 1, 10/7 and 2. Preserve source registration and fixed projection.

For each character and view provide detail comparisons at beats 0, 2 and 4 using the fixed, zero-based (left, upper, right-exclusive, lower-exclusive) pixel crop rectangles below. They are derived from the 1024 square, 4 m orthographic projection at H=1.70 m and apply unchanged to baseline and Trial A.

| Region | Pixel rectangle |
| --- | --- |
| Shoulders and arms | [280, 360, 760, 570] |
| Waist and hips | [328, 490, 696, 660] |
| Knees | [350, 590, 674, 725] |
| Feet and soles | [350, 700, 674, 790] |

These crops are postprocessing of existing source views. If a required detail cannot be inspected through these rectangles, return to the architect for a bounded plan amendment before additional rendering.

Record in the preview index the exact source documents and hashes, package/backend/scene identity, selected fixtures/characters/views/pose IDs and beat times, image paths and hashes, GIF timing checks, crop source images/coordinates, selected requested versus measured residuals and visible limitations. Ask the human to examine initial stance and foot yaw, arm horizontality and elbow extension from start through descent/ascent, natural trunk/hip lowering, bilateral alignment and loop return, stable support and surface readability. Note separately that the current preview has selected developer checks only.

**Gate and deferred work.** Record the explicit human decision with message reference, preview identity and scope in the existing change hand-off. Rejection or no decision blocks full suites, full fixture/tempo/stature matrices, all dense consumer validation/replay and dense numerical/surface audits, native full evaluations and sealed midpoints, Trial A2 and repeated rendering, Trial B, reuse and alternate/asymmetric stance acceptance, full installed external-consumer acceptance, final acceptance pack and independent review. The non-squat reuse acceptance is the two-beat hip-width planted 0/20/0-degree `lumbar.flexion` example with zero toe-out and zero geometric knee targets, BPM 60, comparing world/torso arms with `ease_in_out` torso-action keys. It remains outside the early visual inventory.

After explicit acceptance, conduct the prescribed joint pre-freeze audit, resolve in-scope discrepancies and freeze source and candidate package identity. Re-evaluate the selected Trial A sample transforms with the normal installed consumer preparation and compare their content and identities with development preview evidence. The normal public acceptance path performs its mandatory dense preflight, integrity replay and the full required checks and independent demonstrations in this change. If an intervening visual-affecting change alters the proposed appearance, pose, motion, scene or rendering, obtain a fresh preview and early acceptance before further expensive work. Technical-only changes follow the existing identity/reverification rules. The final pack and Human Gate 2 remain independently required irrespective of the preview verdict.

Use fresh sibling run roots with the established five-component convention, for example `build/add-motion-posture-constraints_r1_dev_try-1_preview-input/`, `build/add-motion-posture-constraints_r1_dev_try-1_preview-render/` and `build/add-motion-posture-constraints_r1_dev_try-1_preview-pack/`. Retries use new attempts. Apply the existing role-bounded cleanup and activity/containment rules and keep durable acceptance decisions outside disposable runs.
