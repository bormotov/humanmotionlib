# SPDX-License-Identifier: Apache-2.0
"""Run the documented posture guide with an installed wheel in an external workspace."""

import argparse
import ast
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from PIL import Image


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_path(role, attempt, kind):
    if role not in ("dev", "reviewer") or not isinstance(attempt, int) or attempt < 1:
        raise ValueError("Select dev or reviewer and a positive attempt")
    return f"build/add-motion-posture-constraints_r6_{role}_try-{attempt}_{kind}"


def stage_guide(usage, destination):
    """Copy only the two authored public guide factories for an external caller."""
    import re

    blocks = re.findall(r"```python\n(.*?)\n```", Path(usage).read_text(), re.S)
    functions = {}
    for block in blocks:
        tree = ast.parse(block)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name in (
                    "posture_squat_source", "torso_reference_source", "shallow_squat_source"):
                functions[node.name] = ast.get_source_segment(block, node)
    if len(functions) != 3:
        raise ValueError("Documented factories missing")
    Path(destination).write_text("\n\n".join(functions.values()) + "\n", encoding="utf-8")


def timeline_signature(prepared):
    return [
        [(entry.sample_id, str(entry.beat), str(entry.seconds)) for entry in timeline.entries]
        for timeline in prepared.timelines
    ]


def canonical(prepared):
    """Exclude run paths and seals, retaining all public pose and timing values."""
    return {"poses": [pose.to_dict() for pose in prepared.poses],
            "timelines": [timeline.to_dict() for timeline in prepared.timelines],
            "consumer_motion": prepared.to_dict()["consumer_motion"]}


def decoded_hash(path):
    with Image.open(path) as image:
        pixels = image.convert("RGBA")
        return hashlib.sha256(str(pixels.size).encode() + pixels.tobytes()).hexdigest()


def max_difference(left, right):
    """Compare native numeric trees while requiring identical structure."""
    if isinstance(left, dict) and isinstance(right, dict) and left.keys() == right.keys():
        return max((max_difference(left[key], right[key]) for key in left), default=0)
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        return max((max_difference(a, b) for a, b in zip(left, right)), default=0)
    if isinstance(left, (float, int)) and isinstance(right, (float, int)):
        if not math.isfinite(left) or not math.isfinite(right):
            raise ValueError("Nonfinite native evidence")
        return abs(left - right)
    if left != right:
        raise ValueError("Native evidence structure differs")
    return 0


def vertex_difference(first, second):
    """Compare corresponding world-space vertices in meters."""
    if len(first) != len(second):
        raise ValueError("Vertex inventory differs")
    maximum = 0.0
    for a, b in zip(first, second):
        if len(a) != 3 or len(b) != 3 or not all(math.isfinite(x) for x in (*a, *b)):
            raise ValueError("Invalid native vertex")
        maximum = max(maximum, math.dist(a, b))
    return maximum


def surface_difference(first, second, rest=False):
    if rest:
        a, b = first["components"], second["components"]
        if [c["id"] for c in a] != [c["id"] for c in b]:
            raise ValueError("Rest component inventory differs")
        pairs = zip(a, b)
    else:
        if first["sample_id"] != second["sample_id"] or first["beat"] != second["beat"]:
            raise ValueError("Native surface sample identity differs")
        a, b = first["components"], second["components"]
        if [c["id"] for c in a] != [c["id"] for c in b]:
            raise ValueError("Surface component inventory differs")
        pairs = zip(a, b)
    maximum = 0.0
    for a, b in pairs:
        if a["vertex_ids"] != b["vertex_ids"]:
            raise ValueError("Native surface vertex IDs differ")
        field = "native_rest_vertices_m" if rest else "vertices_m"
        maximum = max(maximum, vertex_difference(a[field], b[field]))
    return maximum


def compare_native_surfaces(first, second, height):
    maxima = {"rest_m": surface_difference(first["reference"], second["reference"], rest=True)}
    for group in ("samples", "dense_samples"):
        a, b = first["evaluated"][group], second["evaluated"][group]
        if len(a) != len(b):
            raise ValueError(f"Native surface {group} inventory differs")
        maxima[group + "_m"] = max((surface_difference(x, y) for x, y in zip(a, b)), default=0)
    if max(maxima.values()) > 1e-6 * height:
        raise ValueError(f"Native surface repeatability exceeds 1e-6 H: {maxima}")
    return maxima


