from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

from builders.chassis_and_conveyor import (
    CONVEYOR_TOP_Z,
    CONVEYOR_X_START,
    CONVEYOR_Y_CENTER,
    PICK_ZONE_X,
    SCAN_ZONE_X,
)
from builders.materials import assign_material, ensure_collection, hex_to_linear_rgba, link_obj
from builders.robot_arm import ROBOT_BASE_X, solve_arm_ik


def _aim_object_at(obj: bpy.types.Object, target: tuple[float, float, float]) -> None:
    direction = Vector(target) - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def setup_studio_lighting_and_floor(
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Object:
    """Create studio floor, world environment, 3-point lighting, and presentation camera."""
    col = ensure_collection("Col_Studio_Render")

    # Studio backdrop floor (excluded from GLB export)
    bpy.ops.mesh.primitive_plane_add(size=14.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    assert floor is not None
    floor.name = "Studio_Floor"
    assign_material(floor, mats["floor_studio"])
    link_obj(floor, col)

    # Dark executive world ambient
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("EcoVision_Studio_World")
        bpy.context.scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg is not None:
        bg.inputs[0].default_value = hex_to_linear_rgba("#0B141A", 1.0)
        bg.inputs[1].default_value = 0.65

    # 3-Point Studio Area Lights
    light_specs = [
        ("Studio_Key_Light", (2.6, -3.2, 3.6), (0.0, 0.0, 0.9), 420.0, 2.4, (1.0, 0.98, 0.95)),
        ("Studio_Fill_Light", (-3.0, -2.4, 2.5), (0.0, 0.0, 0.9), 180.0, 3.0, (0.82, 0.96, 1.0)),
        ("Studio_Rim_Light", (0.2, 3.2, 2.8), (0.15, 0.0, 1.0), 260.0, 2.6, (0.72, 1.0, 0.88)),
    ]
    for name, loc, tgt, energy, size, color in light_specs:
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = loc
        _aim_object_at(lobj, tgt)
        link_obj(lobj, col)

    # Presentation Camera
    cdata = bpy.data.cameras.new(name="Studio_Camera")
    cdata.lens = 38.0
    cobj = bpy.data.objects.new(name="Studio_Camera", object_data=cdata)
    cobj.location = (2.25, -2.95, 2.15)
    _aim_object_at(cobj, (0.05, -0.05, 0.82))
    link_obj(cobj, col)
    bpy.context.scene.camera = cobj
    return cobj


def _keyframe_arm_pose(
    nodes: dict[str, bpy.types.Object],
    frame: int,
    angles: tuple[float, float, float, float],
    gripper_open: float,
) -> None:
    """Insert clean Euler keyframes for J1..J6 and parallel gripper fingers."""
    j1_yaw, j2_sh, j3_el, j5_wr = angles
    nodes["J1_Base_Yaw"].rotation_euler = (0.0, 0.0, j1_yaw)
    nodes["J2_Shoulder_Pitch"].rotation_euler = (j2_sh, 0.0, 0.0)
    nodes["J3_Elbow_Pitch"].rotation_euler = (j3_el, 0.0, 0.0)
    nodes["J4_Forearm_Roll"].rotation_euler = (0.0, 0.0, 0.0)
    nodes["J5_Wrist_Pitch"].rotation_euler = (j5_wr, 0.0, 0.0)
    nodes["J6_Wrist_Roll"].rotation_euler = (0.0, 0.0, 0.0)

    for key in ("J1_Base_Yaw", "J2_Shoulder_Pitch", "J3_Elbow_Pitch", "J4_Forearm_Roll", "J5_Wrist_Pitch", "J6_Wrist_Roll"):
        nodes[key].keyframe_insert(data_path="rotation_euler", frame=frame)

    offset = 0.044 + 0.030 * max(0.0, min(1.0, gripper_open))
    nodes["Gripper_Finger_Left"].location.x = ROBOT_BASE_X - offset
    nodes["Gripper_Finger_Right"].location.x = ROBOT_BASE_X + offset
    nodes["Gripper_Finger_Left"].keyframe_insert(data_path="location", index=0, frame=frame)
    nodes["Gripper_Finger_Right"].keyframe_insert(data_path="location", index=0, frame=frame)


def build_five_category_animations(
    categories: list[dict[str, Any]],
    nodes: dict[str, bpy.types.Object],
    bin_targets: dict[str, tuple[float, float, float]],
    waste_samples: dict[str, bpy.types.Object],
) -> None:
    """
    Create a continuous 300-frame animation (60 frames per SSOT waste category)
    inside the .blend file showcasing all 5 full sorting cycles:
      convey -> scan under gantry -> pick -> move to target SSOT bin -> open lid -> drop -> return.
    """
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 60 * len(categories)

    base_z = CONVEYOR_TOP_Z + 0.055
    home_pose = solve_arm_ik(PICK_ZONE_X, 0.08, 1.24)
    pre_pick_pose = solve_arm_ik(PICK_ZONE_X, CONVEYOR_Y_CENTER, 1.12)
    pick_pose = solve_arm_ik(PICK_ZONE_X, CONVEYOR_Y_CENTER, base_z + 0.02)

    # Park all waste samples below deck initially, revealing each during its cycle
    parked_pos = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, -0.40)

    for idx, cat in enumerate(categories):
        cid = str(cat["id"])
        f0 = idx * 60 + 1
        bx, by, bz = bin_targets[cid]
        bin_hover = solve_arm_ik(bx, by, bz + 0.22)
        bin_drop = solve_arm_ik(bx, by, bz + 0.04)

        lid = nodes[f"Lid_{cid}"]
        sample = waste_samples[f"Waste_{cid}"]

        # Hide sample outside its active 60-frame window
        if f0 > 1:
            sample.location = parked_pos
            sample.keyframe_insert(data_path="location", frame=f0 - 1)

        # Frame f0: Item enters conveyor, arm at home, lid closed
        _keyframe_arm_pose(nodes, f0, home_pose, gripper_open=1.0)
        lid.rotation_euler = (0.0, 0.0, 0.0)
        lid.keyframe_insert(data_path="rotation_euler", frame=f0)
        sample.location = (CONVEYOR_X_START + 0.14, CONVEYOR_Y_CENTER, base_z)
        sample.keyframe_insert(data_path="location", frame=f0)

        # Frame f0+12: Item arrives under Multi-Camera Vision Gantry (Scan Zone)
        _keyframe_arm_pose(nodes, f0 + 12, pre_pick_pose, gripper_open=1.0)
        sample.location = (SCAN_ZONE_X, CONVEYOR_Y_CENTER, base_z)
        sample.keyframe_insert(data_path="location", frame=f0 + 12)

        # Frame f0+20: Item advances to Pick Zone, arm descends open
        _keyframe_arm_pose(nodes, f0 + 20, pick_pose, gripper_open=1.0)
        sample.location = (PICK_ZONE_X, CONVEYOR_Y_CENTER, base_z)
        sample.keyframe_insert(data_path="location", frame=f0 + 20)

        # Frame f0+25: Gripper closes firmly on waste item
        _keyframe_arm_pose(nodes, f0 + 25, pick_pose, gripper_open=0.15)
        sample.location = (PICK_ZONE_X, CONVEYOR_Y_CENTER, base_z)
        sample.keyframe_insert(data_path="location", frame=f0 + 25)

        # Frame f0+32: Arm lifts item cleanly off belt
        _keyframe_arm_pose(nodes, f0 + 32, pre_pick_pose, gripper_open=0.15)
        sample.location = (PICK_ZONE_X, CONVEYOR_Y_CENTER, 1.12)
        sample.keyframe_insert(data_path="location", frame=f0 + 32)
        lid.rotation_euler = (0.0, 0.0, 0.0)
        lid.keyframe_insert(data_path="rotation_euler", frame=f0 + 30)

        # Frame f0+42: Arm swings above target SSOT bin & lid opens smoothly
        _keyframe_arm_pose(nodes, f0 + 42, bin_hover, gripper_open=0.15)
        sample.location = (bx, by, bz + 0.22)
        sample.keyframe_insert(data_path="location", frame=f0 + 42)
        lid.rotation_euler = (math.radians(-82.0), 0.0, 0.0)
        lid.keyframe_insert(data_path="rotation_euler", frame=f0 + 40)

        # Frame f0+48: Arm lowers to drop throat & opens gripper
        _keyframe_arm_pose(nodes, f0 + 48, bin_drop, gripper_open=1.0)
        sample.location = (bx, by, bz + 0.02)
        sample.keyframe_insert(data_path="location", frame=f0 + 48)

        # Frame f0+54: Waste drops inside bin, arm retreats up, lid stays open then closes
        _keyframe_arm_pose(nodes, f0 + 54, bin_hover, gripper_open=1.0)
        sample.location = (bx, by, 0.36)
        sample.keyframe_insert(data_path="location", frame=f0 + 54)
        lid.rotation_euler = (math.radians(-82.0), 0.0, 0.0)
        lid.keyframe_insert(data_path="rotation_euler", frame=f0 + 53)

        # Frame f0+59: Return home, lid closed, park sample cleanly
        _keyframe_arm_pose(nodes, f0 + 59, home_pose, gripper_open=1.0)
        lid.rotation_euler = (0.0, 0.0, 0.0)
        lid.keyframe_insert(data_path="rotation_euler", frame=f0 + 59)
        sample.location = parked_pos
        sample.keyframe_insert(data_path="location", frame=f0 + 59)

    scene.frame_set(43)


def render_studio_views(
    camera_obj: bpy.types.Object,
    renders_dir: Path,
) -> list[Path]:
    """Render 3 high-clarity EEVEE studio PNG views for documentation & Hackday deck."""
    renders_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    available_engines = {
        item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items
    }
    scene.render.engine = (
        "BLENDER_EEVEE" if "BLENDER_EEVEE" in available_engines else "BLENDER_EEVEE_NEXT"
    )
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 32

    # Hero frame mid-sort (frame 43: PET bottle held right above open Blue PET bin)
    scene.frame_set(43)

    views = [
        ("vista_isometrica.png", (2.60, -3.10, 2.25), (0.02, -0.05, 0.82), 34.0),
        ("vista_frontal.png", (0.05, -3.75, 1.48), (0.05, -0.08, 0.82), 34.0),
        ("vista_brazo_detalle.png", (1.35, -1.78, 1.72), (-0.05, 0.06, 1.05), 38.0),
    ]
    outputs: list[Path] = []
    for filename, cam_loc, target, lens in views:
        camera_obj.location = cam_loc
        camera_obj.data.lens = lens
        _aim_object_at(camera_obj, target)
        out_path = renders_dir / filename
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        outputs.append(out_path)
    return outputs
