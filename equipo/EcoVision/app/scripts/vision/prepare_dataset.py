"""
Reproducible dataset preparation CLI for EcoVision (5-class YOLO format).

Remaps locally downloaded TACO (COCO annotations.json) and/or TrashNet
(class-per-folder images) datasets into EcoVision's 5 canonical classes from
backend/config/waste_rules.json, writing train/val splits and data.yaml.

Rule 12 compliance: does NOT auto-download datasets; expects local paths and
writes output outside Git (e.g. ./datasets/ecovision_5c).
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
from collections import Counter
from pathlib import Path

CLASS_ID_MAP: dict[str, int] = {
    "plastic_pet": 0,
    "metal_cans": 1,
    "paper_cardboard": 2,
    "organic": 3,
    "non_recyclable": 4,
}

# Canonical mapping of TACO supercategories / categories -> EcoVision 5 classes
TACO_TO_ECOVISION: dict[str, str] = {
    "clear plastic bottle": "plastic_pet",
    "other plastic bottle": "plastic_pet",
    "plastic bottle cap": "plastic_pet",
    "plastic container": "plastic_pet",
    "drink can": "metal_cans",
    "food can": "metal_cans",
    "aerosol": "metal_cans",
    "metal bottle cap": "metal_cans",
    "aluminium foil": "metal_cans",
    "scrap metal": "metal_cans",
    "corrugated carton": "paper_cardboard",
    "other carton": "paper_cardboard",
    "egg carton": "paper_cardboard",
    "drink carton": "paper_cardboard",
    "toilet tube": "paper_cardboard",
    "normal paper": "paper_cardboard",
    "magazine paper": "paper_cardboard",
    "paper bag": "paper_cardboard",
    "wrapping paper": "paper_cardboard",
    "food waste": "organic",
    "tissues": "non_recyclable",
    "paper cup": "non_recyclable",
    "disposable plastic cup": "non_recyclable",
    "foam cup": "non_recyclable",
    "styrofoam piece": "non_recyclable",
    "crisp packet": "non_recyclable",
    "single-use carrier bag": "non_recyclable",
    "garbage bag": "non_recyclable",
    "plastic film": "non_recyclable",
    "plastic utensils": "non_recyclable",
    "plastic straw": "non_recyclable",
    "cigarette": "non_recyclable",
    "unlabeled litter": "non_recyclable",
}

TRASHNET_TO_ECOVISION: dict[str, str] = {
    "plastic": "plastic_pet",
    "metal": "metal_cans",
    "paper": "paper_cardboard",
    "cardboard": "paper_cardboard",
    "trash": "non_recyclable",
    "glass": "non_recyclable",
}


def convert_taco(
    taco_annotations_path: Path,
    taco_images_dir: Path,
    records: list[tuple[Path, list[tuple[int, float, float, float, float]]]],
) -> int:
    data = json.loads(taco_annotations_path.read_text(encoding="utf-8"))
    cat_id_to_ecovision: dict[int, int] = {}
    for cat in data.get("categories", []):
        name = str(cat.get("name", "")).strip().lower()
        supercat = str(cat.get("supercategory", "")).strip().lower()
        mapped = TACO_TO_ECOVISION.get(name) or TACO_TO_ECOVISION.get(supercat)
        if mapped:
            cat_id_to_ecovision[int(cat["id"])] = CLASS_ID_MAP[mapped]

    images_by_id = {int(img["id"]): img for img in data.get("images", [])}
    ann_by_img: dict[int, list[tuple[int, float, float, float, float]]] = {}

    for ann in data.get("annotations", []):
        cls_id = cat_id_to_ecovision.get(int(ann["category_id"]))
        if cls_id is None:
            continue
        img_id = int(ann["image_id"])
        img_meta = images_by_id.get(img_id)
        if not img_meta:
            continue
        w = float(img_meta["width"])
        h = float(img_meta["height"])
        bx, by, bw, bh = [float(v) for v in ann["bbox"]]
        if w <= 0 or h <= 0 or bw <= 0 or bh <= 0:
            continue
        cx = min(max((bx + bw / 2.0) / w, 0.0), 1.0)
        cy = min(max((by + bh / 2.0) / h, 0.0), 1.0)
        nw = min(max(bw / w, 0.0), 1.0)
        nh = min(max(bh / h, 0.0), 1.0)
        ann_by_img.setdefault(img_id, []).append((cls_id, cx, cy, nw, nh))

    added = 0
    for img_id, boxes in ann_by_img.items():
        img_path = taco_images_dir / str(images_by_id[img_id]["file_name"])
        if img_path.exists():
            records.append((img_path, boxes))
            added += 1
    return added


def convert_trashnet(
    trashnet_dir: Path,
    records: list[tuple[Path, list[tuple[int, float, float, float, float]]]],
) -> int:
    """Convert TrashNet full-frame single-object images using centered 0.85 box."""
    added = 0
    for folder_name, eco_cat in TRASHNET_TO_ECOVISION.items():
        cls_dir = trashnet_dir / folder_name
        if not cls_dir.is_dir():
            continue
        cls_id = CLASS_ID_MAP[eco_cat]
        for img_path in cls_dir.iterdir():
            if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                continue
            records.append((img_path, [(cls_id, 0.5, 0.5, 0.85, 0.85)]))
            added += 1
    return added


def write_yolo_dataset(
    records: list[tuple[Path, list[tuple[int, float, float, float, float]]]],
    output_dir: Path,
    val_ratio: float,
    seed: int,
) -> dict[str, int]:
    rng = random.Random(seed)
    shuffled = list(records)
    rng.shuffle(shuffled)
    val_count = int(len(shuffled) * val_ratio)
    splits = {
        "val": shuffled[:val_count],
        "train": shuffled[val_count:],
    }

    class_counts: Counter[int] = Counter()
    for split_name, split_records in splits.items():
        img_out = output_dir / "images" / split_name
        lbl_out = output_dir / "labels" / split_name
        img_out.mkdir(parents=True, exist_ok=True)
        lbl_out.mkdir(parents=True, exist_ok=True)

        for idx, (src_img, boxes) in enumerate(split_records):
            stem = f"{split_name}_{idx:05d}_{src_img.stem}"
            dst_img = img_out / f"{stem}{src_img.suffix.lower()}"
            dst_lbl = lbl_out / f"{stem}.txt"
            shutil.copy2(src_img, dst_img)
            lines = [
                f"{cls_id} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}"
                for cls_id, cx, cy, bw, bh in boxes
            ]
            for cls_id, *_ in boxes:
                class_counts[cls_id] += 1
            dst_lbl.write_text("\n".join(lines) + "\n", encoding="utf-8")

    data_yaml = (
        f"path: {output_dir.resolve().as_posix()}\n"
        "train: images/train\n"
        "val: images/val\n"
        "names:\n"
        "  0: plastic_pet\n"
        "  1: metal_cans\n"
        "  2: paper_cardboard\n"
        "  3: organic\n"
        "  4: non_recyclable\n"
    )
    (output_dir / "data.yaml").write_text(data_yaml, encoding="utf-8")

    inv_names = {v: k for k, v in CLASS_ID_MAP.items()}
    return {inv_names[k]: count for k, count in sorted(class_counts.items())}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare EcoVision 5-class YOLO dataset from local TACO/TrashNet sources."
    )
    parser.add_argument("--taco-annotations", type=Path, default=None)
    parser.add_argument("--taco-images", type=Path, default=None)
    parser.add_argument("--trashnet-dir", type=Path, default=None)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("datasets/ecovision_5c")
    )
    parser.add_argument("--val-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    records: list[tuple[Path, list[tuple[int, float, float, float, float]]]] = []
    if args.taco_annotations and args.taco_images:
        n_taco = convert_taco(args.taco_annotations, args.taco_images, records)
        print(f"Loaded {n_taco} images from TACO")
    if args.trashnet_dir:
        n_tn = convert_trashnet(args.trashnet_dir, records)
        print(f"Loaded {n_tn} images from TrashNet")

    if not records:
        raise SystemExit(
            "No local datasets provided. Pass --taco-annotations/--taco-images and/or --trashnet-dir."
        )

    counts = write_yolo_dataset(
        records, args.output_dir, val_ratio=args.val_ratio, seed=args.seed
    )
    print(f"Prepared {len(records)} images at {args.output_dir}")
    print(f"Annotation counts by class: {json.dumps(counts, indent=2)}")


if __name__ == "__main__":
    main()