def compare_repeats(cases, report):
    if canonical(cases["a"]) != canonical(cases["a2"]):
        raise ValueError("A/A2 canonical records differ")
    report["canonical_a_a2"] = "pass"
    if "images" not in report["cases"]["a"]:
        return
    def image_map(name):
        return {(item["sample"], item["character"], item["view"]): item["pixel_sha256"]
                for item in report["cases"][name]["images"]}
    if image_map("a") != image_map("a2"):
        raise ValueError("A/A2 decoded pixels differ")
    report["decoded_a_a2"] = "pass"
    paths = [report["cases"][name]["evaluated"] for name in ("a", "a2")]
    native = [json.loads(Path(path).read_text()) for path in paths]
    difference = max_difference(native[0]["samples"], native[1]["samples"])
    if difference > 1e-6 * 1.70:
        raise ValueError("A/A2 native geometry differs")
    report["native_a_a2_max_difference"] = difference
    dense_difference = max_difference(native[0].get("dense_samples", []),
                                      native[1].get("dense_samples", []))
    if dense_difference > 1e-6 * 1.70:
        raise ValueError("A/A2 native midpoint geometry differs")
    report["native_a_a2_dense_max_difference"] = dense_difference
    report["surface_a_a2_maxima"] = {}
    for character in ("male", "female"):
        documents = []
        for name in ("a", "a2"):
            root = Path(report["cases"][name]["surface_root"]) / character
            documents.append({"reference": json.loads((root / "surface-reference.json").read_text()),
                              "evaluated": json.loads((root / "surface-evaluated.json").read_text())})
        report["surface_a_a2_maxima"][character] = compare_native_surfaces(*documents, 1.70)


def compare_preview(prepared, preview):
    preview_record = json.loads(Path(preview).read_text())
    selected = preview_record["scene_payload"]["samples"]
    production = json.loads(prepared.prepared_path.read_text())
    fields = ("id", "fixture", "beat", "frame_id", "expected_actions",
              "frames", "fk_deltas", "world_root", "contacts", "guides")
    by_id = {sample["id"]: sample for sample in production["samples"]}
    primary = [sample for sample in selected if sample["id"] in by_id]
    if len(primary) != 29 or len(by_id) != 29 or len({s["id"] for s in primary}) != 29:
        raise ValueError("Preview primary inventory differs")
    timelines = production["sampling"]["consumer-posture-squat"]
    if len(timelines) != 1 or timelines[0]["bpm"] != preview_record["bpm"]:
        raise ValueError("Preview tempo differs")
    timeline = timelines[0]
    animation = timeline["animation"]
    static = timeline["static"]
    if ([entry["sample_id"] for entry in animation] != list(by_id)
            or len(static) != 5 or len({entry["sample_id"] for entry in static}) != 5):
        raise ValueError("Preview timeline inventory differs")
    if [Fraction(e["beat"]["numerator"], e["beat"]["denominator"]) for e in static] != list(range(5)):
        raise ValueError("Preview static counts differ")

    def fraction(value):
        return Fraction(value["numerator"], value["denominator"])

    for entry in animation + static:
        sample = by_id.get(entry["sample_id"])
        if (sample is None or entry["beat"] != sample["beat"]
                or entry["frame_id"] != sample["frame_id"]
                or fraction(entry["seconds"]) != fraction(sample["beat"]) * Fraction(60, timeline["bpm"])):
            raise ValueError(f"Preview timeline mismatch for {entry['sample_id']}")
    for sample in primary:
        other = by_id[sample["id"]]
        if any(sample[field] != other[field] for field in fields):
            raise ValueError(f"Preview mismatch for {sample['id']}")
        beat = fraction(sample["beat"])
        if (fraction(sample["seconds"]) != beat * Fraction(60, preview_record["bpm"])
                or fraction(other["seconds"]) != beat * Fraction(60, production["primary_bpm"])):
            raise ValueError(f"Preview sample time mismatch for {sample['id']}")
    return {"samples": len(primary), "fields": fields, "timeline_bpm": timeline["bpm"],
            "canonical_sample_bpm": production["primary_bpm"], "preview_file_sha256": digest(preview),
            "preview_content_sha256": preview_record["content_sha256"]}


