from __future__ import annotations

import math
from typing import Any

import bpy

from builders.chassis_and_conveyor import CONVEYOR_TOP_Z, CONVEYOR_X_START, CONVEYOR_Y_CENTER
from builders.materials import add_box, add_cylinder, assign_material, ensure_collection, link_obj

# Bin dock geometry shared 1:1 with frontend/src/lib/robotKinematics.ts
BIN_ROW_Y = -0.54
BIN_X_POSITIONS = [-0.52, -0.16, 0.20, 0.56, 0.92]
BIN_TOP_Z = 0.70
BIN_DROP_Z = 0.84


def _add_accessibility_shape_3d(
    shape: str,
    name: str,
    center: tuple[float, float, float],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    """
    Build a raised 3D geometric badge on the front face (-Y) of each smart bin
    matching waste_rules.json accessibility shapes (Rule 7 & Rule 11).
    """
    cx, cy, cz = center
    rot_front = (math.radians(90.0), 0.0, 0.0)
    if shape == "circle":
        return add_cylinder(
            name, (cx, cy, cz), radius=0.056, depth=0.012, mat=mat, col=col, vertices=28, rotation=rot_front, parent=parent
        )
    if shape == "triangle":
        return add_cylinder(
            name,
            (cx, cy, cz),
            radius=0.064,
            depth=0.012,
            mat=mat,
            col=col,
            vertices=3,
            rotation=(math.radians(90.0), 0.0, 0.0),
            parent=parent,
            smooth=False,
        )
    if shape == "square":
        return add_box(
            name, (cx, cy, cz), (0.098, 0.012, 0.098), mat, col, bevel=0.003, parent=parent
        )
    if shape == "hexagon":
        return add_cylinder(
            name,
            (cx, cy, cz),
            radius=0.060,
            depth=0.012,
            mat=mat,
            col=col,
            vertices=6,
            rotation=rot_front,
            parent=parent,
            smooth=False,
        )
    # diamond
    return add_box(
        name,
        (cx, cy, cz),
        (0.082, 0.012, 0.082),
        mat,
        col,
        bevel=0.003,
        rotation=(0.0, math.radians(45.0), 0.0),
        parent=parent,
    )


def build_smart_bins(
    categories: list[dict[str, Any]],
    mats: dict[str, bpy.types.Material],
) -> tuple[dict[str, bpy.types.Object], dict[str, tuple[float, float, float]]]:
    """
    Build the 5 SSOT smart waste bins along the ergonomic front sorting dock,
    each with color-coded shell, hinged lid (Lid_<id>), raised 3D accessibility
    symbol, and live LED fill bar (FillBar_<id>).
    """
    col = ensure_collection("Col_Smart_Bins")
    nodes: dict[str, bpy.types.Object] = {}
    bin_targets: dict[str, tuple[float, float, float]] = {}

    # Shared low-profile steel floor dock platform under the 5 bins
    add_box(
        "SmartBins_Floor_Dock",
        (0.20, BIN_ROW_Y, 0.02),
        (1.88, 0.40, 0.04),
        mats["chassis_slate"],
        col,
        bevel=0.005,
    )

    for idx, cat in enumerate(categories):
        cid = str(cat["id"])
        shape = str(cat["accessibility"]["shape"])
        bx = BIN_X_POSITIONS[idx]
        by = BIN_ROW_Y

        bin_mat = mats[f"bin_{cid}"]
        led_mat = mats[f"bin_led_{cid}"]
        glyph_mat = mats[f"bin_glyph_{cid}"]

        # Root container node
        bin_root = bpy.data.objects.new(f"Bin_{cid}", None)
        bin_root.location = (bx, by, 0.04)
        link_obj(bin_root, col)
        nodes[f"Bin_{cid}"] = bin_root

        # Main beveled industrial bin walls (hollow look via dark recessed rim top)
        add_box(
            f"BinBody_{cid}",
            (bx, by, 0.35),
            (0.31, 0.31, 0.62),
            mats["steel_dark"],
            col,
            bevel=0.012,
            parent=bin_root,
        )
        # Front high-contrast SSOT color panel
        add_box(
            f"BinFrontPanel_{cid}",
            (bx, by - 0.157, 0.36),
            (0.265, 0.012, 0.50),
            bin_mat,
            col,
            bevel=0.004,
            parent=bin_root,
        )
        # Top colored collar rim + dark hopper throat opening
        add_box(
            f"BinCollar_{cid}",
            (bx, by, 0.675),
            (0.325, 0.325, 0.045),
            bin_mat,
            col,
            bevel=0.006,
            parent=bin_root,
        )
        add_box(
            f"BinThroat_{cid}",
            (bx, by, 0.692),
            (0.24, 0.24, 0.025),
            mats["chassis_slate"],
            col,
            parent=bin_root,
        )

        # Raised 3D geometric accessibility badge on front panel (Rule 11)
        _add_accessibility_shape_3d(
            shape,
            f"BinGlyph_{cid}",
            (bx, by - 0.168, 0.44),
            glyph_mat,
            col,
            bin_root,
        )

        # Live LED Fill Level Bar (scaled along Z in WebGL from /api/analytics/bins)
        add_box(
            f"FillBarTrack_{cid}",
            (bx + 0.115, by - 0.165, 0.26),
            (0.022, 0.008, 0.22),
            mats["chassis_slate"],
            col,
            parent=bin_root,
        )
        fill_pivot = bpy.data.objects.new(f"FillBar_{cid}", None)
        fill_pivot.location = (bx + 0.115, by - 0.170, 0.155)
        link_obj(fill_pivot, col)
        fill_pivot.parent = bin_root
        fill_pivot.matrix_parent_inverse = bin_root.matrix_world.inverted()
        add_box(
            f"FillBarMesh_{cid}",
            (bx + 0.115, by - 0.170, 0.26),
            (0.014, 0.009, 0.21),
            led_mat,
            col,
            parent=fill_pivot,
        )
        nodes[f"FillBar_{cid}"] = fill_pivot

        # Hinged Motorized Top Lid (pivots along back edge +Y; negative X rotation opens up)
        lid_hinge = bpy.data.objects.new(f"Lid_{cid}", None)
        lid_hinge.location = (bx, by + 0.145, BIN_TOP_Z)
        link_obj(lid_hinge, col)
        lid_hinge.parent = bin_root
        lid_hinge.matrix_parent_inverse = bin_root.matrix_world.inverted()
        add_box(
            f"LidPanel_{cid}",
            (bx, by, BIN_TOP_Z + 0.014),
            (0.285, 0.285, 0.022),
            bin_mat,
            col,
            bevel=0.004,
            parent=lid_hinge,
        )
        add_cylinder(
            f"LidHingePin_{cid}",
            (bx, by + 0.145, BIN_TOP_Z + 0.006),
            radius=0.010,
            depth=0.26,
            mat=mats["aluminum"],
            col=col,
            vertices=12,
            rotation=(0.0, math.radians(90.0), 0.0),
            parent=lid_hinge,
        )
        nodes[f"Lid_{cid}"] = lid_hinge
        bin_targets[cid] = (bx, by, BIN_DROP_Z)

    return nodes, bin_targets


def build_waste_samples(
    mats: dict[str, bpy.types.Material],
) -> dict[str, bpy.types.Object]:
    """
    Build 5 distinct, recognizable waste item meshes (PET bottle, aluminum can,
    cardboard box, organic apple, non-recyclable pouch) positioned ready at the
    conveyor infeed / staging rack so both Blender animations and WebGL can move them.
    """
    col = ensure_collection("Col_Waste_Samples")
    samples: dict[str, bpy.types.Object] = {}
    base_z = CONVEYOR_TOP_Z + 0.055

    # 1. Plastic PET Bottle
    pet = bpy.data.objects.new("Waste_plastic_pet", None)
    pet.location = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, base_z)
    link_obj(pet, col)
    px, py, pz = pet.location
    add_cylinder("PET_Body", (px, py, pz - 0.005), 0.032, 0.11, mats["waste_pet"], col, vertices=20, parent=pet)
    add_cylinder("PET_Neck", (px, py, pz + 0.062), 0.015, 0.026, mats["waste_pet"], col, vertices=16, parent=pet)
    add_cylinder("PET_Cap", (px, py, pz + 0.078), 0.017, 0.014, mats["waste_pet_cap"], col, vertices=16, parent=pet)
    add_cylinder("PET_Label", (px, py, pz - 0.005), 0.0335, 0.042, mats["waste_pet_cap"], col, vertices=20, parent=pet)
    samples["Waste_plastic_pet"] = pet

    # 2. Aluminum Can
    can = bpy.data.objects.new("Waste_metal_cans", None)
    can.location = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, base_z)
    link_obj(can, col)
    add_cylinder("Can_Body", (px, py, pz), 0.031, 0.112, mats["waste_can"], col, vertices=24, parent=can)
    add_cylinder("Can_Band", (px, py, pz), 0.0318, 0.064, mats["waste_can_band"], col, vertices=24, parent=can)
    add_cylinder("Can_RimTop", (px, py, pz + 0.057), 0.028, 0.006, mats["aluminum"], col, vertices=24, parent=can)
    samples["Waste_metal_cans"] = can

    # 3. Corrugated Cardboard Box
    box = bpy.data.objects.new("Waste_paper_cardboard", None)
    box.location = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, base_z)
    link_obj(box, col)
    add_box("Cardboard_Main", (px, py, pz), (0.105, 0.088, 0.095), mats["waste_cardboard"], col, bevel=0.004, parent=box)
    add_box("Cardboard_Tape", (px, py, pz + 0.0485), (0.106, 0.024, 0.003), mats["aluminum"], col, parent=box)
    samples["Waste_paper_cardboard"] = box

    # 4. Organic Apple
    org = bpy.data.objects.new("Waste_organic", None)
    org.location = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, base_z)
    link_obj(org, col)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.042, location=(px, py, pz - 0.008))
    apple = bpy.context.active_object
    assert apple is not None
    apple.name = "Organic_Apple_Body"
    apple.scale = (1.0, 1.0, 0.92)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for poly in apple.data.polygons:
        poly.use_smooth = True
    assign_material(apple, mats["waste_apple"])
    link_obj(apple, col)
    apple.parent = org
    apple.matrix_parent_inverse = org.matrix_world.inverted()
    add_cylinder("Organic_Stem", (px, py, pz + 0.036), 0.004, 0.024, mats["waste_cardboard"], col, vertices=8, parent=org)
    add_box("Organic_Leaf", (px + 0.016, py, pz + 0.044), (0.028, 0.014, 0.004), mats["waste_leaf"], col, rotation=(0.2, -0.35, 0.2), parent=org)
    samples["Waste_organic"] = org

    # 5. Non-Recyclable Composite Pouch / Cup
    res = bpy.data.objects.new("Waste_non_recyclable", None)
    res.location = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, base_z)
    link_obj(res, col)
    add_box("Residual_Pouch", (px, py, pz - 0.005), (0.092, 0.044, 0.102), mats["waste_residual"], col, bevel=0.010, parent=res)
    add_box("Residual_Seal", (px, py, pz + 0.048), (0.094, 0.012, 0.012), mats["steel_dark"], col, parent=res)
    samples["Waste_non_recyclable"] = res

    return samples
