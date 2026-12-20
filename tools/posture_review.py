# SPDX-License-Identifier: Apache-2.0
"""Assemble posture review media from already verified, registered source images."""

import argparse
import csv
from fractions import Fraction
import hashlib
from html import escape
import json
from pathlib import Path
import tempfile

from PIL import Image, ImageDraw, ImageOps
from humanmotionlib.review_graphics import gif, label, sheet


def checked_images(root, entries, expected):
    """Require the exact declared image inventory and verify every file hash."""
    root = Path(root).resolve()
    images = {}
    for entry in entries:
        key = (entry["fixture"], entry["character"], entry["view"], Fraction(entry["beat"]))
        path = (root / entry["path"]).resolve()
        if not path.is_relative_to(root) or key in images:
            raise ValueError("Escaping image path or duplicate sample")
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"Missing or altered image: {path}")
        images[key] = path
    if set(images) != set(expected):
        raise ValueError("Image inventory does not match requested samples")
    return images


def residual_table(records, output):
    """Write measured values and their worst beats without changing their units."""
    fields = ("fixture", "character", "stature", "sample_id", "constraint_id", "side",
              "target_kind", "reference_frame", "comparison_frame", "requested", "measured",
              "residual", "tolerance", "allowed_range", "value_unit", "residual_unit",
              "beat", "status", "evidence")
    with Path(output).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        for record in records:
            writer.writerow({key: json.dumps(value) if isinstance(value, (list, dict)) else value
                             for key, value in record.items() if key in fields})


def worst_residuals(records):
    """Retain the largest observed residual for each attributed constraint."""
    worst = {}
    for record in records:
        key = tuple(record.get(field) for field in
                    ("fixture", "character", "stature", "constraint_id", "side"))
        residual = record.get("residual")
        if not isinstance(residual, (float, int)):
            continue
        if key not in worst or abs(residual) > abs(worst[key]["residual"]):
            worst[key] = record
    return list(worst.values())


def transition_overlay(paths, output):
    """Tint registered views in temporal order for descent/ascent inspection."""
    if len(paths) != 3:
        raise ValueError("Three registered views are required")
    layers = []
    for path in paths:
        with Image.open(path) as image:
            layers.append(ImageOps.grayscale(image))
    if len({layer.size for layer in layers}) != 1:
        raise ValueError("Overlay dimensions differ")
    # Dark strokes on a light background receive a distinct color per time.
    masks = [ImageOps.invert(layer) for layer in layers]
    canvas = Image.new("RGB", layers[0].size, "white")
    for mask, color in zip(masks, ((205, 50, 45), (35, 145, 80), (40, 80, 210))):
        canvas = Image.composite(Image.new("RGB", canvas.size, color), canvas, mask)
    canvas.save(output)


def comparison_sheet(before, after, beats, output):
    if len(before) != len(after) or len(before) != len(beats) or not beats:
        raise ValueError("Comparison samples must share the same beats")
    sheet([*before, *after], [f"V1 ACTION BEAT {b}" for b in beats]
          + [f"V2 GEOMETRIC BEAT {b}" for b in beats], output, columns=len(beats))


DETAILS = {
    "shoulders": (280, 360, 760, 570),
    "hips": (328, 490, 696, 660),
    "knees": (350, 590, 674, 725),
    "feet": (350, 700, 674, 790),
}


def detail_sheet(paths, beats, region, output):
    """Crop both rows with the same fixed projection rectangle."""
    if len(paths) != 2 * len(beats) or region not in DETAILS:
        raise ValueError("Invalid detail comparison")
    with tempfile.TemporaryDirectory() as directory:
        crops = []
        for index, path in enumerate(paths):
            target = Path(directory) / f"{index}.png"
            with Image.open(path) as image:
                if image.size != (1024, 1024):
                    raise ValueError("Detail crops require the fixed 1024 square scene")
                image.crop(DETAILS[region]).convert("RGB").save(target)
            crops.append(target)
        sheet(crops, [f"{row} {beat}" for row in ("V1", "V2") for beat in beats],
              output, columns=len(beats))


def annotated_view(path, records, output):
    """Draw measured values at source-projected pixel positions supplied by verification."""
    with Image.open(path) as source:
        image = source.convert("RGB")
    draw = ImageDraw.Draw(image)
    for record in records:
        point = tuple(record["pixel"])
        if len(point) != 2 or not all(0 <= p < size for p, size in zip(point, image.size)):
            raise ValueError("Annotation outside fixed view")
        x, y = point
        draw.ellipse((x-3, y-3, x+3, y+3), fill="red")
        draw.text((x+5, y), f"{record['constraint_id']}: {record['measured']} {record['value_unit']}",
                  fill="black", stroke_width=1, stroke_fill="white")
    image.save(output)


def project_annotations(records, camera):
    """Project independently measured world points into the fixed review camera."""
    from humanmotionlib.review_pack import project

    projected = []
    for record in records:
        point = record["world_point_m"]
        x, y = project(point, camera, 1024)
        projected.append(dict(record, pixel=[round(x), round(y)]))
    return projected


