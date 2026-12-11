from __future__ import annotations

import json
import logging
from pathlib import Path

from app.schemas.rules import WasteCategoryId, WasteCategoryRule, WasteRulesConfig

logger = logging.getLogger(__name__)


class WasteRulesLoadError(RuntimeError):
    """Raised when waste_rules.json is missing, malformed, or fails validation."""


def load_waste_rules(path: Path) -> WasteRulesConfig:
    """Load and strictly validate the Single Source of Truth waste_rules.json."""
    if not path.exists():
        raise WasteRulesLoadError(f"Waste rules file not found at: {path}")

    try:
        raw_text = path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise WasteRulesLoadError(
            f"Failed to read or parse waste_rules.json at {path}: {exc}"
        ) from exc

    try:
        rules = WasteRulesConfig.model_validate(data)
    except Exception as exc:
        raise WasteRulesLoadError(
            f"waste_rules.json failed schema validation at {path}: {exc}"
        ) from exc

    logger.info(
        "Loaded waste_rules.json v%s (%d categories) from %s",
        rules.schema_version,
        len(rules.categories),
        path,
    )
    return rules


def get_category_map(rules: WasteRulesConfig) -> dict[WasteCategoryId, WasteCategoryRule]:
    """Build an O(1) lookup dictionary keyed by WasteCategoryId."""
    return {category.id: category for category in rules.categories}
