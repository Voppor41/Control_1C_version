"""Отчёты для администратора и руководителя отдела сопровождения."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from starlette.concurrency import run_in_threadpool

from src.api.deps import Db, ReportUser
from src.api.schemas import OutdatedReport, UpdatedClientsReport, UpdatesReport
from src.services.catalog import get_client
from src.services.checks import outdated_report
from src.services.report_workbooks import report_workbook
from src.services.reports import updated_clients_report, updates_summary

router = APIRouter(prefix="/reports", tags=["reports"])
ReportFormat = Annotated[Literal["json", "xlsx"], Query(alias="format")]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
XLSX_RESPONSE = {200: {"content": {XLSX_MIME: {"schema": {"type": "string", "format": "binary"}}}}}


def _validate_period(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="Invalid report date range")


async def _xlsx(report: UpdatesReport | UpdatedClientsReport | OutdatedReport, filename: str, q: str | None) -> Response:
    return Response(
        await run_in_threadpool(report_workbook, report, q),
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}.xlsx"'},
    )


@router.get(
    "/updated-clients", response_model=UpdatedClientsReport, responses=XLSX_RESPONSE,
    summary="5.1 Clients whose configurations were updated",
)
async def updated_clients(
    _actor: ReportUser,
    session: Db,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(default=None, max_length=255),
    export_format: ReportFormat = "json",
) -> UpdatedClientsReport | Response:
    """Кто уже обновлён и с какой версии на какую."""
    _validate_period(date_from, date_to)
    report = await updated_clients_report(session, date_from=date_from, date_to=date_to, q=q)
    return await _xlsx(report, "updated-clients", q) if export_format == "xlsx" else report


@router.get(
    "/updates", response_model=UpdatesReport, responses=XLSX_RESPONSE, summary="5.2 Completed and planned updates",
)
async def updates(
    _actor: ReportUser,
    session: Db,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(default=None, max_length=255),
    export_format: ReportFormat = "json",
) -> UpdatesReport | Response:
    """Сколько заявок запланировано и сколько выполнено, плюс сами строки."""
    _validate_period(date_from, date_to)
    report = await updates_summary(session, date_from=date_from, date_to=date_to, q=q)
    return await _xlsx(report, "updates-plan-actual", q) if export_format == "xlsx" else report


@router.get(
    "/outdated-clients", response_model=OutdatedReport, responses=XLSX_RESPONSE,
    summary="Clients with outdated configurations",
)
async def outdated_clients(
    _actor: ReportUser,
    session: Db,
    date_from: date | None = None,
    date_to: date | None = None,
    q: str | None = Query(default=None, max_length=255),
    client_id: UUID | None = None,
    export_format: ReportFormat = "json",
) -> OutdatedReport | Response:
    """Текущее отставание или отставание, зафиксированное проверками за период."""
    _validate_period(date_from, date_to)
    if client_id is not None:
        await get_client(session, client_id)
    report = await outdated_report(session, q=q, client_id=client_id, date_from=date_from, date_to=date_to)
    return await _xlsx(report, "outdated-clients", q) if export_format == "xlsx" else report
