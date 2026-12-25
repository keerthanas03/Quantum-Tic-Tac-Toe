"""REST API router for Analytics Dashboard and Quantum Experiment Reports."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from analytics_service import AnalyticsService, ReportNotFoundError
from backend.routers.dependencies import get_analytics_service, get_player_id
from backend.schemas import (
    AnalyticsDashboardResponse,
    ExperimentReportResponse,
    ReportExperimentListResponse,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Experiment Reports"])


def _safe_filename(raw_name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("_")
    return cleaned[:48] or "experiment_report"


@router.get("/dashboard", response_model=AnalyticsDashboardResponse)
def get_analytics_dashboard(
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    analytics: AnalyticsService = Depends(get_analytics_service),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Return persistent player-isolated analytics with optional date filtering."""
    try:
        return analytics.get_dashboard(
            player_id=player_id,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports", response_model=ReportExperimentListResponse)
def list_experiment_reports(
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    analytics: AnalyticsService = Depends(get_analytics_service),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """List saved experiments available for detailed report generation."""
    try:
        return analytics.list_report_experiments(
            player_id=player_id,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports/{experiment_id}", response_model=ExperimentReportResponse)
def get_experiment_report(
    experiment_id: str,
    analytics: AnalyticsService = Depends(get_analytics_service),
    player_id: str = Depends(get_player_id),
) -> dict[str, Any]:
    """Generate a full Quantum Experiment Report from real persisted execution data."""
    try:
        return analytics.generate_experiment_report(
            experiment_id=experiment_id,
            player_id=player_id,
        )
    except ReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reports/{experiment_id}/export")
def export_experiment_report(
    experiment_id: str,
    format: str = Query(default="csv", pattern="^(csv|pdf)$"),
    analytics: AnalyticsService = Depends(get_analytics_service),
    player_id: str = Depends(get_player_id),
) -> Response:
    """Export an experiment report as downloadable CSV or PDF."""
    try:
        report = analytics.generate_experiment_report(
            experiment_id=experiment_id,
            player_id=player_id,
        )
        base_name = _safe_filename(report["name"])
        if format == "csv":
            csv_text = analytics.export_experiment_report_csv(
                experiment_id=experiment_id,
                player_id=player_id,
            )
            return Response(
                content=csv_text.encode("utf-8"),
                media_type="text/csv; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{base_name}_report.csv"'
                },
            )

        pdf_bytes = analytics.export_experiment_report_pdf(
            experiment_id=experiment_id,
            player_id=player_id,
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{base_name}_report.pdf"'
            },
        )
    except ReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
