from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlmodel import Session

from app.api.deps import get_app_settings, get_rules, get_session
from app.core.config import Settings
from app.schemas.analytics import DataScope
from app.schemas.rules import WasteRulesConfig
from app.services.report_service import generate_esg_csv, generate_esg_pdf
from app.vision.prototype_memory import count_stored_prototypes

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/esg.csv")
def download_esg_csv(
    data_scope: DataScope = Query(default="all"),
    hours: int = Query(default=168, ge=1, le=720),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
) -> Response:
    csv_bytes = generate_esg_csv(
        session, rules, data_scope=data_scope, hours=hours
    )
    date_slug = datetime.now(timezone.utc).strftime("%Y%m%d")
    filename = f"ecovision_esg_report_{date_slug}.csv"
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/esg.pdf")
def download_esg_pdf(
    data_scope: DataScope = Query(default="all"),
    hours: int = Query(default=168, ge=1, le=720),
    session: Session = Depends(get_session),
    rules: WasteRulesConfig = Depends(get_rules),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    from app.vision.ecovision_5c_head import read_verified_benchmark_precision

    proto_count = count_stored_prototypes(
        settings.resolved_active_learning_prototypes_path,
        data_scope=data_scope,
    )
    bench_pct = (
        read_verified_benchmark_precision(
            settings.resolved_stage2_ecovision_head_path.with_suffix(".meta.json")
        )
        if settings.stage2_ecovision_head_enabled
        else 84.85
    )
    pdf_bytes = generate_esg_pdf(
        session,
        rules,
        data_scope=data_scope,
        hours=hours,
        active_prototypes_count=proto_count,
        empirical_benchmark_precision_pct=bench_pct,
    )
    date_slug = datetime.now(timezone.utc).strftime("%Y%m%d")
    filename = f"ecovision_esg_report_{date_slug}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