def validate_final_manifest(manifest):
    """Check complete media jobs and explicit evidence links for final review."""
    if manifest.get("scope") != "final":
        return
    required = {"a": 29, "a2": 29, "b": 21, "world": 11, "torso": 11,
                "v1-60": 5, "v1-45": 5, "v1-90": 5}
    characters = ("skeleton", "male", "female")
    views = ("front", "side")
    inventory = {(entry["fixture"], entry["character"], entry["view"], Fraction(entry["beat"]))
                 for entry in manifest["images"]}
    for fixture, count in required.items():
        for character in characters:
            for view in views:
                keys = [key for key in inventory if key[:3] == (fixture, character, view)]
                if len(keys) != count:
                    raise ValueError(f"Incomplete final images for {fixture}/{character}/{view}")
    jobs = manifest["media"]
    for character in characters:
        for view in views:
            group = [job for job in jobs if tuple(job["samples"][0][1:3]) == (character, view)]
            kinds = {job["kind"] for job in group}
            regions = {job.get("region") for job in group if job["kind"] == "detail"}
            if not {"comparison", "overlay", "gif", "detail", "annotated"} <= kinds:
                raise ValueError(f"Incomplete review jobs for {character}/{view}")
            if regions != set(DETAILS):
                raise ValueError(f"Missing fixed detail crops for {character}/{view}")
    if not manifest.get("identity") or not manifest.get("limitations"):
        raise ValueError("Final review needs identity and limitations")


