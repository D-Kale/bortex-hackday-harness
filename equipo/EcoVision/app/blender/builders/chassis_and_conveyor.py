from __future__ import annotations

import math

import bpy

from builders.materials import add_box, add_cylinder, ensure_collection, link_obj

# Shared dimensional constants (meters, Blender Z-up, floor at Z=0.0)
CONVEYOR_TOP_Z = 0.86
CONVEYOR_Y_CENTER = 0.0
CONVEYOR_WIDTH = 0.42
CONVEYOR_X_START = -1.16
CONVEYOR_X_END = 1.00
SCAN_ZONE_X = -0.68
PICK_ZONE_X = 0.20


def build_chassis_and_conveyor(
    mats: dict[str, bpy.types.Material],
) -> dict[str, bpy.types.Object]:
    """
    Build industrial aluminum chassis, leveling feet, polycarbonate safety guards,
    Edge AI IPC cabinet (E-Stop, 3-tier LED beacon, integrated Kiosk touchscreen),
    motorized belt conveyor with rollers/motor/infeed chute/optical gates, and
    multi-camera Edge AI vision gantry (overhead + 35-deg lateral cameras).
    """
    nodes: dict[str, bpy.types.Object] = {}
    col_chassis = ensure_collection("Col_Frame_Chassis")
    col_conveyor = ensure_collection("Col_Conveyor")
    col_gantry = ensure_collection("Col_Vision_Gantry")

    # 1. Structural Extruded Aluminum Frame & 6 Anti-Vibration Leveling Feet
    frame_legs_xy = [
        (-1.20, -0.26),
        (-1.20, 0.68),
        (0.15, -0.26),
        (0.15, 0.68),
        (1.06, -0.26),
        (1.06, 0.68),
    ]
    for idx, (lx, ly) in enumerate(frame_legs_xy):
        add_cylinder(
            f"Foot_Pad_{idx}",
            (lx, ly, 0.015),
            radius=0.042,
            depth=0.03,
            mat=mats["rubber_pad"],
            col=col_chassis,
            vertices=16,
        )
        add_cylinder(
            f"Foot_Stem_{idx}",
            (lx, ly, 0.045),
            radius=0.014,
            depth=0.04,
            mat=mats["aluminum"],
            col=col_chassis,
            vertices=12,
        )
        add_box(
            f"Frame_Post_{idx}",
            (lx, ly, 0.42),
            (0.055, 0.055, 0.72),
            mats["aluminum"],
            col_chassis,
            bevel=0.004,
        )

    # Longitudinal and cross structural beams (lower Z=0.22, upper Z=0.76)
    for z_beam, tag in [(0.22, "Lower"), (0.75, "Upper")]:
        add_box(
            f"Frame_Beam_Front_{tag}",
            (-0.07, -0.26, z_beam),
            (2.32, 0.055, 0.055),
            mats["aluminum"],
            col_chassis,
            bevel=0.004,
        )
        add_box(
            f"Frame_Beam_Back_{tag}",
            (-0.07, 0.68, z_beam),
            (2.32, 0.055, 0.055),
            mats["aluminum"],
            col_chassis,
            bevel=0.004,
        )
        for idx, cx in enumerate([-1.20, 0.15, 1.06]):
            add_box(
                f"Frame_Cross_{tag}_{idx}",
                (cx, 0.21, z_beam),
                (0.055, 0.94, 0.055),
                mats["aluminum"],
                col_chassis,
                bevel=0.004,
            )

    # Industrial Deck Plates & EcoVision Front Fascia
    add_box(
        "Chassis_Main_Deck",
        (-0.07, 0.21, 0.785),
        (2.28, 0.92, 0.024),
        mats["chassis_slate"],
        col_chassis,
        bevel=0.004,
    )
    add_box(
        "Chassis_Front_Fascia",
        (-0.07, -0.285, 0.48),
        (2.26, 0.018, 0.48),
        mats["eco_dark_green"],
        col_chassis,
        bevel=0.004,
    )
    add_box(
        "Chassis_Accent_Stripe",
        (-0.07, -0.296, 0.67),
        (2.22, 0.008, 0.032),
        mats["eco_emerald"],
        col_chassis,
    )
    # Protective smoked acrylic safety panels on back and right sides
    add_box(
        "Safety_Guard_Back",
        (-0.07, 0.69, 1.12),
        (2.22, 0.012, 0.62),
        mats["acrylic_guard"],
        col_chassis,
    )
    add_box(
        "Safety_Guard_Right",
        (1.07, 0.21, 1.12),
        (0.012, 0.90, 0.62),
        mats["acrylic_guard"],
        col_chassis,
    )

    # 2. Edge AI IPC Control Cabinet + E-Stop + 3-Tier Beacon + Integrated Kiosk Screen
    add_box(
        "IPC_Control_Cabinet",
        (-1.12, 0.44, 0.48),
        (0.42, 0.44, 0.86),
        mats["steel_dark"],
        col_chassis,
        bevel=0.008,
    )
    for vent_i in range(5):
        add_box(
            f"IPC_Vent_{vent_i}",
            (-1.335, 0.44, 0.24 + vent_i * 0.055),
            (0.012, 0.26, 0.018),
            mats["chassis_slate"],
            col_chassis,
        )
    # Emergency Stop button (yellow collar + red mushroom)
    add_box(
        "EStop_Housing",
        (-1.16, 0.28, 0.935),
        (0.09, 0.09, 0.05),
        mats["estop_yellow"],
        col_chassis,
        bevel=0.004,
    )
    add_cylinder(
        "EStop_Mushroom",
        (-1.16, 0.28, 0.98),
        radius=0.028,
        depth=0.035,
        mat=mats["estop_red"],
        col=col_chassis,
        vertices=20,
    )
    # 3-Tier Industrial Stack Light Beacon
    add_cylinder(
        "Beacon_Mast",
        (-1.24, 0.58, 1.12),
        radius=0.014,
        depth=0.42,
        mat=mats["aluminum"],
        col=col_chassis,
        vertices=16,
    )
    nodes["Beacon_Green"] = add_cylinder(
        "Beacon_Green",
        (-1.24, 0.58, 1.37),
        radius=0.032,
        depth=0.065,
        mat=mats["beacon_green"],
        col=col_chassis,
        vertices=20,
    )
    nodes["Beacon_Amber"] = add_cylinder(
        "Beacon_Amber",
        (-1.24, 0.58, 1.44),
        radius=0.032,
        depth=0.065,
        mat=mats["beacon_amber"],
        col=col_chassis,
        vertices=20,
    )
    nodes["Beacon_Red"] = add_cylinder(
        "Beacon_Red",
        (-1.24, 0.58, 1.51),
        radius=0.032,
        depth=0.065,
        mat=mats["beacon_red"],
        col=col_chassis,
        vertices=20,
    )
    # Integrated Kiosk Touchscreen on front-left arm facing operator (-Y)
    add_cylinder(
        "Kiosk_Arm_Post",
        (-1.12, -0.22, 1.12),
        radius=0.022,
        depth=0.68,
        mat=mats["steel_dark"],
        col=col_chassis,
        vertices=16,
    )
    add_box(
        "Kiosk_Bezel",
        (-1.12, -0.30, 1.48),
        (0.46, 0.04, 0.30),
        mats["chassis_slate"],
        col_chassis,
        bevel=0.006,
        rotation=(math.radians(-18.0), 0.0, 0.0),
    )
    add_box(
        "Kiosk_Display_Screen",
        (-1.12, -0.321, 1.474),
        (0.42, 0.008, 0.255),
        mats["kiosk_screen"],
        col_chassis,
        rotation=(math.radians(-18.0), 0.0, 0.0),
    )

    # 3. Motorized Conveyor Belt System
    belt_len = CONVEYOR_X_END - CONVEYOR_X_START
    belt_cx = (CONVEYOR_X_START + CONVEYOR_X_END) / 2.0

    # Side conveyor chassis rails & stainless object guide flanges
    for side_sign, side_name in [(-1.0, "Front"), (1.0, "Back")]:
        add_box(
            f"Conveyor_Rail_{side_name}",
            (belt_cx, side_sign * 0.235, 0.835),
            (belt_len + 0.06, 0.04, 0.095),
            mats["aluminum"],
            col_conveyor,
            bevel=0.004,
        )
        add_box(
            f"Conveyor_GuideLip_{side_name}",
            (belt_cx, side_sign * 0.215, 0.895),
            (belt_len - 0.04, 0.012, 0.045),
            mats["steel_dark"],
            col_conveyor,
            bevel=0.002,
        )

    # Main belt surface node (named cleanly for WebGL animation)
    belt_obj = add_box(
        "Conveyor_Belt",
        (belt_cx, CONVEYOR_Y_CENTER, CONVEYOR_TOP_Z - 0.018),
        (belt_len, CONVEYOR_WIDTH, 0.036),
        mats["rubber_belt"],
        col_conveyor,
        bevel=0.003,
    )
    nodes["Conveyor_Belt"] = belt_obj

    # Subtle textured cleat ribs along belt top for motion readability
    num_cleats = 16
    for i in range(num_cleats):
        cx = CONVEYOR_X_START + 0.08 + i * ((belt_len - 0.16) / (num_cleats - 1))
        add_box(
            f"Belt_Cleat_{i:02d}",
            (cx, CONVEYOR_Y_CENTER, CONVEYOR_TOP_Z + 0.002),
            (0.012, CONVEYOR_WIDTH - 0.03, 0.005),
            mats["steel_dark"],
            col_conveyor,
            parent=belt_obj,
        )

    # Drive & idler rollers + AC Gearmotor
    for rx, rname in [(CONVEYOR_X_START, "Idler"), (CONVEYOR_X_END, "Drive")]:
        add_cylinder(
            f"Conveyor_Roller_{rname}",
            (rx, CONVEYOR_Y_CENTER, 0.835),
            radius=0.044,
            depth=CONVEYOR_WIDTH + 0.05,
            mat=mats["aluminum"],
            col=col_conveyor,
            vertices=24,
            rotation=(math.radians(90.0), 0.0, 0.0),
        )
    add_box(
        "Conveyor_Gearbox",
        (CONVEYOR_X_END - 0.04, 0.30, 0.835),
        (0.11, 0.10, 0.11),
        mats["steel_dark"],
        col_conveyor,
        bevel=0.005,
    )
    add_cylinder(
        "Conveyor_Gearmotor",
        (CONVEYOR_X_END - 0.20, 0.31, 0.835),
        radius=0.062,
        depth=0.22,
        mat=mats["eco_dark_green"],
        col=col_conveyor,
        vertices=24,
        rotation=(0.0, math.radians(90.0), 0.0),
    )

    # Tapered Infeed Chute at conveyor entry
    add_box(
        "Infeed_Chute_Ramp",
        (CONVEYOR_X_START - 0.14, CONVEYOR_Y_CENTER, 0.935),
        (0.28, CONVEYOR_WIDTH + 0.02, 0.014),
        mats["aluminum"],
        col_conveyor,
        rotation=(0.0, math.radians(24.0), 0.0),
    )
    for side_sign, tag in [(-1.0, "L"), (1.0, "R")]:
        add_box(
            f"Infeed_Chute_Wall_{tag}",
            (CONVEYOR_X_START - 0.14, side_sign * 0.225, 0.98),
            (0.28, 0.014, 0.14),
            mats["eco_emerald"],
            col_conveyor,
            bevel=0.003,
        )

    # Photoelectric Optical Gate Sensors (entry & pick zone)
    for gx, gname in [(-0.96, "Entry"), (0.04, "Pick")]:
        for side_sign, side_tag in [(-1.0, "Tx"), (1.0, "Rx")]:
            add_box(
                f"Optical_Sensor_{gname}_{side_tag}",
                (gx, side_sign * 0.245, 0.94),
                (0.032, 0.028, 0.09),
                mats["steel_dark"],
                col_conveyor,
                bevel=0.003,
            )
            add_cylinder(
                f"Optical_Lens_{gname}_{side_tag}",
                (gx, side_sign * 0.228, 0.945),
                radius=0.008,
                depth=0.012,
                mat=mats["roi_glow"],
                col=col_conveyor,
                vertices=12,
                rotation=(math.radians(90.0), 0.0, 0.0),
            )

    # 4. Multi-Camera Edge AI Vision Gantry (Overhead + 35-deg Side Camera)
    for side_sign, tag in [(-1.0, "Front"), (1.0, "Back")]:
        add_box(
            f"Gantry_Pillar_{tag}",
            (SCAN_ZONE_X, side_sign * 0.28, 1.24),
            (0.055, 0.055, 0.86),
            mats["aluminum"],
            col_gantry,
            bevel=0.004,
        )
    add_box(
        "Gantry_Crossbeam",
        (SCAN_ZONE_X, CONVEYOR_Y_CENTER, 1.65),
        (0.11, 0.64, 0.065),
        mats["chassis_slate"],
        col_gantry,
        bevel=0.006,
    )
    add_box(
        "Gantry_Hood_Top",
        (SCAN_ZONE_X, CONVEYOR_Y_CENTER, 1.695),
        (0.18, 0.66, 0.032),
        mats["eco_emerald"],
        col_gantry,
        bevel=0.005,
    )
    # Diffused LED illumination bar
    nodes["Gantry_Scan_LED"] = add_box(
        "Gantry_Scan_LED",
        (SCAN_ZONE_X, CONVEYOR_Y_CENTER, 1.608),
        (0.065, 0.48, 0.018),
        mats["scan_led"],
        col_gantry,
    )

    # Camera 1: Overhead Industrial Camera (Cam-0)
    cam_over = add_box(
        "Camera_Overhead",
        (SCAN_ZONE_X, CONVEYOR_Y_CENTER, 1.545),
        (0.075, 0.075, 0.085),
        mats["steel_dark"],
        col_gantry,
        bevel=0.006,
    )
    add_cylinder(
        "Camera_Overhead_Lens",
        (SCAN_ZONE_X, CONVEYOR_Y_CENTER, 1.488),
        radius=0.024,
        depth=0.036,
        mat=mats["camera_lens"],
        col=col_gantry,
        vertices=20,
        parent=cam_over,
    )
    add_cylinder(
        "Camera_Overhead_Ring",
        (SCAN_ZONE_X, CONVEYOR_Y_CENTER, 1.474),
        radius=0.027,
        depth=0.008,
        mat=mats["roi_glow"],
        col=col_gantry,
        vertices=20,
        parent=cam_over,
    )
    nodes["Camera_Overhead"] = cam_over

    # Camera 2: Lateral 35-deg Multi-Angle Camera (Cam-1 / Mobile mount)
    cam_side = add_box(
        "Camera_SideAngle",
        (SCAN_ZONE_X, -0.34, 1.38),
        (0.070, 0.095, 0.065),
        mats["steel_dark"],
        col_gantry,
        bevel=0.005,
        rotation=(math.radians(-42.0), 0.0, 0.0),
    )
    add_cylinder(
        "Camera_SideAngle_Lens",
        (SCAN_ZONE_X, -0.30, 1.345),
        radius=0.020,
        depth=0.032,
        mat=mats["camera_lens"],
        col=col_gantry,
        vertices=18,
        rotation=(math.radians(48.0), 0.0, 0.0),
        parent=cam_side,
    )
    add_box(
        "Camera_SideAngle_Bracket",
        (SCAN_ZONE_X, -0.31, 1.42),
        (0.032, 0.075, 0.024),
        mats["aluminum"],
        col_gantry,
    )
    nodes["Camera_SideAngle"] = cam_side

    # Illuminated ROI Reticle Frame on Conveyor Surface
    roi_empty = bpy.data.objects.new("ROI_Frame_Glow", None)
    roi_empty.location = (SCAN_ZONE_X, CONVEYOR_Y_CENTER, CONVEYOR_TOP_Z + 0.004)
    link_obj(roi_empty, col_gantry)
    roi_w, roi_d, roi_t = 0.32, 0.30, 0.008
    add_box("ROI_Bar_N", (SCAN_ZONE_X, roi_d / 2, CONVEYOR_TOP_Z + 0.004), (roi_w, roi_t, 0.003), mats["roi_glow"], col_gantry, parent=roi_empty)
    add_box("ROI_Bar_S", (SCAN_ZONE_X, -roi_d / 2, CONVEYOR_TOP_Z + 0.004), (roi_w, roi_t, 0.003), mats["roi_glow"], col_gantry, parent=roi_empty)
    add_box("ROI_Bar_W", (SCAN_ZONE_X - roi_w / 2, 0.0, CONVEYOR_TOP_Z + 0.004), (roi_t, roi_d, 0.003), mats["roi_glow"], col_gantry, parent=roi_empty)
    add_box("ROI_Bar_E", (SCAN_ZONE_X + roi_w / 2, 0.0, CONVEYOR_TOP_Z + 0.004), (roi_t, roi_d, 0.003), mats["roi_glow"], col_gantry, parent=roi_empty)
    nodes["ROI_Frame_Glow"] = roi_empty

    return nodes