def run(workspace, guide, checkout, render, preview=None, baselines=False, role="dev", attempt=1):
    import humanmotionlib
    from humanmotionlib.api import prepare, render as generate

    workspace = Path(workspace).resolve()
    checkout = Path(checkout).resolve()
    if workspace.is_relative_to(checkout) or Path(humanmotionlib.__file__).resolve().is_relative_to(checkout):
        raise ValueError("External workspace and installed package must be outside checkout")
    if any(Path(p).resolve().is_relative_to(checkout) for p in sys.path if p):
        raise ValueError("Checkout import path is present")
    namespace = {"__name__": "external_posture_guide"}
    exec(compile(Path(guide).read_text(), str(guide), "exec"), namespace)
    squat = namespace["posture_squat_source"]
    torso = namespace["torso_reference_source"]
    cases = [("a", squat(60), 48, 29), ("a2", squat(60), 48, 29),
             ("b", squat(45), 60, 21), ("world", torso("world"), 60, 11),
             ("torso", torso("torso"), 60, 11)]
    report = {"guide_sha256": digest(guide), "package": str(humanmotionlib.__file__),
              "cases": {}}
    prepared_cases = {}
    for name, source, bpm, count in cases:
        output = run_path(role, attempt, f"{name}-prepare") + "/input.json"
        prepared = prepare(workspace=workspace, output=output, motion=source,
                           stature=1.70, bpms=(bpm,))
        if len(prepared.poses) != count:
            raise ValueError(f"{name}: unexpected sample count")
        signature = timeline_signature(prepared)
        if sorted(map(len, signature)) != sorted((5 if count != 11 else 3, count)):
            raise ValueError(f"{name}: unexpected timeline counts")
        prepared_cases[name] = prepared
        entry = {"prepared_sha256": prepared.prepared_sha256,
                 "prepared_path": str(prepared.prepared_path), "timelines": signature,
                 "source": source}
        if render:
            result = generate(prepared, workspace=workspace,
                              output=run_path(role, attempt, f"{name}-render"),
                              characters=("skeleton", "male", "female"))
            entry["images"] = [
                {"sample": image.sample_id, "character": image.character_id,
                 "view": image.view, "sha256": digest(image.path),
                 "pixel_sha256": decoded_hash(image.path), "path": str(image.path)}
                for image in result.images
            ]
            entry["receipt"] = str(result.receipt_path)
            entry["evaluated"] = str(result.artifacts["evaluated"])
            entry["surface_root"] = str(result.output_root / "characters")
        report["cases"][name] = entry
    if baselines:
        baseline = namespace["shallow_squat_source"]
        for peak, bpm in ((60, 48), (45, 60), (90, 60)):
            name = f"v1-{peak}"
            output = run_path(role, attempt, f"{name}-prepare") + "/input.json"
            options = ({"fixtures": ("squat",)} if peak == 90 else {"motion": baseline(peak)})
            prepared = prepare(workspace=workspace, output=output, stature=1.70,
                               bpms=(bpm,), **options)
            entry = {"prepared_path": str(prepared.prepared_path),
                     "prepared_sha256": prepared.prepared_sha256,
                     "timelines": timeline_signature(prepared)}
            if render:
                result = generate(prepared, workspace=workspace,
                                  output=run_path(role, attempt, f"{name}-render"),
                                  characters=("skeleton", "male", "female"))
                entry["images"] = [
                    {"sample": image.sample_id, "character": image.character_id,
                     "view": image.view, "sha256": digest(image.path), "path": str(image.path)}
                    for image in result.images]
                entry["evaluated"] = str(result.artifacts["evaluated"])
                entry["receipt"] = str(result.receipt_path)
            report["cases"][name] = entry
    compare_repeats(prepared_cases, report)
    if preview:
        report["preview_comparison"] = compare_preview(prepared_cases["a"], preview)
    (workspace / "posture-acceptance.json").write_text(json.dumps(report, indent=2))
    return prepared_cases