def compile_final_manifest(workspace, cases, annotations, identity, limitations, observations):
    """Compile media jobs from public driver case records and independent annotations.

    Each case supplies a prepared_path and image records from the public driver.
    Baseline cases retain only count images. Annotation coordinates must be
    supplied by the independent verifier using the fixed camera projection.
    """
    root = Path(workspace).resolve()
    for evidence in identity.get("evidence", []):
        path = Path(evidence["path"]).resolve()
        if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest() != evidence["sha256"]:
            raise ValueError("Independent evidence identity mismatch")
    images, jobs, residuals = [], [], []
    lookup = {}
    for case, entry in cases.items():
        prepared = json.loads(Path(entry["prepared_path"]).read_text())
        samples = {sample["id"]: sample for sample in prepared["samples"]}
        for image in entry["images"]:
            sample = samples[image["sample"]]
            beat = sample["beat"]
            beat = (str(Fraction(beat["numerator"], beat["denominator"]))
                    if isinstance(beat, dict) else str(beat))
            if case.startswith("v1-") and Fraction(beat).denominator != 1:
                continue
            path = Path(image["path"]).resolve()
            if not path.is_relative_to(root):
                raise ValueError("Source image outside review workspace")
            key = [case, image["character"], image["view"], beat]
            lookup[tuple(key)] = key
            images.append(dict(zip(("fixture", "character", "view", "beat"), key),
                               path=str(path.relative_to(root)), sha256=image["sha256"]))
    if not observations:
        raise ValueError("Independent measured observations are required")
    for record in observations:
        if not record.get("source_id") or "beat" not in record:
            raise ValueError("Independent observations require source and beat attribution")
        residuals.append(dict(record, fixture=record["source_id"]))

    def sample(case, character, view, beat):
        return lookup[(case, character, view, str(Fraction(beat)))]

    for character in ("skeleton", "male", "female"):
        for view in ("front", "side"):
            prefix = f"{character}-{view}"
            counts = list(range(5))
            for baseline, trial in (("v1-60", "a"), ("v1-45", "b")):
                paired = [sample(case, character, view, beat)
                          for case in (baseline, trial) for beat in counts]
                jobs.append(dict(kind="comparison", path=f"{prefix}-{trial}-counts.png",
                                 samples=paired, beats=counts))
                for region in DETAILS:
                    jobs.append(dict(kind="detail", path=f"{prefix}-{trial}-{region}.png",
                                     samples=paired, beats=counts, region=region))
            for case in ("a", "b", "world", "torso"):
                beats = sorted((Fraction(key[3]) for key in lookup
                                if key[:3] == (case, character, view)))
                sequence = [sample(case, character, view, beat) for beat in beats]
                interval = Fraction(60, 48 if case == "a" else 60) * (beats[1] - beats[0])
                jobs.append(dict(kind="gif", path=f"{prefix}-{case}.gif",
                                 samples=sequence, interval=str(interval)))
                middle = len(beats) // 2
                for phase, positions in (("descent", (0, middle // 2, middle)),
                                         ("ascent", (middle, (middle + len(beats)-1)//2,
                                                     len(beats)-1))):
                    jobs.append(dict(kind="overlay", path=f"{prefix}-{case}-{phase}.png",
                                     samples=[sequence[i] for i in positions]))
    for annotation in annotations:
        key = annotation["sample"]
        measurements = annotation["measurements"]
        if "camera" in annotation:
            measurements = project_annotations(measurements, annotation["camera"])
        jobs.append(dict(kind="annotated", path=annotation["path"], samples=[key],
                         measurements=measurements))
    return {"scope": "final", "root": str(root), "identity": identity,
            "limitations": limitations, "images": images,
            "expected": [list(key) for key in lookup], "media": jobs,
            "residuals": residuals,
            "verdicts": {"technical": "pending", "numeric": "pending", "visual": "pending"}}


def checked_gif(paths, interval, output):
    if len(paths) < 2 or Fraction(interval) <= 0:
        raise ValueError("GIF requires a positive interval and a closed timeline")
    with Image.open(paths[0]) as first, Image.open(paths[-1]) as last:
        if first.size != last.size or first.convert("RGB").tobytes() != last.convert("RGB").tobytes():
            raise ValueError("GIF terminal image must match the loop start")
    report = gif(paths, Fraction(interval), output)
    if report["status"] != "pass":
        raise ValueError(f"GIF timing failed: {report}")
    return report


def assemble(manifest, output):
    """Build media only from an exact, hash-checked image inventory."""
    validate_final_manifest(manifest)
    output = Path(output).resolve()
    root = Path(manifest["root"]).resolve()
    if output.exists() or output.is_relative_to(root) or root.is_relative_to(output):
        raise ValueError("Review output must be fresh and disjoint from input")
    def key(values):
        return (*values[:3], Fraction(values[3]))
    images = checked_images(root, manifest["images"], map(key, manifest["expected"]))
    jobs = manifest["media"]
    for job in jobs:
        for sample in job["samples"]:
            if key(sample) not in images:
                raise ValueError(f"Missing media source {sample}")
        if len({tuple(sample[1:3]) for sample in job["samples"]}) != 1:
            raise ValueError("Media must use one character and fixed view")
        if job["kind"] == "comparison":
            midpoint = len(job["samples"]) // 2
            if (len(job["samples"]) != 2 * len(job["beats"])
                    or any(Fraction(sample[3]) != Fraction(beat)
                           for half in (job["samples"][:midpoint], job["samples"][midpoint:])
                           for sample, beat in zip(half, job["beats"]))):
                raise ValueError("Comparison beats do not match")
        if Path(job["path"]).name != job["path"]:
            raise ValueError("Media path must be a filename")
        if job["kind"] == "detail" and job.get("region") not in DETAILS:
            raise ValueError("Unknown fixed detail region")
    output.mkdir(parents=True)
    reports = []
    for job in jobs:
        paths = [images[key(sample)] for sample in job["samples"]]
        target = output / job["path"]
        if job["kind"] == "comparison":
            midpoint = len(paths) // 2
            comparison_sheet(paths[:midpoint], paths[midpoint:], job["beats"], target)
        elif job["kind"] == "overlay":
            transition_overlay(paths, target)
        elif job["kind"] == "gif":
            reports.append({"path": job["path"], **checked_gif(paths, job["interval"], target)})
        elif job["kind"] == "detail":
            detail_sheet(paths, job["beats"], job["region"], target)
        elif job["kind"] == "annotated":
            if len(paths) != 1:
                raise ValueError("Annotation requires one source view")
            annotated_view(paths[0], job["measurements"], target)
        else:
            raise ValueError("Unknown media kind")
    residual_table(manifest["residuals"], output / "residuals.csv")
    residual_table(worst_residuals(manifest["residuals"]), output / "worst-residuals.csv")
    (output / "timing.json").write_text(json.dumps(reports, indent=2))
    validate_links(output, [job["path"] for job in jobs]
                   + ["residuals.csv", "worst-residuals.csv", "timing.json"])
    if "identity" in manifest:
        report = {
            "identity": manifest["identity"],
            "verdicts": manifest.get("verdicts", {
                "technical": "pending", "numeric": "pending", "visual": "pending"}),
            "limitations": manifest.get("limitations", []),
            "sources": manifest["images"],
            "media": jobs,
            "links": [job["path"] for job in jobs]
                     + ["residuals.csv", "worst-residuals.csv", "timing.json"],
        }
        (output / "index.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        links = "\n".join(f'<li><a href="{escape(link, quote=True)}">{escape(link)}</a></li>'
                          for link in report["links"])
        (output / "index.html").write_text(
            '<!doctype html><meta charset="utf-8"><title>Posture review</title>'
            '<h1>Posture review</h1><p>See index.json for identities and verdicts.</p>'
            f"<ul>{links}</ul>", encoding="utf-8")


def validate_links(root, links):
    root = Path(root).resolve()
    for link in links:
        path = (root / link).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Invalid review link {link}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="JSON with root, images and expected keys")
    parser.add_argument("output", type=Path, help="Fresh review output directory")
    parser.add_argument("--compile", action="store_true",
                        help="Compile cases and independent annotations into the output manifest")
    args = parser.parse_args()
    if args.compile:
        evidence = json.loads(args.manifest.read_text())
        manifest = compile_final_manifest(evidence["workspace"], evidence["cases"],
                                          evidence["annotations"], evidence["identity"],
                                          evidence["limitations"], evidence["observations"])
        validate_final_manifest(manifest)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2)
        return
    manifest = json.loads(args.manifest.read_text())
    assemble(manifest, args.output)


if __name__ == "__main__":
    main()
