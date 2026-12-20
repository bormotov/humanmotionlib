# SPDX-License-Identifier: Apache-2.0
"""Private Blender entry point for the selected posture preview."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True


def load_package(directory):
    """Load precisely the package selected by the host without extending sys.path."""
    directory = Path(directory).resolve()
    if "humanmotionlib" in sys.modules:
        raise ValueError("HML package already loaded before preview binding")
    spec = importlib.util.spec_from_file_location(
        "humanmotionlib", directory / "__init__.py",
        submodule_search_locations=[str(directory)])
    if spec is None or spec.loader is None:
        raise ValueError("candidate package cannot be loaded")
    package = importlib.util.module_from_spec(spec)
    sys.modules["humanmotionlib"] = package
    spec.loader.exec_module(package)


def preview_helpers():
    path = Path(__file__).with_name("posture_preview.py")
    spec = importlib.util.spec_from_file_location("posture_preview_transport", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def phase(name, **details):
    print("HML_PHASE " + json.dumps({"phase": name, **details}, sort_keys=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "workspace", "package"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    load_package(args.package)
    helpers = preview_helpers()
    from humanmotionlib.blender_backend import SkeletonBackend
    from humanmotionlib.prepared import write_json
    from humanmotionlib.runtime import validate_run_root, resolve_workspace_path

    output = validate_run_root(args.output, args.workspace)
    source = resolve_workspace_path(args.input, args.workspace)
    source_root = validate_run_root(source.parent, args.workspace)
    if output == source_root or output.is_relative_to(source_root) or source_root.is_relative_to(output):
        raise ValueError("preview runs must be disjoint")
    if output.exists() and any(entry.name != "processes" for entry in output.iterdir()):
        raise ValueError("preview output is occupied")
    phase("script_started")
    payload = json.loads(source.read_text())
    scene, request = helpers.verify_transport(payload, args.expected_sha256, blender=True)
    phase("input_loaded", preview_sha256=args.expected_sha256)
    backend = SkeletonBackend(scene, characters=helpers.CHARACTERS, character_request=request)
    images = []
    for sample in scene["samples"]:
        backend.apply_sample(sample)
        for character in helpers.CHARACTERS:
            views = backend.render(sample, output / "frames", character)
            if set(views) != set(helpers.VIEWS):
                raise ValueError("unexpected preview views")
            for view in helpers.VIEWS:
                relative = Path("frames") / views[view]
                images.append({"sample_id": sample["id"], "beat": sample["beat"],
                               "character": character, "view": view, "path": str(relative),
                               "sha256": hashlib.sha256((output / relative).read_bytes()).hexdigest()})
    if len(images) != 204:
        raise ValueError("unexpected preview image count")
    write_json(output / "preview-manifest.json", {
        "format": "hml-posture-preview-images/v1", "preview_sha256": args.expected_sha256,
        "image_count": len(images), "images": images, "metadata": backend.metadata()})
    phase("script_complete", preview_sha256=args.expected_sha256, image_count=len(images))


if __name__ == "__main__":
    main()