def host_matrix(workspace, guide, role="dev", attempt=1):
    """Prepare and independently verify each stature using the installed CLI."""
    from humanmotionlib.api import prepare

    namespace = {"__name__": "external_posture_guide"}
    exec(compile(Path(guide).read_text(), str(guide), "exec"), namespace)
    squat = namespace["posture_squat_source"]
    torso = namespace["torso_reference_source"]
    reports = []
    for stature in (1.50, 1.70, 1.90):
        sources = [("a", squat(60), 48, 29), ("b", squat(45), 60, 21),
                   ("world", torso("world"), 60, 11), ("torso", torso("torso"), 60, 11)]
        for name, source, bpm, count in sources:
            height = str(stature).replace(".", "")
            output = run_path(role, attempt, f"h{height}-{name}") + "/input.json"
            result = prepare(workspace=workspace, output=output, motion=source,
                             stature=stature, bpms=(bpm,))
            if len(result.poses) != count:
                raise ValueError(f"Unexpected sample count for {name} at {stature}")
            verification = verify_host_dense(workspace, result.prepared_path, role, attempt,
                                             f"h{height}-{name}-verify")
            reports.append({"case": name, "stature": stature,
                            "prepared_sha256": result.prepared_sha256,
                            "timelines": timeline_signature(result),
                            "verification": verification,
                            "consumer_motion": result.to_dict()["consumer_motion"]})
    baseline = namespace["shallow_squat_source"]
    for peak, bpm in ((60, 48), (45, 60), (90, 60)):
        output = run_path(role, attempt, f"v1-{peak}-prepare") + "/input.json"
        result = prepare(workspace=workspace, output=output, motion=baseline(peak),
                         stature=1.70, bpms=(bpm,))
        verification = verify_host_dense(workspace, result.prepared_path, role, attempt,
                                         f"v1-{peak}-verify")
        reports.append({"case": f"v1-{peak}", "stature": 1.70,
                        "prepared_sha256": result.prepared_sha256,
                        "verification": verification,
                        "timelines": timeline_signature(result)})
    (Path(workspace) / "posture-host-matrix.json").write_text(json.dumps(reports, indent=2))


def verify_host_dense(workspace, prepared_path, role, attempt, kind):
    """Run the installed verifier in a separate process and disjoint sibling run."""
    workspace = Path(workspace).resolve()
    output = workspace / run_path(role, attempt, kind) / "report.json"
    subprocess.run([sys.executable, "-I", "-m", "humanmotionlib", "--workspace",
                    str(workspace), "verify-skeleton", "--input", str(prepared_path),
                    "--output", str(output), "--transforms-only", "--dense"], check=True,
                   cwd=workspace)
    report = json.loads(output.read_text())
    if report.get("status") != "pass" or report.get("dense", {}).get("status") != "pass":
        raise ValueError(f"Independent host dense verification failed: {output}")
    return {"path": str(output), "sha256": digest(output), "status": report["status"],
            "dense_status": report["dense"]["status"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-guide", nargs=2, metavar=("USAGE", "DESTINATION"))
    parser.add_argument("--workspace")
    parser.add_argument("--guide")
    parser.add_argument("--checkout")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--preview")
    parser.add_argument("--host-matrix", action="store_true")
    parser.add_argument("--baselines", action="store_true")
    parser.add_argument("--role", choices=("dev", "reviewer"), default="dev")
    parser.add_argument("--attempt", type=int, default=1)
    args = parser.parse_args()
    if args.stage_guide:
        stage_guide(*args.stage_guide)
    else:
        if not all((args.workspace, args.guide, args.checkout)):
            parser.error("--workspace, --guide and --checkout are required")
        if args.host_matrix:
            import humanmotionlib
            checkout = Path(args.checkout).resolve()
            if (Path(args.workspace).resolve().is_relative_to(checkout)
                    or Path(humanmotionlib.__file__).resolve().is_relative_to(checkout)
                    or any(Path(p).resolve().is_relative_to(checkout) for p in sys.path if p)):
                raise ValueError("Checkout paths are present in external execution")
            host_matrix(Path(args.workspace).resolve(), args.guide, args.role, args.attempt)
        else:
            run(args.workspace, args.guide, args.checkout, args.render, args.preview,
                args.baselines, args.role, args.attempt)


if __name__ == "__main__":
    main()
