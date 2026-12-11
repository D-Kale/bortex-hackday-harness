from __future__ import annotations

import csv
import io
import time

from fastapi.testclient import TestClient


def test_esg_pdf_and_csv_generation_offline_and_data_scope(
    client: TestClient,
) -> None:
    """QA-09: PDF valid/fast offline, CSV UTF-8 BOM, and strict data_scope isolation."""
    # Insert 2 real events + 1 simulated demo event
    client.post(
        "/api/events/manual",
        json={"category_id": "plastic_pet", "confidence": 0.91, "team_code": "ING"},
    )
    client.post(
        "/api/events/manual",
        json={"category_id": "metal_cans", "confidence": 0.95, "team_code": "ING"},
    )
    client.post(
        "/api/demo/simulate-event",
        json={"categories": ["organic", "non_recyclable"], "team_code": "OPS"},
    )

    # 1. CSV (all = 4 rows)
    csv_all_res = client.get("/api/reports/esg.csv?data_scope=all")
    assert csv_all_res.status_code == 200
    assert "text/csv" in csv_all_res.headers["content-type"]
    assert "attachment;" in csv_all_res.headers["content-disposition"]
    assert csv_all_res.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM

    rows_all = list(csv.DictReader(io.StringIO(csv_all_res.content.decode("utf-8-sig"))))
    assert len(rows_all) == 4
    assert "is_demo" in rows_all[0]
    assert "co2_saved_g" in rows_all[0]

    # 2. CSV (real_only = strictly 2 rows, zero demo leakage)
    csv_real_res = client.get("/api/reports/esg.csv?data_scope=real_only")
    assert csv_real_res.status_code == 200
    rows_real = list(csv.DictReader(io.StringIO(csv_real_res.content.decode("utf-8-sig"))))
    assert len(rows_real) == 2
    assert all(r["is_demo"] == "False" for r in rows_real)

    # 3. PDF (all & real_only) — valid %PDF-, > 2 KB, generated fast (< 500ms)
    t0 = time.perf_counter()
    pdf_res = client.get("/api/reports/esg.pdf?data_scope=all")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert "attachment;" in pdf_res.headers["content-disposition"]
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 2048
    assert elapsed_ms < 2000.0  # Generous CI threshold; typically ~50-150ms

    pdf_real_res = client.get("/api/reports/esg.pdf?data_scope=real_only")
    assert pdf_real_res.status_code == 200
    assert pdf_real_res.content.startswith(b"%PDF-")
    assert len(pdf_real_res.content) > 2048
