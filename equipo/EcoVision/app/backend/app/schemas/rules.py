from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WasteCategoryId = Literal[
    "plastic_pet",
    "metal_cans",
    "paper_cardboard",
    "organic",
    "non_recyclable",
]

BinShape = Literal["circle", "triangle", "square", "hexagon", "diamond"]

REQUIRED_CATEGORY_IDS: frozenset[str] = frozenset(
    {
        "plastic_pet",
        "metal_cans",
        "paper_cardboard",
        "organic",
        "non_recyclable",
    }
)

HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


ScanMode = Literal["single", "multi"]


class StationDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    station_name: str = Field(min_length=1, max_length=120)
    locale: str = Field(min_length=2, max_length=16)
    confidence_min: float = Field(gt=0.0, lt=1.0)
    stabilization_seconds: float = Field(gt=0.0, le=10.0)
    dedup_cooldown_seconds: float = Field(gt=0.0, le=30.0)
    bin_alert_threshold_pct: float = Field(gt=0.0, le=100.0)
    qr_token_ttl_minutes: int = Field(ge=5, le=43200)
    max_simultaneous_objects: int = Field(ge=1, le=8)
    default_scan_mode: ScanMode = Field(default="single")


class VisionPrecisionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage1_internal_conf: float = Field(default=0.34, gt=0.05, lt=0.9)
    stage1_iou_threshold: float = Field(default=0.45, gt=0.1, lt=0.95)
    min_bbox_area_ratio: float = Field(default=0.015, ge=0.0, lt=0.5)
    max_bbox_area_ratio: float = Field(default=0.92, gt=0.2, le=1.0)
    stage2_override_min_conf: float = Field(default=0.85, gt=0.5, lt=1.0)
    stage1_weak_max_conf: float = Field(default=0.50, gt=0.1, lt=0.9)
    stage2_cache_ttl_ms: int = Field(default=350, ge=0, le=2000)
    min_stable_frames: int = Field(default=4, ge=1, le=20)
    post_confirm_hold_seconds: float = Field(default=1.8, ge=0.0, le=10.0)
    processed_zone_clear_seconds: float = Field(default=0.70, ge=0.1, le=10.0)
    bbox_ema_alpha: float = Field(default=0.45, gt=0.05, le=1.0)
    skin_rejection_max_ratio: float = Field(default=0.62, gt=0.2, le=1.0)
    roi_enabled: bool = Field(default=True)
    roi_box: tuple[float, float, float, float] = Field(
        default=(0.16, 0.12, 0.84, 0.88)
    )
    stage2_ignore_classes: list[str] = Field(
        default_factory=lambda: ["clothes", "shoes"]
    )
    stage2_ignore_prob_threshold: float = Field(default=0.45, gt=0.1, lt=1.0)
    reject_bottom_torso_width_ratio: float = Field(default=0.80, gt=0.3, le=1.0)
    face_rejection_enabled: bool = Field(default=True)

    @field_validator("roi_box")
    @classmethod
    def validate_roi_box(
        cls, value: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        x1, y1, x2, y2 = value
        if not (0.0 <= x1 < x2 <= 1.0 and 0.0 <= y1 < y2 <= 1.0):
            raise ValueError(f"Invalid normalized roi_box: {value!r}")
        return value


class MethodologyNotes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disclaimer_es: str = Field(min_length=10)
    co2_basis: str = Field(min_length=5)
    last_reviewed: str = Field(min_length=8)


class ImpactEquivalencesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    co2_g_per_car_km: float = Field(default=120.0, gt=0.0)
    co2_g_per_phone_charge: float = Field(default=8.22, gt=0.0)
    baseline_fixed_rounds_per_day: int = Field(default=6, ge=1, le=48)
    water_liters_per_kg: dict[WasteCategoryId, float] = Field(
        default_factory=lambda: {
            "plastic_pet": 17.0,
            "metal_cans": 40.0,
            "paper_cardboard": 26.0,
            "organic": 5.0,
            "non_recyclable": 0.0,
        }
    )
    circular_value_mxn_per_kg: dict[WasteCategoryId, float] = Field(
        default_factory=lambda: {
            "plastic_pet": 8.5,
            "metal_cans": 24.0,
            "paper_cardboard": 3.2,
            "organic": 1.2,
            "non_recyclable": 0.0,
        }
    )


class AccessibilitySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    color_hex: str
    color_bg_soft_hex: str
    text_on_color_hex: str
    shape: BinShape
    shape_label_es: str = Field(min_length=2, max_length=40)

    @field_validator("color_hex", "color_bg_soft_hex", "text_on_color_hex")
    @classmethod
    def validate_hex_color(cls, value: str) -> str:
        if not HEX_COLOR_RE.match(value):
            raise ValueError(f"Invalid hex color format: {value!r}")
        return value.upper()


class CategoryMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimated_weight_g: float = Field(gt=0.0)
    estimated_volume_ml: float = Field(gt=0.0)
    co2_saved_g: float = Field(ge=0.0)
    eco_points: int = Field(ge=0)
    bin_max_items: int = Field(ge=1)
    bin_max_volume_ml: float = Field(gt=0.0)


class WasteCategoryRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: WasteCategoryId
    yolo_class_id: int = Field(ge=0, le=4)
    display_name: str = Field(min_length=2, max_length=80)
    bin_name: str = Field(min_length=4, max_length=120)
    short_label: str = Field(min_length=2, max_length=24)
    is_recyclable: bool
    accessibility: AccessibilitySpec
    metrics: CategoryMetrics
    voice_instruction_es: str = Field(min_length=5)
    micro_tips_es: list[str] = Field(min_length=1)
    contamination_warning_es: str = Field(min_length=5)


class PromptMappingEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: WasteCategoryId
    item_label_es: str = Field(min_length=2, max_length=80)
    protect_contaminant: bool = False
    is_generic: bool = False


class OpenVocabWasteMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompts: dict[str, PromptMappingEntry] = Field(min_length=5)
    ignore_classes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_coverage(self) -> OpenVocabWasteMapping:
        covered = {entry.category_id for entry in self.prompts.values()}
        if covered != REQUIRED_CATEGORY_IDS:
            missing = sorted(REQUIRED_CATEGORY_IDS - covered)
            raise ValueError(
                f"open_vocab_waste.prompts must cover all 5 categories, missing: {missing}"
            )
        prompt_keys = {k.strip().lower() for k in self.prompts}
        ignore_keys = {k.strip().lower() for k in self.ignore_classes}
        overlap = prompt_keys & ignore_keys
        if overlap:
            raise ValueError(
                f"open_vocab_waste prompts and ignore_classes overlap: {sorted(overlap)}"
            )
        return self


class Stage2ClassMapping(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: WasteCategoryId
    item_label_es: str = Field(min_length=2, max_length=80)


class ModelClassMappings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    waste_yolo11_3c: dict[str, str] = Field(default_factory=dict)
    ecovision_custom_5c: dict[str, WasteCategoryId]
    coco_fallback: dict[str, WasteCategoryId]
    open_vocab_waste: OpenVocabWasteMapping | None = None
    stage2_material_classifier: dict[str, Stage2ClassMapping] = Field(
        default_factory=dict
    )
    item_labels_es: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_custom_mapping(self) -> ModelClassMappings:
        expected_keys = {"0", "1", "2", "3", "4"}
        actual_keys = set(self.ecovision_custom_5c.keys())
        if actual_keys != expected_keys:
            raise ValueError(
                f"ecovision_custom_5c must map exact keys {sorted(expected_keys)}, got {sorted(actual_keys)}"
            )
        if set(self.ecovision_custom_5c.values()) != REQUIRED_CATEGORY_IDS:
            raise ValueError("ecovision_custom_5c must cover all 5 required categories")
        return self


class WasteRulesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(min_length=3, max_length=20)
    station_defaults: StationDefaults
    vision_precision: VisionPrecisionSettings = Field(
        default_factory=VisionPrecisionSettings
    )
    methodology_notes: MethodologyNotes
    impact_equivalences: ImpactEquivalencesConfig = Field(
        default_factory=ImpactEquivalencesConfig
    )
    categories: list[WasteCategoryRule] = Field(min_length=5, max_length=5)
    model_class_mappings: ModelClassMappings

    @model_validator(mode="after")
    def validate_taxonomy_integrity(self) -> WasteRulesConfig:
        ids = [cat.id for cat in self.categories]
        if len(ids) != len(set(ids)) or set(ids) != REQUIRED_CATEGORY_IDS:
            raise ValueError(
                f"categories must define exact unique IDs {sorted(REQUIRED_CATEGORY_IDS)}"
            )

        yolo_ids = [cat.yolo_class_id for cat in self.categories]
        if set(yolo_ids) != {0, 1, 2, 3, 4}:
            raise ValueError("yolo_class_id values must be unique integers 0..4")

        shapes = [cat.accessibility.shape for cat in self.categories]
        if len(shapes) != len(set(shapes)):
            raise ValueError(
                "Each category must use a distinct geometric shape for colorblind accessibility (Rule 11)"
            )
        return self


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    db_ok: bool
    db_journal_mode: str
    vision_mode: Literal[
        "not_initialized",
        "hybrid_onnx",
        "open_vocab_onnx",
        "yolo_cpu",
        "yolo_onnx",
        "coco_fallback",
        "mock",
    ]
    camera_connected: bool
    active_fps: float
    rules_version: str
    demo_data_present: bool
