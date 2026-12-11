from __future__ import annotations

import math

import bpy

from builders.materials import add_box, add_cylinder, ensure_collection, link_obj

# Kinematic constants shared 1:1 with frontend/src/lib/robotKinematics.ts
ROBOT_BASE_X = 0.20
ROBOT_BASE_Y = 0.44
ROBOT_BASE_Z = 0.785
J2_HEIGHT_OFFSET = 0.235  # World Z of J2 shoulder pivot = 1.02 m
LINK_L1 = 0.76            # Shoulder (J2) -> Elbow (J3)
LINK_L2 = 0.70            # Elbow (J3) -> Wrist pitch (J5)
LINK_L3 = 0.22            # Wrist pitch (J5) -> Gripper TCP tip


def solve_arm_ik(
    target_x: float,
    target_y: float,
    target_z: float,
) -> tuple[float, float, float, float]:
    """
    Exact analytical 2-link IK keeping the end-effector pointing straight down (-Z).
    Returns (j1_yaw, j2_shoulder, j3_elbow, j5_wrist) in radians (Blender Z-up convention).
    """
    dx = target_x - ROBOT_BASE_X
    dy = ROBOT_BASE_Y - target_y  # Positive forward toward -Y (conveyor & bins)
    j1_yaw = math.atan2(dx, max(1e-4, dy))

    r = math.hypot(dx, dy)
    wrist_z = target_z + LINK_L3
    dz = wrist_z - (ROBOT_BASE_Z + J2_HEIGHT_OFFSET)

    d = math.hypot(r, dz)
    max_reach = LINK_L1 + LINK_L2 - 0.015
    min_reach = abs(LINK_L1 - LINK_L2) + 0.05
    if d > max_reach:
        scale = max_reach / d
        r *= scale
        dz *= scale
        d = max_reach
    elif d < min_reach:
        d = min_reach

    cos_elbow = (d * d - LINK_L1 * LINK_L1 - LINK_L2 * LINK_L2) / (
        2.0 * LINK_L1 * LINK_L2
    )
    cos_elbow = max(-1.0, min(1.0, cos_elbow))
    # Elbow-up industrial sorting pose (positive j3 bends forearm downward/forward)
    j3_elbow = math.acos(cos_elbow)

    alpha = math.atan2(r, dz)
    beta = math.atan2(
        LINK_L2 * math.sin(j3_elbow),
        LINK_L1 + LINK_L2 * math.cos(j3_elbow),
    )
    j2_shoulder = alpha - beta
    # Keep gripper vertical pointing straight down (-Z): j2 + j3 + j5 = pi
    j5_wrist = math.pi - j2_shoulder - j3_elbow
    return (j1_yaw, j2_shoulder, j3_elbow, j5_wrist)


def _make_joint_empty(
    name: str,
    location: tuple[float, float, float],
    col: bpy.types.Collection,
    parent: bpy.types.Object | None = None,
) -> bpy.types.Object:
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = "ARROWS"
    empty.empty_display_size = 0.08
    empty.location = location
    link_obj(empty, col)
    if parent is not None:
        empty.parent = parent
        empty.matrix_parent_inverse = parent.matrix_world.inverted()
    return empty


