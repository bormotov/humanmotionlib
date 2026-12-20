# SPDX-License-Identifier: Apache-2.0
"""Developer-only transport and supervised launcher for the bounded posture preview."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZipFile

FORMAT = "hml-posture-preview/v1"
CHARACTERS = ("skeleton", "male", "female")
VIEWS = ("front", "side")
PRIMARY = "consumer-posture-squat"
BASELINE = "consumer-selected-squat-depth"


def documented_sources():
    """Use the exact two documented consumer factories without executing the guide."""
    import ast

    guide = (Path(__file__).resolve().parents[1] / "docs" / "usage.md").read_text()
    blocks = guide.split("```python\n")[1:]
    factories = {}
    for block in blocks:
        block = block.split("```", 1)[0]
        if "def posture_squat_source(" not in block and "def shallow_squat_source(" not in block:
            continue
        tree = ast.parse(block)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in {
                "posture_squat_source", "shallow_squat_source"
            }:
                namespace = {}
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(guide), "exec"), namespace)
                factories[node.name] = namespace[node.name]
    return factories["posture_squat_source"](60), factories["shallow_squat_source"](60)


def selected_scene_payload():
    """Evaluate only the approved 29 primary and five baseline positions."""
    from copy import deepcopy
    from fractions import Fraction
    from humanmotionlib.consumer_motion import resolve_consumer_document
    from humanmotionlib.diagnostics import DiagnosticEvaluator
    from humanmotionlib.kinematics import KinematicModel
    from humanmotionlib.package_resources import runtime_manifest, manifest_sha256, verify_runtime_integrity
    from humanmotionlib.poses import scaled_profile, scale_meter_fields, to_deltas
    from humanmotionlib.posture import PostureSolver, validate_selected_baseline
    from humanmotionlib.sampling import rational
    from humanmotionlib.runtime import backend_contract
    from humanmotionlib.source_validation import validate_document
    from humanmotionlib.validate import load_sources, check_provenance, walk_records
    from humanmotionlib.package_resources import read_text

    manifest = verify_runtime_integrity()
    sources, _ = load_sources("adult-reference-v1")
    # Limit the diagnostic inventory to the two required bases and the baseline ancestry.
    by_id = {item["id"]: item for item in sources["diagnostics"]}
    sources["diagnostics"] = [by_id["neutral"], by_id["squat"]]
    for name in ("profile", "mobility", "body-groups", "humanoid-map", "review-scene"):
        validate_document(sources[name], name)
    for diagnostic in sources["diagnostics"]:
        validate_document(diagnostic, "diagnostic")
    register = read_text("docs/used-materials.md")
    for record in walk_records(sources):
        check_provenance(record, register)
    hashes = dict(manifest["resources"])
    hashes["backend-contract.json"] = manifest["backend_contract"]
    documents = documented_sources()
    resolved = [resolve_consumer_document(document, "adult-reference-v1", sources, hashes,
                stature_m=1.70, bpms=(48,)) for document in documents]
    reference_height = sources["profile"]["stature_m"]
    sources["profile"] = scaled_profile(sources["profile"], 1.70)
    sources["mobility"] = scale_meter_fields(sources["mobility"], 1.70 / reference_height)
    sources["diagnostics"] = scale_meter_fields(sources["diagnostics"], 1.70 / reference_height)
    primary, baseline = [item["resolved"] for item in resolved]
    sources["diagnostics"].append(scale_meter_fields(deepcopy(baseline), 1.70 / reference_height))
    model = KinematicModel(sources["profile"], sources["mobility"])
    solver = PostureSolver(model, primary)
    evaluator = DiagnosticEvaluator(sources)
    samples = []
    for fixture, beats in ((baseline, [Fraction(i) for i in range(5)]),
                           (primary, [Fraction(i, 7) for i in range(29)])):
        for index, beat in enumerate(beats):
            solved = (solver.solve(beat) if fixture is primary
                      else evaluator.evaluate(fixture["id"], float(beat)))
            if fixture is baseline:
                solved["selected_checks"] = validate_selected_baseline(model, solved, float(beat))
            for record in solved.get("posture_constraints", []):
                if record["status"] != "pass":
                    raise ValueError(f"preview constraint failed at {beat}: {record}")
            sample = {"id": f"{fixture['id']}/{index:05d}", "fixture": fixture["id"],
                      "beat": rational(beat), "seconds": rational(beat * Fraction(5, 4)),
                      "frame_id": index, "expected_actions": solved["actions"],
                      "world_root": solved.get("world_root", fixture["world_root"]), "contacts": solved["contacts"],
                      "frames": solved["frames"], "guides": solved["guides"],
                      "fk_deltas": to_deltas(sources["profile"], solved["frames"])}
            for key in ("requested_actions", "posture_constraints", "selected_checks"):
                if key in solved:
                    sample[key] = solved[key]
            samples.append(sample)
    samples.sort(key=lambda sample: sample["id"])
    return {"format": "hml-posture-preview-scene/v1", "sources": sources,
            "source_hashes": hashes, "backend_contract": backend_contract(),
            "package_identity": {"version": manifest["version"],
                "manifest_sha256": manifest_sha256(), "implementation": manifest["implementation"]},
            "consumer_sources": [item["snapshot"] for item in resolved], "samples": samples}


def validate_inventory(payload):
    """Require the exact approved selection and ordered rational beat inventory."""
    from fractions import Fraction

    if payload.get("format") != FORMAT or payload.get("characters") != list(CHARACTERS):
        raise ValueError("unsupported preview format or character selection")
    if payload.get("views") != list(VIEWS) or payload.get("bpm") != 48:
        raise ValueError("unsupported preview views or tempo")
    prepared = payload["scene_payload"]
    if prepared["sources"]["profile"]["stature_m"] != 1.70:
        raise ValueError("preview requires stature 1.70 m")
    expected = [(PRIMARY, i, Fraction(i, 7)) for i in range(29)]
    expected += [(BASELINE, i, Fraction(i)) for i in range(5)]
    expected.sort(key=lambda row: (row[0], row[1]))
    actual = []
    for sample in prepared["samples"]:
        beat = sample["beat"]
        actual.append((sample["fixture"], sample["frame_id"],
                       Fraction(beat["numerator"], beat["denominator"])))
        if sample["id"] != f"{sample['fixture']}/{sample['frame_id']:05d}":
            raise ValueError("preview sample identity mismatch")
    if actual != expected:
        raise ValueError("preview sample inventory differs from approved selection")
    if len({sample["id"] for sample in prepared["samples"]}) != len(expected):
        raise ValueError("duplicate preview sample")


def verify_wheel(wheel):
    """Bind the loaded implementation and resources to the supplied candidate wheel."""
    from humanmotionlib.package_resources import verify_runtime_integrity, manifest_sha256

    manifest = verify_runtime_integrity()
    with ZipFile(wheel) as archive:
        manifest_bytes = archive.read("humanmotionlib/resources/runtime-manifest.json")
        if hashlib.sha256(manifest_bytes).hexdigest() != manifest_sha256():
            raise ValueError("candidate wheel manifest differs from loaded package")
        for logical, digest in manifest["resources"].items():
            data = archive.read("humanmotionlib/resources/" + logical)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("candidate wheel resource mismatch: " + logical)
        for logical, digest in manifest["implementation"].items():
            if hashlib.sha256(archive.read(logical)).hexdigest() != digest:
                raise ValueError("candidate wheel implementation mismatch: " + logical)
    return {"wheel_sha256": hashlib.sha256(Path(wheel).read_bytes()).hexdigest(),
            "manifest_sha256": manifest_sha256(), "version": manifest["version"]}


def make_transport(scene_payload, wheel):
    """Seal a private payload and its character closure."""
    from humanmotionlib.api import _build_render_request
    from humanmotionlib.prepared import seal

    wheel_identity = verify_wheel(wheel)
    scene_payload = seal(scene_payload)
    result = SimpleNamespace(profile_id=scene_payload["sources"]["profile"]["id"],
                             stature_m=1.70)
    request, _, _ = _build_render_request(scene_payload, result, CHARACTERS, render_only=True)
    payload = seal({"format": FORMAT, "characters": list(CHARACTERS), "views": list(VIEWS),
                    "bpm": 48, "wheel_identity": wheel_identity,
                    "scene_payload": scene_payload, "character_request": request})
    validate_inventory(payload)
    return payload


def verify_transport(payload, expected_digest, *, blender=False):
    from humanmotionlib.prepared import content_hash
    from humanmotionlib.package_resources import verify_runtime_integrity, manifest_sha256
    from humanmotionlib.runtime import backend_contract

    unsealed = dict(payload)
    digest = unsealed.pop("content_sha256", None)
    if digest != expected_digest or content_hash(unsealed) != digest:
        raise ValueError("preview payload identity mismatch")
    validate_inventory(payload)
    manifest = verify_runtime_integrity()
    identity = payload["wheel_identity"]
    if identity["manifest_sha256"] != manifest_sha256() or identity["version"] != manifest["version"]:
        raise ValueError("preview candidate package identity mismatch")
    scene = payload["scene_payload"]
    if scene.get("format") != "hml-posture-preview-scene/v1":
        raise ValueError("preview scene format mismatch")
    scene_unsealed = dict(scene)
    scene_digest = scene_unsealed.pop("content_sha256", None)
    if content_hash(scene_unsealed) != scene_digest:
        raise ValueError("preview scene identity mismatch")
    package = scene["package_identity"]
    if (package["manifest_sha256"] != manifest_sha256()
            or package["implementation"] != manifest["implementation"]
            or package["version"] != manifest["version"]):
        raise ValueError("preview scene package mismatch")
    request = dict(payload["character_request"])
    request_digest = request.pop("render_identity", None)
    if (content_hash(request) != request_digest or request["prepared_sha256"] != scene_digest
            or request["character_ids"] != list(CHARACTERS)
            or request["package_identity"] != package
            or request["backend_contract"] != backend_contract()
            or request["native_midpoint_samples"]):
        raise ValueError("preview character request mismatch")
    if blender:
        from humanmotionlib.build_skeleton import _validate_character_request_closure
        from humanmotionlib.package_resources import read_bytes
        _validate_character_request_closure(request, scene, read_bytes)
    return scene, payload["character_request"]


def launch(input_path, output, wheel, workspace):
    """Run the bound private payload using the existing process supervisor."""
    import humanmotionlib
    from humanmotionlib.runtime import (inspect_blender, invocation, validate_run_root,
                                      validate_operation_root, resolve_workspace_path)
    from humanmotionlib.runtime import file_sha256, update_receipt

    source = resolve_workspace_path(input_path, workspace)
    output = validate_operation_root(output, workspace)
    input_root = validate_run_root(source.parent, workspace)
    if input_root == output or input_root.is_relative_to(output) or output.is_relative_to(input_root):
        raise ValueError("preview input and output runs must be disjoint")
    if output.exists() and any(output.iterdir()):
        raise ValueError("preview output run must be empty")
    source_sha256 = file_sha256(source)
    payload = json.loads(source.read_text())
    digest = payload["content_sha256"]
    scene, _ = verify_transport(payload, digest)
    if verify_wheel(wheel) != payload["wheel_identity"]:
        raise ValueError("preview wheel identity mismatch")
    output.mkdir(parents=True, exist_ok=True)
    probe = inspect_blender(output, workspace=workspace)
    script = Path(__file__).with_name("posture_preview_blender.py").resolve()
    command = [probe["receipt"]["executable"], "--background", "--factory-startup",
               "--python-exit-code", "1", "--python", str(script), "--",
               "--input", str(source), "--output", str(output), "--workspace", str(workspace),
               "--package", str(Path(humanmotionlib.__file__).resolve().parent),
               "--expected-sha256", digest]
    expected = []
    for sample in scene["samples"]:
        for character in CHARACTERS:
            prefix = Path() if character == "skeleton" else Path(character)
            for view in VIEWS:
                expected.append(output / "frames" / prefix / sample["fixture"] / view /
                                f"{sample['frame_id']:05d}.png")
    expected.extend((output / "preview-manifest.json",))
    receipt = invocation(command, run_root=output, operation="preview-render", cwd=workspace,
                         timeout_seconds=14400, source_sha256=digest, expected_outputs=expected,
                         workspace=workspace)
    if not any(phase.get("phase") == "script_complete" and phase.get("preview_sha256") == digest
               for phase in receipt.get("phases", [])):
        update_receipt(receipt, state="failed", outcome="preview-identity-mismatch")
        raise ValueError("preview completion identity missing")
    manifest = json.loads((output / "preview-manifest.json").read_text())
    if manifest.get("preview_sha256") != digest or manifest.get("image_count") != 204:
        raise ValueError("preview manifest identity mismatch")
    expected_records = []
    for sample in scene["samples"]:
        for character in CHARACTERS:
            prefix = Path() if character == "skeleton" else Path(character)
            for view in VIEWS:
                relative = Path("frames") / prefix / sample["fixture"] / view / f"{sample['frame_id']:05d}.png"
                expected_records.append({"sample_id": sample["id"], "beat": sample["beat"],
                                         "character": character, "view": view, "path": str(relative),
                                         "sha256": file_sha256(output / relative)})
    if manifest.get("images") != expected_records:
        raise ValueError("preview manifest image identities differ from expected output")
    if {path.resolve() for path in (output / "frames").rglob("*.png")} != set(expected[:-1]):
        raise ValueError("preview rendered inventory mismatch")
    if file_sha256(source) != source_sha256:
        raise ValueError("preview source changed")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "render"))
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    if args.operation == "prepare":
        from humanmotionlib.prepared import write_json
        from humanmotionlib.runtime import validate_run_root

        root = validate_run_root(args.output, args.workspace)
        if root.exists() and any(root.iterdir()):
            raise ValueError("preview input run must be empty")
        payload = make_transport(selected_scene_payload(), args.wheel)
        verify_transport(payload, payload["content_sha256"])
        write_json(root / "preview.json", payload)
        # The ordinary public reader must reject this transport before probing Blender.
        from humanmotionlib.api import render, GenerationError
        try:
            render(root / "preview.json", workspace=args.workspace,
                   output=root.parent / "unused-preview-output", images=False)
        except GenerationError as error:
            if error.code != "input-integrity":
                raise ValueError("public replay failed for an unexpected reason") from error
        else:
            raise ValueError("public replay accepted private preview")
    else:
        if args.input is None:
            parser.error("render requires --input")
        launch(args.input, args.output, args.wheel, args.workspace)


if __name__ == "__main__":
    main()
