"""
EcoVision SortStation — Parametric Blender 5.2 Robotic Sorting Machine Builder.

Usage:
  blender --background --python blender/ecovision_robot_builder.py -- \
    --rules backend/config/waste_rules.json \
    --out-blend blender/output/ecovision_sorting_machine.blend \
    --out-glb frontend/public/models/ecovision_sorting_machine.glb \
    --renders-dir blender/renders
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

BLENDER_DIR = Path(__file__).resolve().parent
if str(BLENDER_DIR) not in sys.path:
    sys.path.insert(0, str(BLENDER_DIR))

from builders.animations_and_studio import (  # noqa: E402
    build_five_category_animations,
    render_studio_views,
    setup_studio_lighting_and_floor,
)
from builders.chassis_and_conveyor import build_chassis_and_conveyor  # noqa: E402
from builders.materials import build_material_library, load_ssot_categories  # noqa: E402
from builders.robot_arm import build_robot_arm  # noqa: E402
from builders.smart_bins_and_waste import (  # noqa: E402
    build_smart_bins,
    build_waste_samples,
)


def _clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    repo_root = BLENDER_DIR.parent
    parser = argparse.ArgumentParser(
        description="Build EcoVision 6-DOF robotic sorting machine in Blender 5.2"
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=repo_root / "backend" / "config" / "waste_rules.json",
    )
    parser.add_argument(
        "--out-blend",
        type=Path,
        default=BLENDER_DIR / "output" / "ecovision_sorting_machine.blend",
    )
    parser.add_argument(
        "--out-glb",
        type=Path,
        default=repo_root
        / "frontend"
        / "public"
        / "models"
        / "ecovision_sorting_machine.glb",
    )
    parser.add_argument(
        "--renders-dir",
        type=Path,
        default=BLENDER_DIR / "renders",
    )
    parser.add_argument(
        "--skip-renders",
        action="store_true",
        help="Skip studio PNG rendering (faster rebuild for GLB only)",
    )
    return parser.parse_args(argv)


def main() -> None:
    args = _parse_args()
    _clear_scene()

    categories = load_ssot_categories(args.rules)
    mats = build_material_library(categories)

    nodes: dict[str, bpy.types.Object] = {}
    nodes.update(build_chassis_and_conveyor(mats))
    nodes.update(build_robot_arm(mats))
    bin_nodes, bin_targets = build_smart_bins(categories, mats)
    nodes.update(bin_nodes)
    waste_samples = build_waste_samples(mats)
    nodes.update(waste_samples)

    bpy.context.view_layer.update()

    # Step 1: Export clean, exact-zero-pose GLB for Three.js Digital Twin
    # (no studio floor/lights/cameras baked into the web asset).
    args.out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(args.out_glb),
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_animations=False,
        export_cameras=False,
        export_lights=False,
        export_apply=False,
    )
    glb_kb = args.out_glb.stat().st_size / 1024.0
    print(f"[EcoVision Blender] Exported GLB: {args.out_glb} ({glb_kb:.1f} KB)")

    # Step 2: Add studio lighting/floor/camera + 5-category animations & save .blend
    camera_obj = setup_studio_lighting_and_floor(mats)
    build_five_category_animations(categories, nodes, bin_targets, waste_samples)

    args.out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out_blend))
    blend_kb = args.out_blend.stat().st_size / 1024.0
    print(f"[EcoVision Blender] Saved BLEND: {args.out_blend} ({blend_kb:.1f} KB)")

    # Step 3: Render 3 studio PNG views
    if not args.skip_renders:
        rendered = render_studio_views(camera_obj, args.renders_dir)
        for img in rendered:
            print(
                f"[EcoVision Blender] Rendered PNG: {img} ({img.stat().st_size / 1024.0:.1f} KB)"
            )


if __name__ == "__main__":
    main()
