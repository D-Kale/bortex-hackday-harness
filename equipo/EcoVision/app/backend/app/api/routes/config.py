from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_rules
from app.schemas.rules import WasteRulesConfig

router = APIRouter(prefix="/api/config", tags=["config"])


@router.get("/waste-rules", response_model=WasteRulesConfig)
def get_waste_rules(
    rules: WasteRulesConfig = Depends(get_rules),
) -> WasteRulesConfig:
    """Return the validated Single Source of Truth waste taxonomy and rules."""
    return rules
