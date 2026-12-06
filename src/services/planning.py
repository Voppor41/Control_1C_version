"""Запись на календарную дату и переходы статуса обновлений."""

from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.data.models import (
    Account,
    ClientConfiguration,
    ConfigurationVersion,
    NotificationType,
    RoleCode,
    ScheduledUpdate,
    UpdateStatus,
    UpdateStatusHistory,
)
from src.services.accounts import author_ids
from src.services.catalog import get_current_version, get_installation
from src.services.common import REPORT_TIMEZONE, actor_role, flush_session
from src.services.notifications import notify_client_users

# Пока заявка в одном из этих статусов, вторую на ту же установку не создаём.
OPEN_STATUSES = (
    UpdateStatus.REQUESTED,
    UpdateStatus.SCHEDULED,
    UpdateStatus.IN_PROGRESS,
)

# Завершённую и отменённую заявку дальше не двигаем.
# Старую заявку без даты можно назначить через assign_date.
ALLOWED_TRANSITIONS = {
    UpdateStatus.REQUESTED: {UpdateStatus.CANCELLED},
    UpdateStatus.SCHEDULED: {UpdateStatus.IN_PROGRESS, UpdateStatus.CANCELLED},
    UpdateStatus.IN_PROGRESS: {UpdateStatus.COMPLETED, UpdateStatus.CANCELLED},
    UpdateStatus.COMPLETED: set(),
    UpdateStatus.CANCELLED: set(),
}

WRITERS = {RoleCode.ADMIN, RoleCode.SPECIALIST}


def update_options(*, with_history: bool = False):
    """Связи заявки. with_history=True добавляет цепочку статусов и автора каждой смены."""
    options = [
        selectinload(ScheduledUpdate.client),
        selectinload(ScheduledUpdate.client_configuration).selectinload(ClientConfiguration.configuration),
        selectinload(ScheduledUpdate.client_configuration).selectinload(ClientConfiguration.installed_version),
        selectinload(ScheduledUpdate.source_version),
        selectinload(ScheduledUpdate.target_version),
        selectinload(ScheduledUpdate.requested_by_employee),
        selectinload(ScheduledUpdate.requested_by_client_user),
        selectinload(ScheduledUpdate.assigned_specialist),
    ]
    if with_history:
        options.append(
            selectinload(ScheduledUpdate.status_history).selectinload(UpdateStatusHistory.changed_by_employee)
        )
        options.append(
            selectinload(ScheduledUpdate.status_history).selectinload(
                UpdateStatusHistory.changed_by_client_user
            )
        )
    return options


async def get_scheduled_update(
    session: AsyncSession,
    update_id: UUID,
    *,
    with_history: bool = False,
    lock: bool = False,
) -> ScheduledUpdate:
    """Заявка по id. populate_existing обновляет уже лежащий в сессии объект."""
    stmt = (
        select(ScheduledUpdate)
        .where(ScheduledUpdate.id == update_id)
        .options(*update_options(with_history=with_history))
        .execution_options(populate_existing=True)
    )
    if lock:
        stmt = stmt.with_for_update()
    row = await session.scalar(stmt)
    if row is None:
        raise HTTPException(status_code=404, detail="Scheduled update not found")
    return row


def _validate_date(scheduled_date: date) -> None:
    if scheduled_date < datetime.now(REPORT_TIMEZONE).date():
        raise HTTPException(status_code=422, detail="Update date is in the past")


def add_history(
    session: AsyncSession,
    *,
    update: ScheduledUpdate,
    old_status: UpdateStatus | None,
    new_status: UpdateStatus,
    comment: str | None,
    actor: Account,
) -> None:
    """Добавляет строку истории, не трогая уже загруженную коллекцию (иначе ленивая подгрузка в async)."""
    employee_id, client_user_id = author_ids(actor)
    session.add(
        UpdateStatusHistory(
            old_status=old_status,
            new_status=new_status,
            comment=comment,
            scheduled_update_id=update.id,
            changed_by_employee_id=employee_id,
            changed_by_client_user_id=client_user_id,
        )
    )


async def _notify_status(
    session: AsyncSession,
    update: ScheduledUpdate,
    kind: NotificationType,
    actor: Account,
) -> None:
    """Письмо клиенту о дате, выполнении или отмене. Смена на in_progress письмом не сопровождается."""
    installation = update.client_configuration
    config_name = installation.configuration.name
    if kind == NotificationType.UPDATE_SCHEDULED and update.scheduled_date is not None:
        title = "Обновление запланировано"
        message = f"Обновление «{config_name}» запланировано на {update.scheduled_date:%d.%m.%Y}."
    elif kind == NotificationType.UPDATE_COMPLETED:
        version = update.target_version.version if update.target_version is not None else ""
        title = "Обновление выполнено"
        message = f"Обновление «{config_name}» выполнено. Установлена версия {version}."
    elif kind == NotificationType.UPDATE_CANCELLED:
        title = "Обновление отменено"
        message = f"Запланированное обновление «{config_name}» отменено."
    else:
        return
    await notify_client_users(
        session,
        client_id=update.client_id,
        type=kind,
        title=title,
        message=message,
        created_by=actor,
        client_configuration_id=update.client_configuration_id,
        scheduled_update_id=update.id,
        strict=False,
    )


