from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.core.rules_loader import load_waste_rules
from app.vision.ecovision_5c_head import (
    ECOVISION_5C_ORDER,
    EcoVision5CHead,
    read_verified_benchmark_precision,
)
from app.vision.prototype_memory import EMBEDDING_DIM, PrototypeMemory


def _save_dummy_5c_head(
    npz_path: Path,
    meta_path: Path,
    *,
    preferred_idx: int = 4,
    active_by_default: bool = True,
    verified_precision_pct: float = 91.25,
) -> None:
    rng = np.random.default_rng(7)
    w1 = rng.normal(0.0, 0.05, size=(32, EMBEDDING_DIM)).astype(np.float32)
    b1 = np.zeros(32, dtype=np.float32)
    ln_w = np.ones(32, dtype=np.float32)
    ln_b = np.zeros(32, dtype=np.float32)
    w2 = np.zeros((5, 32), dtype=np.float32)
    b2 = np.full(5, -2.0, dtype=np.float32)
    b2[preferred_idx] = 4.0

    np.savez_compressed(
        str(npz_path),
        w1=w1,
        b1=b1,
        ln_w=ln_w,
        ln_b=ln_b,
        w2=w2,
        b2=b2,
        ln_eps=np.array(1e-5, dtype=np.float32),
        temperature=np.array(1.0, dtype=np.float32),
        fusion_alpha=np.array(0.65, dtype=np.float32),
    )
    meta_path.write_text(
        json.dumps(
            {
                "fusion_alpha": 0.65,
                "temperature": 1.0,
                "active_by_default": active_by_default,
                "verified_benchmark_precision_pct": verified_precision_pct,
            }
        ),
        encoding="utf-8",
    )


def test_ecovision_5c_head_numpy_inference_and_benchmark_reader(tmp_path: Path) -> None:
    npz_path = tmp_path / "head.npz"
    meta_path = tmp_path / "head.meta.json"
    _save_dummy_5c_head(npz_path, meta_path, preferred_idx=4, verified_precision_pct=91.42)

    head = EcoVision5CHead(npz_path, meta_path=meta_path)
    assert head.embedding_dim == EMBEDDING_DIM
    assert head.fusion_alpha == pytest.approx(0.65)
    assert head.active_by_default is True

    emb = np.ones(EMBEDDING_DIM, dtype=np.float32)
    probs = head.predict_probs(emb)
    assert probs is not None
    assert set(probs.keys()) == set(ECOVISION_5C_ORDER)
    assert sum(probs.values()) == pytest.approx(1.0, abs=1e-5)
    assert probs["non_recyclable"] > 0.90

    # Wrong dimension returns None safely
    assert head.predict_probs(np.ones(128, dtype=np.float32)) is None

    # Verified benchmark precision reader respects active_by_default
    assert read_verified_benchmark_precision(meta_path, default_pct=84.85) == 91.42

    _save_dummy_5c_head(npz_path, meta_path, active_by_default=False, verified_precision_pct=91.42)
    assert read_verified_benchmark_precision(meta_path, default_pct=84.85) == 84.85


def test_prototype_memory_v2_deep_768d_matching_persistence_and_purge(tmp_path: Path) -> None:
    proto_path = tmp_path / "prototypes.json"
    mem = PrototypeMemory(proto_path, min_embedding_similarity=0.86)

    crop_a = np.full((96, 96, 3), (40, 140, 220), dtype=np.uint8)
    crop_b = np.full((96, 96, 3), (220, 60, 40), dtype=np.uint8)

    rng = np.random.default_rng(42)
    emb_a = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    emb_a /= np.linalg.norm(emb_a)
    emb_b = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    emb_b /= np.linalg.norm(emb_b)

    assert mem.upsert_from_bgr(
        item_id=10,
        crop_bgr=crop_a,
        category_id="non_recyclable",
        item_label_es="Bolsa de botana",
        is_demo=False,
        embedding_768=emb_a,
    )
    assert mem.upsert_from_bgr(
        item_id=11,
        crop_bgr=crop_b,
        category_id="plastic_pet",
        item_label_es="Botella demo",
        is_demo=True,
        embedding_768=emb_b,
    )
    assert mem.count("all") == 2
    assert mem.count_deep("all") == 2
    assert mem.count_deep("real_only") == 1

    # Reload from disk in a fresh PrototypeMemory instance (v2.0.0 schema persistence)
    reloaded = PrototypeMemory(proto_path, min_embedding_similarity=0.86)
    noisy_emb_a = emb_a + rng.normal(0.0, 0.012, size=EMBEDDING_DIM).astype(np.float32)
    hit = reloaded.match_embedding(noisy_emb_a)
    assert hit is not None
    assert hit.item_id == 10
    assert hit.category_id == "non_recyclable"
    assert hit.match_mode == "deep_768d"
    assert hit.similarity >= 0.86

    # Orthogonal embedding does not match
    unrelated = rng.standard_normal(EMBEDDING_DIM).astype(np.float32)
    assert reloaded.match_embedding(unrelated) is None

    # Selective demo purge preserves real 768-D prototype
    removed = reloaded.purge(demo_only=True)
    assert removed == 1
    assert reloaded.count_deep("all") == 1
    assert reloaded.match_embedding(noisy_emb_a) is not None
    assert reloaded.match_embedding(emb_b) is None


