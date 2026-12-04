"""Отчёты руководителя: обновлённые клиенты, план против факта и устаревшие конфигурации."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, cast, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.sqltypes import Date

from src.api.schemas import (
    UpdateBrief,
    UpdatedClientReport,
    UpdatedClientsReport,
    UpdatedConfigurationReport,
    UpdatesReport,
)
from src.api.serializers import update_brief
from src.data.models import (
    Client,
    ClientConfiguration,
    ScheduledUpdate,
    UpdateSlot,
    UpdateStatus,
)
from src.services.common import like_pattern

# Ещё не сделано и не отменено. in_progress тоже «в плане»: работа начата, но отчёт факта — только completed.
PLANNED = (UpdateStatus.REQUESTED, UpdateStatus.SCHEDULED, UpdateStatus.IN_PROGRESS)
REPORT_TIMEZONE = ZoneInfo("Europe/Moscow")


def _completed_bounds(date_from: date | None, date_to: date | None) -> list:
    """Границы календарных суток по московскому времени."""
    conds = []
    if date_from is not None:
        conds.append(
            ScheduledUpdate.completed_at
            >= datetime.combine(date_from, time.min, tzinfo=REPORT_TIMEZONE)
        )
    if date_to is not None:
        conds.append(
            ScheduledUpdate.completed_at
            <= datetime.combine(date_to, time.max, tzinfo=REPORT_TIMEZONE)
        )
    return conds


def _date_range(column, date_from: date | None, date_to: date | None):
    conditions = []
    if date_from is not None:
        conditions.append(column >= date_from)
    if date_to is not None:
        conditions.append(column <= date_to)
    return and_(true(), *conditions)


async def updated_clients_report(
    session: AsyncSession,
    *,
    date_from: date | None,
    date_to: date | None,
    q: str | None,
) -> UpdatedClientsReport:
    """Отчёт 5.1: клиенты с выполненными заявками и версии «с» и «на»."""
    stmt = (
        select(ScheduledUpdate)
        .join(Client, Client.id == ScheduledUpdate.client_id)
        .where(ScheduledUpdate.status == UpdateStatus.COMPLETED)
        .options(
            selectinload(ScheduledUpdate.client),
            selectinload(ScheduledUpdate.client_configuration).selectinload(ClientConfiguration.configuration),
            selectinload(ScheduledUpdate.source_version),
            selectinload(ScheduledUpdate.target_version),
            selectinload(ScheduledUpdate.assigned_specialist),
        )
        .order_by(ScheduledUpdate.completed_at.desc())
    )
    for cond in _completed_bounds(date_from, date_to):
        stmt = stmt.where(cond)
    if q and q.strip():
        stmt = stmt.where(Client.company_name.ilike(like_pattern(q.strip()), escape="\\"))
    rows = list((await session.scalars(stmt)).unique().all())
    grouped: dict = {}
    for row in rows:
        bucket = grouped.get(row.client_id)
        if bucket is None:
            bucket = UpdatedClientReport(
                client_id=row.client_id,
                company_name=row.client.company_name,
                updates=[],
            )
            grouped[row.client_id] = bucket
        bucket.updates.append(
            UpdatedConfigurationReport(
                scheduled_update_id=row.id,
                client_configuration_id=row.client_configuration_id,
                configuration_name=row.client_configuration.configuration.name,
                source_version=row.source_version.version if row.source_version is not None else None,
                target_version=row.target_version.version if row.target_version is not None else None,
                completed_at=row.completed_at,
                assigned_specialist_name=(
                    row.assigned_specialist.full_name if row.assigned_specialist is not None else None
                ),
            )
        )
    return UpdatedClientsReport(
        date_from=date_from,
        date_to=date_to,
        total_clients=len(grouped),
        total_updates=len(rows),
        clients=list(grouped.values()),
    )


async def updates_summary(
    session: AsyncSession,
    *,
    date_from: date | None,
    date_to: date | None,
    q: str | None,
) -> UpdatesReport:
    """Отчёт 5.2. Назначения по дате слота, фактическое выполнение по дате завершения."""
    created_date = cast(func.timezone(REPORT_TIMEZONE.key, ScheduledUpdate.created_at), Date)
    completed_date = cast(func.timezone(REPORT_TIMEZONE.key, ScheduledUpdate.completed_at), Date)
    status_date = case(
        (ScheduledUpdate.status == UpdateStatus.COMPLETED, completed_date),
        else_=func.coalesce(UpdateSlot.slot_date, created_date),
    )
    in_status_period = _date_range(status_date, date_from, date_to)
    in_schedule_period = and_(
        UpdateSlot.id.is_not(None),
        _date_range(UpdateSlot.slot_date, date_from, date_to),
    )
    stmt = (
        select(ScheduledUpdate, in_status_period, in_schedule_period)
        .join(Client, Client.id == ScheduledUpdate.client_id)
        .outerjoin(UpdateSlot, UpdateSlot.id == ScheduledUpdate.slot_id)
        .where(or_(in_status_period, in_schedule_period))
        .options(
            selectinload(ScheduledUpdate.client),
            selectinload(ScheduledUpdate.client_configuration).selectinload(ClientConfiguration.configuration),
            selectinload(ScheduledUpdate.slot),
        )
        .order_by(ScheduledUpdate.created_at.desc())
    )
    if q and q.strip():
        stmt = stmt.where(Client.company_name.ilike(like_pattern(q.strip()), escape="\\"))
    rows = (await session.execute(stmt)).all()
    by_status = {status.value: 0 for status in UpdateStatus}
    planned: list[UpdateBrief] = []
    scheduled: list[UpdateBrief] = []
    completed: list[UpdateBrief] = []
    for row, in_status, in_schedule in rows:
        brief = update_brief(row)
        if in_schedule:
            scheduled.append(brief)
        if not in_status:
            continue
        by_status[row.status.value] = by_status.get(row.status.value, 0) + 1
        if row.status == UpdateStatus.COMPLETED:
            completed.append(brief)
        elif row.status in PLANNED:
            planned.append(brief)
    planned.sort(key=lambda item: (item.slot_date is None, item.slot_date or date.min, item.created_at))
    scheduled.sort(key=lambda item: (item.slot_date or date.min, item.created_at))
    completed.sort(key=lambda item: item.completed_at or item.created_at, reverse=True)
    return UpdatesReport(
        date_from=date_from,
        date_to=date_to,
        planned_count=sum(by_status[status.value] for status in PLANNED),
        scheduled_count=len(scheduled),
        completed_count=by_status[UpdateStatus.COMPLETED.value],
        cancelled_count=by_status[UpdateStatus.CANCELLED.value],
        by_status=by_status,
        planned=planned,
        scheduled=scheduled,
        completed=completed,
    )
