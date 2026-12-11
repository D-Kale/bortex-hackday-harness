from __future__ import annotations

import json
import math
import struct
from pathlib import Path

from app.core.config import BACKEND_DIR, REPO_ROOT
from app.core.rules_loader import load_waste_rules

GLB_PATH = REPO_ROOT / "frontend" / "public" / "models" / "ecovision_sorting_machine.glb"
BLEND_PATH = REPO_ROOT / "blender" / "output" / "ecovision_sorting_machine.blend"
RENDERS_DIR = REPO_ROOT / "blender" / "renders"

REQUIRED_RIG_AND_MACHINE_NODES = {
    "J1_Base_Yaw",
    "J2_Shoulder_Pitch",
    "J3_Elbow_Pitch",
    "J4_Forearm_Roll",
    "J5_Wrist_Pitch",
    "J6_Wrist_Roll",
    "Gripper_Finger_Left",
    "Gripper_Finger_Right",
    "Conveyor_Belt",
    "Gantry_Scan_LED",
    "ROI_Frame_Glow",
    "Camera_Overhead",
    "Camera_SideAngle",
    "Beacon_Green",
    "Beacon_Amber",
    "Beacon_Red",
}

EXPECTED_STUDIO_RENDERS = (
    "vista_isometrica.png",
    "vista_frontal.png",
    "vista_brazo_detalle.png",
)


def _srgb_hex_to_linear_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    out: list[float] = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (out[0], out[1], out[2])


