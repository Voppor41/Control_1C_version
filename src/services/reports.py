"""Отчёты руководителя: план по первой назначенной дате и история выполненных обновлений."""

from datetime import date

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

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
    UpdateStatus,
)
from src.services.common import like_pattern, report_timestamp_bounds


def _completion_in_period(date_from: date | None, date_to: date | None):
    completed_at = ScheduledUpdate.completed_at
    return and_(
        ScheduledUpdate.status == UpdateStatus.COMPLETED,
        completed_at.is_not(None),
        *report_timestamp_bounds(completed_at, date_from, date_to),
    )


async def updated_clients_report(
    session: AsyncSession,
    *,
    date_from: date | None,
    date_to: date | None,
    q: str | None,
) -> UpdatedClientsReport:
    """Отчёт 5.1: клиенты с выполненными обновлениями и версии «с» и «на»."""
    stmt = (
        select(ScheduledUpdate)
        .join(Client, Client.id == ScheduledUpdate.client_id)
        .where(_completion_in_period(date_from, date_to))
        .options(
            selectinload(ScheduledUpdate.client),
            selectinload(ScheduledUpdate.client_configuration).selectinload(ClientConfiguration.configuration),
            selectinload(ScheduledUpdate.source_version),
            selectinload(ScheduledUpdate.target_version),
            selectinload(ScheduledUpdate.assigned_specialist),
        )
        .order_by(ScheduledUpdate.completed_at.desc())
    )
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
                scheduled_date=row.scheduled_date,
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
    """Считает записи в плане независимо от их текущего статуса."""
    plan_date = ScheduledUpdate.initial_scheduled_date
    plan_conditions = [plan_date.is_not(None)]
    if date_from is not None:
        plan_conditions.append(plan_date >= date_from)
    if date_to is not None:
        plan_conditions.append(plan_date <= date_to)
    in_plan = and_(*plan_conditions)
    in_fact = _completion_in_period(date_from, date_to)
    stmt = (
        select(ScheduledUpdate, in_plan, in_fact)
        .join(Client, Client.id == ScheduledUpdate.client_id)
        .where(or_(in_plan, in_fact))
        .options(
            selectinload(ScheduledUpdate.client),
            selectinload(ScheduledUpdate.client_configuration).selectinload(ClientConfiguration.configuration),
        )
        .order_by(ScheduledUpdate.created_at, ScheduledUpdate.id)
    )
    if q and q.strip():
        stmt = stmt.where(Client.company_name.ilike(like_pattern(q.strip()), escape="\\"))
    scheduled: list[UpdateBrief] = []
    completed: list[UpdateBrief] = []
    for row, counts_as_planned, counts_as_completed in (await session.execute(stmt)).all():
        brief = update_brief(row)
        if counts_as_planned:
            scheduled.append(brief)
        if counts_as_completed:
            completed.append(brief)
    scheduled.sort(key=lambda item: item.initial_scheduled_date or date.min)
    completed.sort(key=lambda item: item.completed_at.timestamp() if item.completed_at else float("-inf"), reverse=True)
    return UpdatesReport(
        date_from=date_from,
        date_to=date_to,
        scheduled_count=len(scheduled),
        completed_count=len(completed),
        scheduled=scheduled,
        completed=completed,
    )