async def create_scheduled_update(
    session: AsyncSession,
    *,
    actor: Account,
    client_configuration_id: UUID,
    scheduled_date: date,
    comment: str | None,
) -> ScheduledUpdate:
    """Создаёт запись на дату и блокирует установку на время проверки дубликатов."""
    if actor_role(actor) not in WRITERS:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    _validate_date(scheduled_date)
    installation = await get_installation(session, client_configuration_id, lock=True)
    open_update = await session.scalar(
        select(ScheduledUpdate.id).where(
            ScheduledUpdate.client_configuration_id == installation.id,
            ScheduledUpdate.status.in_(OPEN_STATUSES),
        )
    )
    if open_update is not None:
        raise HTTPException(
            status_code=409,
            detail="An open update already exists for this configuration",
        )
    # Цель фиксируем сейчас: это актуальный релиз каталога, а не «какой появится позже».
    current = await get_current_version(session, installation.configuration_id)
    if current is None:
        raise HTTPException(status_code=422, detail="Configuration has no current version")

    status = UpdateStatus.SCHEDULED
    employee_id, client_user_id = author_ids(actor)
    row = ScheduledUpdate(
        status=status,
        comment=comment,
        client_id=installation.client_id,
        client_configuration_id=installation.id,
        source_version_id=installation.installed_version_id,
        target_version_id=current.id,
        scheduled_date=scheduled_date,
        initial_scheduled_date=scheduled_date,
        requested_by_employee_id=employee_id,
        requested_by_client_user_id=client_user_id,
        assigned_specialist_id=installation.client.responsible_employee_id or actor.id,
    )
    session.add(row)
    await flush_session(session)
    add_history(
        session,
        update=row,
        old_status=None,
        new_status=status,
        comment=comment,
        actor=actor,
    )
    await flush_session(session)
    loaded = await get_scheduled_update(session, row.id)
    await _notify_status(session, loaded, NotificationType.UPDATE_SCHEDULED, actor)
    return row


async def assign_date(
    session: AsyncSession,
    update: ScheduledUpdate,
    *,
    actor: Account,
    scheduled_date: date,
    comment: str | None = None,
) -> None:
    """Назначает или переносит дату, сохраняя первоначальный план для отчёта."""
    if actor_role(actor) not in WRITERS:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if update.status not in (UpdateStatus.REQUESTED, UpdateStatus.SCHEDULED):
        raise HTTPException(status_code=409, detail="The date can no longer be changed")
    old_status = update.status
    changed = update.scheduled_date != scheduled_date
    if changed:
        _validate_date(scheduled_date)
    update.scheduled_date = scheduled_date
    if update.initial_scheduled_date is None:
        update.initial_scheduled_date = scheduled_date
    update.status = UpdateStatus.SCHEDULED
    if comment is not None:
        update.comment = comment
    if old_status != UpdateStatus.SCHEDULED:
        add_history(
            session, update=update, old_status=old_status, new_status=update.status, comment=comment, actor=actor,
        )
    await flush_session(session)
    if changed or old_status != UpdateStatus.SCHEDULED:
        await _notify_status(session, update, NotificationType.UPDATE_SCHEDULED, actor)


async def _apply_completion(session: AsyncSession, update: ScheduledUpdate) -> None:
    """Ставит на установку целевой релиз и запоминает, с какой версии ушли."""
    installation = update.client_configuration
    target = update.target_version
    if target is None and update.target_version_id is not None:
        target = await session.get(ConfigurationVersion, update.target_version_id)
    if target is None:
        target = await get_current_version(session, installation.configuration_id)
        if target is None:
            raise HTTPException(status_code=422, detail="No current version is available to install")
        update.target_version_id = target.id
    if update.source_version_id is None:
        # Фиксируем, с какой версии ушли, до того как подменим установленный релиз.
        update.source_version_id = installation.installed_version_id
    installation.installed_version_id = target.id
    update.completed_at = datetime.now(timezone.utc)
    update.target_version = target


async def change_status(
    session: AsyncSession,
    update: ScheduledUpdate,
    *,
    actor: Account,
    new_status: UpdateStatus,
    comment: str | None,
) -> None:
    """Переход по таблице ALLOWED_TRANSITIONS. Завершение вызывает _apply_completion."""
    if actor_role(actor) not in WRITERS:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    old = update.status
    if new_status == old:
        raise HTTPException(status_code=422, detail="Status is unchanged")
    if new_status not in ALLOWED_TRANSITIONS[old]:
        raise HTTPException(
            status_code=409,
            detail=f"Transition {old.value} -> {new_status.value} is not allowed",
        )
    if new_status == UpdateStatus.COMPLETED:
        await _apply_completion(session, update)
    if comment is not None:
        update.comment = comment
    update.status = new_status
    add_history(
        session,
        update=update,
        old_status=old,
        new_status=new_status,
        comment=comment,
        actor=actor,
    )
    await flush_session(session)
    if new_status == UpdateStatus.COMPLETED:
        await _notify_status(session, update, NotificationType.UPDATE_COMPLETED, actor)
    elif new_status == UpdateStatus.CANCELLED:
        await _notify_status(session, update, NotificationType.UPDATE_CANCELLED, actor)
