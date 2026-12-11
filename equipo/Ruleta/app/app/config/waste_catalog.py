"""Catálogo de residuos, Esquema A (4 contenedores) e impacto ambiental de NAVAN."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class BinSpec:
    id: str
    index: int
    name: str
    short_name: str
    color: str
    accent_color: str
    icon: str
    description: str
    tip: str
    default_co2_kg: float
    default_water_l: float
    default_energy_kwh: float
    default_weight_kg: float


@dataclass(frozen=True)
class PromptMapping:
    prompt: str
    category: str
    label_es: str
    shape_3d: str  # "bottle" | "can" | "box" | "paper" | "fruit" | "glass" | "bag" | "cup" | "misc"
    recyclable: bool
    co2_kg: float
    water_l: float
    energy_kwh: float
    weight_kg: float


# Esquema A acordado para NAVAN
BINS: dict[str, BinSpec] = {
    "organico": BinSpec(
        id="organico",
        index=0,
        name="Orgánico",
        short_name="ORGÁNICO",
        color="#22c55e",
        accent_color="#4ade80",
        icon="leaf",
        description="Restos de frutas, verduras y materia biodegradable",
        tip="Ideal para composta. Retira etiquetas, ligas o bolsas plásticas.",
        default_co2_kg=0.08,
        default_water_l=15.0,
        default_energy_kwh=0.04,
        default_weight_kg=0.14,
    ),
    "plastico": BinSpec(
        id="plastico",
        index=1,
        name="Plástico / Envases",
        short_name="PLÁSTICO",
        color="#eab308",
        accent_color="#facc15",
        icon="bottle",
        description="Botellas PET, vasos, bolsas, latas y envases ligeros",
        tip="Vacía el líquido y aplasta el envase para reducir hasta 70% su volumen.",
        default_co2_kg=0.12,
        default_water_l=35.0,
        default_energy_kwh=0.18,
        default_weight_kg=0.04,
    ),
    "papel": BinSpec(
        id="papel",
        index=2,
        name="Papel / Cartón",
        short_name="PAPEL",
        color="#3b82f6",
        accent_color="#60a5fa",
        icon="box",
        description="Hojas, cuadernos, periódicos, cajas y bolsas de papel",
        tip="Mantenlo limpio y seco. El cartón con grasa o comida contamina el lote.",
        default_co2_kg=0.10,
        default_water_l=45.0,
        default_energy_kwh=0.11,
        default_weight_kg=0.08,
    ),
    "vidrio_otros": BinSpec(
        id="vidrio_otros",
        index=3,
        name="Vidrio / Otros",
        short_name="VIDRIO / OTROS",
        color="#94a3b8",
        accent_color="#e2e8f0",
        icon="glass",
        description="Botellas o frascos de vidrio y residuos especiales/no reciclables",
        tip="El vidrio sano se recicla infinitamente; separa pilas o desechos no reciclables.",
        default_co2_kg=0.15,
        default_water_l=20.0,
        default_energy_kwh=0.09,
        default_weight_kg=0.22,
    ),
}

BIN_ORDER = ["organico", "plastico", "papel", "vidrio_otros"]

# Prompts en inglés para YOLO-World (open-vocabulary) mapeados al Esquema A
PROMPT_CATALOG: list[PromptMapping] = [
    # --- ORGÁNICO ---
    PromptMapping("banana", "organico", "Plátano / orgánico", "fruit", True, 0.08, 14.0, 0.03, 0.12),
    PromptMapping("banana peel", "organico", "Cáscara de plátano", "fruit", True, 0.07, 12.0, 0.03, 0.06),
    PromptMapping("apple", "organico", "Manzana / orgánico", "fruit", True, 0.09, 18.0, 0.04, 0.16),
    PromptMapping("orange", "organico", "Naranja / cítrico", "fruit", True, 0.08, 16.0, 0.04, 0.15),
    PromptMapping("fruit", "organico", "Residuo de fruta", "fruit", True, 0.08, 15.0, 0.04, 0.14),
    PromptMapping("vegetable", "organico", "Residuo vegetal", "fruit", True, 0.08, 15.0, 0.03, 0.13),
    PromptMapping("bread", "organico", "Resto de pan", "fruit", True, 0.07, 14.0, 0.03, 0.09),
    PromptMapping("leaf", "organico", "Hoja / poda orgánica", "fruit", True, 0.05, 10.0, 0.02, 0.05),
    # --- PLÁSTICO / ENVASES ---
    PromptMapping("bottle", "plastico", "Botella de plástico", "bottle", True, 0.13, 38.0, 0.19, 0.035),
    PromptMapping("plastic bottle", "plastico", "Botella de plástico", "bottle", True, 0.13, 38.0, 0.19, 0.035),
    PromptMapping("water bottle", "plastico", "Botella de agua PET", "bottle", True, 0.13, 38.0, 0.19, 0.035),
    PromptMapping("cup", "plastico", "Vaso de plástico", "cup", True, 0.09, 25.0, 0.12, 0.02),
    PromptMapping("plastic cup", "plastico", "Vaso de plástico", "cup", True, 0.09, 25.0, 0.12, 0.02),
    PromptMapping("plastic bag", "plastico", "Bolsa plástica", "bag", True, 0.07, 22.0, 0.09, 0.015),
    PromptMapping("plastic container", "plastico", "Envase plástico", "cup", True, 0.12, 32.0, 0.16, 0.045),
    PromptMapping("food container", "plastico", "Envase plástico", "cup", True, 0.12, 32.0, 0.16, 0.045),
    PromptMapping("soda can", "plastico", "Lata de bebida", "can", True, 0.19, 42.0, 0.28, 0.015),
    PromptMapping("aluminum can", "plastico", "Lata de aluminio", "can", True, 0.19, 42.0, 0.28, 0.015),
    PromptMapping("snack wrapper", "plastico", "Envoltura / empaque", "bag", True, 0.06, 18.0, 0.08, 0.01),
    PromptMapping("chip bag", "plastico", "Bolsa de botana", "bag", True, 0.06, 18.0, 0.08, 0.01),
    PromptMapping("candy wrapper", "plastico", "Envoltura plástica", "bag", True, 0.06, 18.0, 0.08, 0.01),
    PromptMapping("juice carton", "plastico", "Envase Tetra Pak", "box", True, 0.11, 30.0, 0.14, 0.03),
    # --- PAPEL / CARTÓN ---
    PromptMapping("cardboard box", "papel", "Caja de cartón", "box", True, 0.14, 52.0, 0.13, 0.18),
    PromptMapping("cardboard", "papel", "Cartón", "box", True, 0.12, 48.0, 0.12, 0.12),
    PromptMapping("crumpled paper", "papel", "Papel arrugado", "paper", True, 0.08, 36.0, 0.09, 0.03),
    PromptMapping("paper sheet", "papel", "Hoja de papel", "paper", True, 0.07, 34.0, 0.08, 0.02),
    PromptMapping("notebook", "papel", "Cuaderno / papel", "box", True, 0.13, 55.0, 0.14, 0.20),
    PromptMapping("book", "papel", "Libro / papel", "box", True, 0.14, 58.0, 0.15, 0.25),
    PromptMapping("newspaper", "papel", "Periódico", "paper", True, 0.10, 44.0, 0.10, 0.09),
    PromptMapping("paper bag", "papel", "Bolsa de papel", "bag", True, 0.09, 40.0, 0.09, 0.05),
    PromptMapping("paper cup", "papel", "Vaso de papel", "cup", True, 0.08, 32.0, 0.08, 0.025),
    # --- VIDRIO / OTROS ---
    PromptMapping("wine bottle", "vidrio_otros", "Botella de vidrio", "glass", True, 0.18, 26.0, 0.12, 0.28),
    PromptMapping("beer bottle", "vidrio_otros", "Botella de vidrio", "glass", True, 0.18, 26.0, 0.12, 0.28),
    PromptMapping("glass jar", "vidrio_otros", "Frasco de vidrio", "glass", True, 0.16, 24.0, 0.11, 0.24),
    PromptMapping("wine glass", "vidrio_otros", "Copa / vaso de vidrio", "glass", True, 0.15, 22.0, 0.10, 0.18),
    PromptMapping("mug", "vidrio_otros", "Taza cerámica", "cup", False, 0.02, 5.0, 0.02, 0.25),
    PromptMapping("styrofoam cup", "vidrio_otros", "Vaso de unicel", "cup", False, 0.02, 4.0, 0.02, 0.015),
    PromptMapping("battery", "vidrio_otros", "Batería / especial", "misc", False, 0.05, 10.0, 0.03, 0.04),
]

# Mappings adicionales usados por el refinador CLIP y simulaciones (sin sesgar la cabeza YOLO-World)
EXTRA_MAPPINGS: list[PromptMapping] = [
    PromptMapping("glass bottle", "vidrio_otros", "Botella de vidrio", "glass", True, 0.18, 26.0, 0.12, 0.28),
    PromptMapping("ceramic mug", "vidrio_otros", "Taza cerámica", "cup", False, 0.02, 5.0, 0.02, 0.25),
]

# Objetos de fondo que YOLO-World debe reconocer como distractores y descartar
# (evita que laptops se clasifiquen como "book" o mesas como "cardboard box")
DISTRACTOR_CLASSES: list[str] = [
    "laptop",
    "keyboard",
    "person",
    "hand",
    "face",
    "table",
    "desk",
    "chair",
    "monitor",
    "smartphone",
    "clothing",
]

YOLO_WORLD_CLASSES: list[str] = [item.prompt for item in PROMPT_CATALOG] + DISTRACTOR_CLASSES
PROMPT_BY_NAME: dict[str, PromptMapping] = {
    item.prompt.lower(): item for item in [*PROMPT_CATALOG, *EXTRA_MAPPINGS]
}

# Grupos ambiguos en material: YOLO-World localiza el objeto y CLIP ViT-B/32 refina el material
MATERIAL_REFINEMENT_TRIGGERS: dict[str, str] = {
    "bottle": "bottle",
    "plastic bottle": "bottle",
    "water bottle": "bottle",
    "wine bottle": "bottle",
    "beer bottle": "bottle",
    "glass bottle": "bottle",
    "glass jar": "bottle",
    "cup": "cup",
    "plastic cup": "cup",
    "paper cup": "cup",
    "mug": "cup",
    "ceramic mug": "cup",
    "wine glass": "cup",
    "styrofoam cup": "cup",
    "plastic bag": "bag",
    "paper bag": "bag",
    "snack wrapper": "bag",
    "chip bag": "bag",
    "candy wrapper": "bag",
}

# Prototipos de texto promediados (prompt ensembling) por material para CLIP ViT-B/32
MATERIAL_PROTOTYPES: dict[str, dict[str, list[str]]] = {
    "bottle": {
        "plastic bottle": [
            "a photo of a disposable PET plastic water bottle with a plastic screw cap",
            "a photo of a clear or colored plastic soda or water bottle with a plastic label",
            "a photo of a lightweight plastic drink bottle",
            "a photo of a plastic shampoo, detergent, or sports water bottle",
        ],
        "glass bottle": [
            "a photo of a heavy glass wine bottle with a cork or metallic foil neck",
            "a photo of a thick green or brown glass beer bottle",
            "a photo of a heavy solid glass liquor or glass soda bottle",
        ],
        "glass jar": [
            "a photo of a wide-mouth glass jar or mason jar with a metal lid",
            "a photo of a thick glass food jar for jam or sauce",
        ],
    },
    "cup": {
        "plastic cup": [
            "a photo of a disposable clear plastic cup with a plastic dome lid or straw",
            "a photo of a translucent plastic takeaway cold drink cup or plastic lid",
            "a photo of a lightweight disposable plastic cup or plastic yogurt container",
            "a photo of a reusable plastic tumbler or plastic drink cup",
        ],
        "paper cup": [
            "a photo of a disposable cardboard paper coffee cup",
            "a photo of a takeaway paper cup with a coffee sleeve",
        ],
        "ceramic mug": [
            "a photo of a heavy ceramic coffee mug with a side handle",
            "a photo of a porcelain or stoneware tea mug",
        ],
        "wine glass": [
            "a photo of a stemmed crystal wine glass",
            "a photo of a heavy thick transparent drinking glass tumbler without a plastic lid",
        ],
        "styrofoam cup": [
            "a photo of a white expanded polystyrene styrofoam foam cup",
        ],
    },
    "bag": {
        "plastic bag": [
            "a photo of a thin polyethylene plastic grocery bag or plastic shopping bag",
            "a photo of a transparent ziplock or plastic produce bag",
        ],
        "snack wrapper": [
            "a photo of a shiny plastic snack bag, chip bag, or candy wrapper",
        ],
        "paper bag": [
            "a photo of a brown kraft paper shopping bag or paper lunch bag",
        ],
    },
}

# Mapeo de respaldo si se usa un modelo YOLO COCO estándar
COCO_FALLBACK: dict[str, PromptMapping] = {
    "bottle": PROMPT_BY_NAME["plastic bottle"],
    "cup": PROMPT_BY_NAME["plastic cup"],
    "wine glass": PROMPT_BY_NAME["wine glass"],
    "bowl": PROMPT_BY_NAME["plastic container"],
    "banana": PROMPT_BY_NAME["banana"],
    "apple": PROMPT_BY_NAME["apple"],
    "orange": PROMPT_BY_NAME["orange"],
    "broccoli": PROMPT_BY_NAME["vegetable"],
    "carrot": PROMPT_BY_NAME["vegetable"],
    "sandwich": PROMPT_BY_NAME["bread"],
    "book": PROMPT_BY_NAME["book"],
    "cell phone": PROMPT_BY_NAME["battery"],
}

# Elementos predefinidos para pruebas o respaldo con teclas 1-4
SIMULATION_PRESETS: dict[str, PromptMapping] = {
    "organico": PROMPT_BY_NAME["banana peel"],
    "plastico": PROMPT_BY_NAME["plastic bottle"],
    "papel": PROMPT_BY_NAME["cardboard box"],
    "vidrio_otros": PROMPT_BY_NAME["glass bottle"],
}


def resolve_detection(raw_label: str) -> PromptMapping | None:
    """Convierte una etiqueta detectada por YOLO al catálogo NAVAN (Esquema A)."""
    key = raw_label.strip().lower()
    if key in PROMPT_BY_NAME:
        return PROMPT_BY_NAME[key]
    if key in COCO_FALLBACK:
        return COCO_FALLBACK[key]
    return None


def export_catalog_schema() -> dict:
    """Serializa el esquema de contenedores para el frontend."""
    return {
        "order": BIN_ORDER,
        "bins": {bin_id: asdict(BINS[bin_id]) for bin_id in BIN_ORDER},
    }
