from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import bpy


def srgb_channel_to_linear(c: float) -> float:
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6:
        return (0.5, 0.5, 0.5, alpha)
    r = srgb_channel_to_linear(int(clean[0:2], 16) / 255.0)
    g = srgb_channel_to_linear(int(clean[2:4], 16) / 255.0)
    b = srgb_channel_to_linear(int(clean[4:6], 16) / 255.0)
    return (r, g, b, alpha)


def load_ssot_categories(rules_path: Path) -> list[dict[str, Any]]:
    """Read official waste categories (id, display_name, color_hex, shape) from SSOT (Rule 7)."""
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    categories = data.get("categories", [])
    if len(categories) != 5:
        raise ValueError(f"Expected 5 categories in {rules_path}, found {len(categories)}")
    return categories


def _get_principled_bsdf(mat: bpy.types.Material) -> bpy.types.Node:
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    assert nt is not None
    # Locale-safe lookup (e.g. 'BSDF Principista' in Spanish Blender 5.2)
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        bsdf = nt.nodes.new(type="ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None:
            out = nt.nodes.new(type="ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs[0], out.inputs[0])
    return bsdf


def make_pbr_material(
    name: str,
    hex_color: str,
    *,
    metallic: float = 0.0,
    roughness: float = 0.4,
    alpha: float = 1.0,
    coat_weight: float = 0.0,
    transmission_weight: float = 0.0,
    emission_hex: str | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing

    mat = bpy.data.materials.new(name=name)
    bsdf = _get_principled_bsdf(mat)
    rgba = hex_to_linear_rgba(hex_color, alpha=1.0)

    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if "Coat Weight" in bsdf.inputs and coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
    if "Transmission Weight" in bsdf.inputs and transmission_weight > 0.0:
        bsdf.inputs["Transmission Weight"].default_value = transmission_weight
    if emission_hex and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = hex_to_linear_rgba(emission_hex, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if alpha < 0.99 and hasattr(mat, "blend_method"):
        try:
            mat.blend_method = "BLEND"
        except Exception:
            pass
    return mat


def build_material_library(categories: list[dict[str, Any]]) -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {
        "aluminum": make_pbr_material("Mat_Aluminum_Extrusion", "#CBD5E1", metallic=0.88, roughness=0.28),
        "steel_dark": make_pbr_material("Mat_Steel_Dark", "#1E293B", metallic=0.78, roughness=0.38),
        "chassis_slate": make_pbr_material("Mat_Chassis_Slate", "#0F172A", metallic=0.45, roughness=0.42),
        "eco_emerald": make_pbr_material("Mat_EcoVision_Emerald", "#059669", metallic=0.25, roughness=0.28, coat_weight=0.5),
        "eco_dark_green": make_pbr_material("Mat_EcoVision_DarkGreen", "#064E3B", metallic=0.30, roughness=0.35, coat_weight=0.3),
        "robot_white": make_pbr_material("Mat_Robot_White", "#F1F5F9", metallic=0.15, roughness=0.22, coat_weight=0.65),
        "robot_joint": make_pbr_material("Mat_Robot_Joint", "#0F172A", metallic=0.82, roughness=0.30),
        "robot_accent": make_pbr_material("Mat_Robot_Accent", "#10B981", metallic=0.35, roughness=0.25, coat_weight=0.4),
        "rubber_belt": make_pbr_material("Mat_Rubber_Belt", "#111827", metallic=0.05, roughness=0.78),
        "rubber_pad": make_pbr_material("Mat_Rubber_Pad", "#1F2937", metallic=0.0, roughness=0.85),
        "acrylic_guard": make_pbr_material("Mat_Acrylic_Guard", "#94A3B8", metallic=0.0, roughness=0.12, alpha=0.26),
        "camera_lens": make_pbr_material("Mat_Camera_Lens", "#020617", metallic=0.90, roughness=0.06, coat_weight=0.9),
        "kiosk_screen": make_pbr_material(
            "Mat_Kiosk_Screen", "#064E3B", metallic=0.1, roughness=0.15, emission_hex="#10B981", emission_strength=1.4
        ),
        "scan_led": make_pbr_material(
            "Mat_Scan_LED", "#ECFDF5", metallic=0.0, roughness=0.15, emission_hex="#6EE7B7", emission_strength=3.2
        ),
        "roi_glow": make_pbr_material(
            "Mat_ROI_Glow", "#10B981", metallic=0.0, roughness=0.2, emission_hex="#34D399", emission_strength=2.2
        ),
        "estop_red": make_pbr_material("Mat_EStop_Red", "#DC2626", metallic=0.1, roughness=0.3, coat_weight=0.4),
        "estop_yellow": make_pbr_material("Mat_EStop_Yellow", "#FACC15", metallic=0.1, roughness=0.35),
        "beacon_green": make_pbr_material(
            "Mat_Beacon_Green", "#10B981", metallic=0.1, roughness=0.2, emission_hex="#10B981", emission_strength=2.5
        ),
        "beacon_amber": make_pbr_material(
            "Mat_Beacon_Amber", "#F59E0B", metallic=0.1, roughness=0.2, emission_hex="#F59E0B", emission_strength=0.4
        ),
        "beacon_red": make_pbr_material(
            "Mat_Beacon_Red", "#EF4444", metallic=0.1, roughness=0.2, emission_hex="#EF4444", emission_strength=0.25
        ),
        "badge_white": make_pbr_material("Mat_Badge_White", "#F8FAFC", metallic=0.05, roughness=0.35),
        "badge_dark": make_pbr_material("Mat_Badge_Dark", "#0F172A", metallic=0.10, roughness=0.35),
        # Waste sample materials
        "waste_pet": make_pbr_material("Mat_Waste_PET", "#60A5FA", metallic=0.05, roughness=0.14, alpha=0.78, coat_weight=0.8),
        "waste_pet_cap": make_pbr_material("Mat_Waste_PET_Cap", "#1D4ED8", metallic=0.05, roughness=0.30),
        "waste_can": make_pbr_material("Mat_Waste_Can", "#E2E8F0", metallic=0.95, roughness=0.18),
        "waste_can_band": make_pbr_material("Mat_Waste_Can_Band", "#EAB308", metallic=0.75, roughness=0.24),
        "waste_cardboard": make_pbr_material("Mat_Waste_Cardboard", "#B48352", metallic=0.0, roughness=0.82),
        "waste_apple": make_pbr_material("Mat_Waste_Apple", "#DC2626", metallic=0.0, roughness=0.28, coat_weight=0.4),
        "waste_leaf": make_pbr_material("Mat_Waste_Leaf", "#16A34A", metallic=0.0, roughness=0.45),
        "waste_residual": make_pbr_material("Mat_Waste_Residual", "#4B5563", metallic=0.35, roughness=0.50),
        "floor_studio": make_pbr_material("Mat_Studio_Floor", "#0F172A", metallic=0.08, roughness=0.62),
    }

    for cat in categories:
        cid = str(cat["id"])
        acc = cat["accessibility"]
        color_hex = str(acc["color_hex"])
        text_hex = str(acc.get("text_on_color_hex", "#FFFFFF"))
        mats[f"bin_{cid}"] = make_pbr_material(
            f"Mat_Bin_{cid}", color_hex, metallic=0.18, roughness=0.34, coat_weight=0.35
        )
        mats[f"bin_led_{cid}"] = make_pbr_material(
            f"Mat_BinLED_{cid}",
            color_hex,
            metallic=0.05,
            roughness=0.22,
            emission_hex=color_hex,
            emission_strength=1.8,
        )
        mats[f"bin_glyph_{cid}"] = make_pbr_material(
            f"Mat_BinGlyph_{cid}", text_hex, metallic=0.05, roughness=0.32
        )

    return mats


def ensure_collection(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        target_parent = parent or bpy.context.scene.collection
        target_parent.children.link(col)
    return col


def link_obj(obj: bpy.types.Object, col: bpy.types.Collection) -> bpy.types.Object:
    for existing_col in list(obj.users_collection):
        existing_col.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def assign_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    if obj.data is None or not hasattr(obj.data, "materials"):
        return
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def add_box(
    name: str,
    location: tuple[float, float, float],
    dimensions: tuple[float, float, float],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    *,
    bevel: float = 0.0,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: bpy.types.Object | None = None,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location, rotation=rotation)
    obj = bpy.context.active_object
    assert obj is not None
    obj.name = name
    obj.scale = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0.0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = bevel
        mod.segments = 2
        bpy.ops.object.modifier_apply(modifier=mod.name)
    assign_material(obj, mat)
    link_obj(obj, col)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return obj


def add_cylinder(
    name: str,
    location: tuple[float, float, float],
    radius: float,
    depth: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    *,
    vertices: int = 24,
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: bpy.types.Object | None = None,
    smooth: bool = True,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices,
        radius=radius,
        depth=depth,
        location=location,
        rotation=rotation,
    )
    obj = bpy.context.active_object
    assert obj is not None
    obj.name = name
    if smooth and obj.type == "MESH":
        for poly in obj.data.polygons:
            poly.use_smooth = True
    assign_material(obj, mat)
    link_obj(obj, col)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return obj