def build_robot_arm(
    mats: dict[str, bpy.types.Material],
) -> dict[str, bpy.types.Object]:
    """
    Build a detailed 6-DOF articulated industrial sorting robot arm mounted on a
    bolted pedestal behind the conveyor, with clean pivot nodes J1..J6 and parallel
    pneumatic gripper fingers (Gripper_Finger_Left / Gripper_Finger_Right).
    """
    col = ensure_collection("Col_Robotic_Arm")
    nodes: dict[str, bpy.types.Object] = {}

    bx, by, bz = ROBOT_BASE_X, ROBOT_BASE_Y, ROBOT_BASE_Z

    # Bolted Steel Pedestal Base Plate
    add_cylinder(
        "Robot_Pedestal_Flange",
        (bx, by, bz + 0.025),
        radius=0.175,
        depth=0.05,
        mat=mats["steel_dark"],
        col=col,
        vertices=32,
    )
    for bolt_i in range(8):
        ang = (2.0 * math.pi * bolt_i) / 8.0
        add_cylinder(
            f"Pedestal_Bolt_{bolt_i}",
            (bx + 0.145 * math.cos(ang), by + 0.145 * math.sin(ang), bz + 0.056),
            radius=0.009,
            depth=0.016,
            mat=mats["aluminum"],
            col=col,
            vertices=6,
        )
    add_cylinder(
        "Robot_Pedestal_Body",
        (bx, by, bz + 0.095),
        radius=0.135,
        depth=0.09,
        mat=mats["robot_joint"],
        col=col,
        vertices=32,
    )

    # --- J1: Base Yaw (rotates around local Z) ---
    j1 = _make_joint_empty("J1_Base_Yaw", (bx, by, bz + 0.14), col)
    nodes["J1_Base_Yaw"] = j1
    add_cylinder(
        "J1_Turret_Base",
        (bx, by, bz + 0.185),
        radius=0.125,
        depth=0.095,
        mat=mats["robot_white"],
        col=col,
        vertices=32,
        parent=j1,
    )
    add_cylinder(
        "J1_Accent_Ring",
        (bx, by, bz + 0.148),
        radius=0.130,
        depth=0.018,
        mat=mats["robot_accent"],
        col=col,
        vertices=32,
        parent=j1,
    )
    # Dual shoulder yoke cheeks
    for sx, tag in [(-0.088, "L"), (0.088, "R")]:
        add_box(
            f"J1_Yoke_Cheek_{tag}",
            (bx + sx, by, bz + 0.245),
            (0.042, 0.14, 0.14),
            mats["robot_white"],
            col,
            bevel=0.008,
            parent=j1,
        )

    # --- J2: Shoulder Pitch (rotates around local X; +angle pitches toward -Y) ---
    j2_z = bz + J2_HEIGHT_OFFSET  # 1.02 m
    j2 = _make_joint_empty("J2_Shoulder_Pitch", (bx, by, j2_z), col, parent=j1)
    nodes["J2_Shoulder_Pitch"] = j2
    add_cylinder(
        "J2_Harmonic_Drum",
        (bx, by, j2_z),
        radius=0.082,
        depth=0.24,
        mat=mats["robot_joint"],
        col=col,
        vertices=28,
        rotation=(0.0, math.radians(90.0), 0.0),
        parent=j2,
    )
    add_cylinder(
        "J2_EndCap_Green",
        (bx + 0.125, by, j2_z),
        radius=0.062,
        depth=0.018,
        mat=mats["robot_accent"],
        col=col,
        vertices=24,
        rotation=(0.0, math.radians(90.0), 0.0),
        parent=j2,
    )
    # Upper arm structural twin-ribbed link (length LINK_L1 = 0.76 m along +Z)
    add_box(
        "UpperArm_MainBeam",
        (bx, by, j2_z + LINK_L1 * 0.5),
        (0.11, 0.12, LINK_L1 - 0.06),
        mats["robot_white"],
        col,
        bevel=0.012,
        parent=j2,
    )
    add_box(
        "UpperArm_Accent_Inlay",
        (bx + 0.058, by, j2_z + LINK_L1 * 0.5),
        (0.010, 0.048, LINK_L1 * 0.65),
        mats["robot_accent"],
        col,
        parent=j2,
    )
    # Decorative counterbalance pneumatic cylinder
    add_cylinder(
        "UpperArm_Balancer_Cyl",
        (bx, by + 0.095, j2_z + 0.24),
        radius=0.026,
        depth=0.32,
        mat=mats["steel_dark"],
        col=col,
        vertices=18,
        parent=j2,
    )

    # --- J3: Elbow Pitch (rotates around local X) ---
    j3_z = j2_z + LINK_L1  # 1.78 m in zero pose
    j3 = _make_joint_empty("J3_Elbow_Pitch", (bx, by, j3_z), col, parent=j2)
    nodes["J3_Elbow_Pitch"] = j3
    add_cylinder(
        "J3_Elbow_Drum",
        (bx, by, j3_z),
        radius=0.072,
        depth=0.20,
        mat=mats["robot_joint"],
        col=col,
        vertices=24,
        rotation=(0.0, math.radians(90.0), 0.0),
        parent=j3,
    )
    add_box(
        "J3_Servo_Housing",
        (bx, by + 0.055, j3_z + 0.065),
        (0.095, 0.12, 0.13),
        mats["robot_white"],
        col,
        bevel=0.010,
        parent=j3,
    )

    # --- J4: Forearm Roll (inline along +Z, mechanically continuous from J3 elbow housing) ---
    j4_z = j3_z + 0.11
    j4 = _make_joint_empty("J4_Forearm_Roll", (bx, by, j4_z), col, parent=j3)
    nodes["J4_Forearm_Roll"] = j4
    add_cylinder(
        "J4_Transition_Collar",
        (bx, by, j3_z + 0.11),
        radius=0.056,
        depth=0.055,
        mat=mats["robot_joint"],
        col=col,
        vertices=24,
        parent=j4,
    )
    forearm_len = LINK_L2 - 0.09  # spans seamlessly from J3 housing to J5 wrist drum
    add_cylinder(
        "Forearm_Tube",
        (bx, by, j3_z + 0.09 + forearm_len * 0.5),
        radius=0.046,
        depth=forearm_len,
        mat=mats["robot_white"],
        col=col,
        vertices=24,
        parent=j4,
    )
    for clamp_t in [0.22, 0.44]:
        add_cylinder(
            f"Forearm_CableClamp_{int(clamp_t * 100)}",
            (bx, by, j3_z + clamp_t),
            radius=0.052,
            depth=0.022,
            mat=mats["robot_joint"],
            col=col,
            vertices=20,
            parent=j4,
        )

    # --- J5: Wrist Pitch (rotates around local X) ---
    j5_z = j3_z + LINK_L2  # 2.48 m in zero pose
    j5 = _make_joint_empty("J5_Wrist_Pitch", (bx, by, j5_z), col, parent=j4)
    nodes["J5_Wrist_Pitch"] = j5
    add_cylinder(
        "J5_Wrist_Drum",
        (bx, by, j5_z),
        radius=0.044,
        depth=0.115,
        mat=mats["robot_joint"],
        col=col,
        vertices=20,
        rotation=(0.0, math.radians(90.0), 0.0),
        parent=j5,
    )
    add_cylinder(
        "J5_Wrist_Neck",
        (bx, by, j5_z + 0.045),
        radius=0.036,
        depth=0.07,
        mat=mats["robot_white"],
        col=col,
        vertices=20,
        parent=j5,
    )

    # --- J6: Wrist Roll + End-Effector (Parallel Pneumatic Gripper + Vacuum Cup) ---
    j6_z = j5_z + 0.085
    j6 = _make_joint_empty("J6_Wrist_Roll", (bx, by, j6_z), col, parent=j5)
    nodes["J6_Wrist_Roll"] = j6
    add_cylinder(
        "J6_ISO_Flange",
        (bx, by, j6_z + 0.012),
        radius=0.042,
        depth=0.024,
        mat=mats["aluminum"],
        col=col,
        vertices=24,
        parent=j6,
    )
    add_box(
        "Gripper_Actuator_Body",
        (bx, by, j6_z + 0.046),
        (0.16, 0.068, 0.046),
        mats["steel_dark"],
        col,
        bevel=0.005,
        parent=j6,
    )
    # Central auxiliary vacuum suction cup
    add_cylinder(
        "Gripper_Suction_Stem",
        (bx, by, j6_z + 0.088),
        radius=0.012,
        depth=0.04,
        mat=mats["aluminum"],
        col=col,
        vertices=14,
        parent=j6,
    )
    add_cylinder(
        "Gripper_Suction_Cup",
        (bx, by, j6_z + 0.112),
        radius=0.024,
        depth=0.016,
        mat=mats["robot_accent"],
        col=col,
        vertices=18,
        parent=j6,
    )

    # Movable Left & Right Gripper Fingers (translate along local X in ±[0.030..0.068])
    finger_l = _make_joint_empty("Gripper_Finger_Left", (bx - 0.055, by, j6_z + 0.070), col, parent=j6)
    add_box(
        "Gripper_Jaw_Left",
        (bx - 0.055, by, j6_z + 0.115),
        (0.018, 0.036, 0.095),
        mats["aluminum"],
        col,
        bevel=0.003,
        parent=finger_l,
    )
    add_box(
        "Gripper_Pad_Left",
        (bx - 0.044, by, j6_z + 0.132),
        (0.008, 0.032, 0.058),
        mats["rubber_pad"],
        col,
        parent=finger_l,
    )
    nodes["Gripper_Finger_Left"] = finger_l

    finger_r = _make_joint_empty("Gripper_Finger_Right", (bx + 0.055, by, j6_z + 0.070), col, parent=j6)
    add_box(
        "Gripper_Jaw_Right",
        (bx + 0.055, by, j6_z + 0.115),
        (0.018, 0.036, 0.095),
        mats["aluminum"],
        col,
        bevel=0.003,
        parent=finger_r,
    )
    add_box(
        "Gripper_Pad_Right",
        (bx + 0.044, by, j6_z + 0.132),
        (0.008, 0.032, 0.058),
        mats["rubber_pad"],
        col,
        parent=finger_r,
    )
    nodes["Gripper_Finger_Right"] = finger_r

    return nodes