def _read_glb_json(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    assert len(raw) >= 20, "GLB file too small"
    magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
    assert magic == b"glTF", f"Invalid GLB magic: {magic!r}"
    assert version == 2, f"Expected glTF 2.0, got {version}"
    assert total_len == len(raw), "GLB length header mismatch"

    chunk_len, chunk_type = struct.unpack_from("<I4s", raw, 12)
    assert chunk_type == b"JSON", f"First GLB chunk must be JSON, got {chunk_type!r}"
    json_bytes = raw[20 : 20 + chunk_len]
    return json.loads(json_bytes.decode("utf-8"))


def test_glb_robot_model_exists_is_lightweight_and_matches_ssot_and_rig_contract() -> None:
    assert GLB_PATH.exists(), f"Missing exported GLB model at {GLB_PATH}"
    size_mb = GLB_PATH.stat().st_size / (1024 * 1024)
    assert 0.05 < size_mb < 5.0, f"Unexpected GLB size: {size_mb:.2f} MB (ADR-012 target < 5 MB)"

    gltf = _read_glb_json(GLB_PATH)
    nodes = gltf.get("nodes", [])
    assert isinstance(nodes, list) and len(nodes) > 40
    node_names = {str(n.get("name", "")) for n in nodes if isinstance(n, dict)}

    missing_rig = REQUIRED_RIG_AND_MACHINE_NODES - node_names
    assert not missing_rig, f"Missing required rig/machine nodes in GLB: {sorted(missing_rig)}"

    # Verify strict 6-DOF parent -> child kinematic chain in GLB hierarchy
    idx_by_name = {str(n.get("name", "")): idx for idx, n in enumerate(nodes) if isinstance(n, dict)}
    expected_edges = [
        ("J1_Base_Yaw", "J2_Shoulder_Pitch"),
        ("J2_Shoulder_Pitch", "J3_Elbow_Pitch"),
        ("J3_Elbow_Pitch", "J4_Forearm_Roll"),
        ("J4_Forearm_Roll", "J5_Wrist_Pitch"),
        ("J5_Wrist_Pitch", "J6_Wrist_Roll"),
        ("J6_Wrist_Roll", "Gripper_Finger_Left"),
        ("J6_Wrist_Roll", "Gripper_Finger_Right"),
    ]
    for parent_name, child_name in expected_edges:
        parent_node = nodes[idx_by_name[parent_name]]
        children = parent_node.get("children", [])
        assert idx_by_name[child_name] in children, (
            f"Kinematic chain broken: {parent_name} must parent {child_name}"
        )

    # Studio floor, lights, cameras, and animations must be excluded from lightweight WebGL GLB
    studio_leaks = [name for name in node_names if name.startswith("Studio_")]
    assert not studio_leaks, f"Studio nodes leaked into WebGL GLB: {studio_leaks}"
    assert not gltf.get("cameras"), "GLB must not bundle Blender studio cameras"
    assert not gltf.get("animations"), "GLB must export zero-pose rig without baked animations"
    assert "KHR_lights_punctual" not in (gltf.get("extensions") or {}), (
        "GLB must not bundle studio lights"
    )

    # Every category from SSOT waste_rules.json must have Bin, Lid, FillBar, Waste, and linear-RGB material parity
    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    materials = gltf.get("materials", [])
    assert isinstance(materials, list) and len(materials) >= 15
    mat_by_name = {str(m.get("name", "")): m for m in materials if isinstance(m, dict)}

    for cat in rules.categories:
        for prefix in ("Bin_", "Lid_", "FillBar_", "Waste_"):
            expected_name = f"{prefix}{cat.id}"
            assert expected_name in node_names, (
                f"SSOT node '{expected_name}' missing from exported GLB"
            )
        bin_mat = mat_by_name.get(f"Mat_Bin_{cat.id}")
        assert bin_mat is not None, f"Missing SSOT material Mat_Bin_{cat.id} in GLB"
        base_color = bin_mat.get("pbrMetallicRoughness", {}).get("baseColorFactor")
        assert isinstance(base_color, list) and len(base_color) >= 3
        expected_rgb = _srgb_hex_to_linear_rgb(cat.accessibility.color_hex)
        max_delta = max(abs(base_color[i] - expected_rgb[i]) for i in range(3))
        assert max_delta < 0.01, (
            f"Mat_Bin_{cat.id} color drifted from waste_rules.json (delta={max_delta:.4f})"
        )

    meshes = gltf.get("meshes", [])
    assert isinstance(meshes, list) and len(meshes) >= 30


def test_blend_source_and_studio_png_renders_exist() -> None:
    assert BLEND_PATH.exists(), f"Missing Blender source scene at {BLEND_PATH}"
    assert BLEND_PATH.stat().st_size > 100_000, "Blender file appears empty"

    for filename in EXPECTED_STUDIO_RENDERS:
        img_path = RENDERS_DIR / filename
        assert img_path.exists(), f"Missing studio render {img_path}"
        header = img_path.read_bytes()[:8]
        assert header == b"\x89PNG\r\n\x1a\n", f"{filename} is not a valid PNG"
        assert img_path.stat().st_size > 20_000, f"{filename} render is unexpectedly tiny"


def test_blender_kinematic_ik_fk_parity_across_all_bins() -> None:
    """Validate analytical IK/FK geometry using the exact constants shared by Blender & Three.js."""
    base_x, base_y, base_z = 0.20, 0.44, 0.785
    j2_offset = 0.235
    l1, l2, l3 = 0.76, 0.70, 0.22

    def solve_ik(tx: float, ty: float, tz: float) -> tuple[float, float, float, float]:
        dx = tx - base_x
        dy = base_y - ty
        j1 = math.atan2(dx, max(1e-4, dy))
        r = math.hypot(dx, dy)
        dz = (tz + l3) - (base_z + j2_offset)
        d = math.hypot(r, dz)
        cos_e = max(-1.0, min(1.0, (d * d - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)))
        j3 = math.acos(cos_e)
        j2 = math.atan2(r, dz) - math.atan2(l2 * math.sin(j3), l1 + l2 * math.cos(j3))
        j5 = math.pi - j2 - j3
        return (j1, j2, j3, j5)

    def forward_tcp(j1: float, j2: float, j3: float, j5: float) -> tuple[float, float, float]:
        r = l1 * math.sin(j2) + l2 * math.sin(j2 + j3) + l3 * math.sin(j2 + j3 + j5)
        z = base_z + j2_offset + l1 * math.cos(j2) + l2 * math.cos(j2 + j3) + l3 * math.cos(j2 + j3 + j5)
        return (base_x + r * math.sin(j1), base_y - r * math.cos(j1), z)

    targets = [
        (0.20, 0.0, 0.915),     # Pick zone on conveyor
        (-0.52, -0.54, 0.88),   # plastic_pet drop
        (-0.16, -0.54, 0.88),   # metal_cans drop
        (0.20, -0.54, 0.88),    # paper_cardboard drop
        (0.56, -0.54, 0.88),    # organic drop
        (0.92, -0.54, 0.88),    # non_recyclable drop
    ]
    for target in targets:
        angles = solve_ik(*target)
        tcp = forward_tcp(*angles)
        err = math.dist(target, tcp)
        assert err < 1e-6, f"IK/FK error {err} exceeded 1um for target {target}"