def test_active_learning_review_injects_embedding_extractor(tmp_path: Path) -> None:
    from app.services.active_learning_service import review_item
    from app.db.init_db import init_db
    from app.db.models import ActiveLearningItem
    from app.db.session import build_engine
    from app.schemas.active_learning import ActiveLearningReviewPatch
    from sqlmodel import Session

    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    engine = build_engine(f"sqlite:///{(tmp_path / 'al_deep.db').as_posix()}")
    init_db(engine, rules)

    images_dir = tmp_path / "images"
    images_dir.mkdir()
    crop_file = "crop_20261210_abcdef12.jpg"
    img = np.full((96, 96, 3), (80, 120, 200), dtype=np.uint8)
    cv2.imwrite(str(images_dir / crop_file), img)

    proto_path = tmp_path / "prototypes.json"
    fixed_emb = np.ones(EMBEDDING_DIM, dtype=np.float32)
    fixed_emb /= np.linalg.norm(fixed_emb)

    try:
        with Session(engine) as session:
            item = ActiveLearningItem(
                crop_filename=crop_file,
                original_category_id="plastic_pet",
                original_confidence=0.52,
                corrected_category_id="non_recyclable",
                bbox_normalized_json='{"x1":0.2,"y1":0.2,"x2":0.6,"y2":0.6}',
                frame_resolution="640x480",
                status="pending",
                is_demo=False,
            )
            session.add(item)
            session.commit()
            session.refresh(item)
            assert item.id is not None

            review_item(
                session,
                rules,
                item.id,
                ActiveLearningReviewPatch(status="verified"),
                images_dir=images_dir,
                prototypes_path=proto_path,
                embedding_extractor=lambda _bgr: fixed_emb,
            )

        mem = PrototypeMemory(proto_path)
        assert mem.count_deep("real_only") == 1
        hit = mem.match_embedding(fixed_emb)
        assert hit is not None
        assert hit.category_id == "non_recyclable"
        assert hit.match_mode == "deep_768d"
    finally:
        engine.dispose()


def test_real_dual_output_siglip2_onnx_smoke(tmp_path: Path) -> None:
    """Verify the local Dual-Output ONNX artifact emits both logits[10] and embedding[768]."""
    onnx_path = BACKEND_DIR / "weights" / "ecovision_material_cls_fp32.onnx"
    if not onnx_path.exists():
        pytest.skip("Stage-2 ONNX artifact not present in this environment")

    from app.vision.material_classifier import Stage2MaterialClassifier

    rules = load_waste_rules(BACKEND_DIR / "config" / "waste_rules.json")
    clf = Stage2MaterialClassifier(
        onnx_path,
        rules,
        cpu_threads=2,
        cache_ttl_ms=0,
        async_refresh=False,
        ecovision_head_enabled=False,
    )
    try:
        assert clf.supports_embeddings is True
        img = np.full((160, 160, 3), (120, 140, 180), dtype=np.uint8)
        emb = clf.extract_embedding_bgr(img)
        assert emb is not None
        assert emb.shape == (EMBEDDING_DIM,)
        assert abs(float(np.linalg.norm(emb)) - 1.0) < 1e-3
    finally:
        clf.close()
