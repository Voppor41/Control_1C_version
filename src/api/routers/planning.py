"""Запись клиентов на обновление по календарной дате."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from src.api.deps import Db, PageDep, StaffUser, WriterUser
from src.api.schemas import Page, ScheduledUpdateCreate, ScheduledUpdateDetail, ScheduledUpdatePatch, ScheduledUpdateRead, StatusChange
from src.api.serializers import scheduled_update_detail, scheduled_update_read
from src.data.models import Client, ScheduledUpdate, UpdateStatus
from src.services.common import commit_session, count_rows, like_pattern
from src.services.planning import assign_date, change_status, create_scheduled_update, get_scheduled_update, update_options

updates = APIRouter(prefix="/scheduled-updates", tags=["planning"])


def _update_filters(stmt, *, status, client_id, date_from, date_to, assigned_specialist_id, q):
    """Фильтры списка заявок: статус, клиент, специалист, назначенная дата, подстрока названия."""
    stmt = stmt.join(Client, Client.id == ScheduledUpdate.client_id)
    if status is not None:
        stmt = stmt.where(ScheduledUpdate.status == status)
    if client_id is not None:
        stmt = stmt.where(ScheduledUpdate.client_id == client_id)
    if assigned_specialist_id is not None:
        stmt = stmt.where(ScheduledUpdate.assigned_specialist_id == assigned_specialist_id)
    if q and q.strip():
        stmt = stmt.where(Client.company_name.ilike(like_pattern(q.strip()), escape="\\"))
    if date_from is not None:
        stmt = stmt.where(ScheduledUpdate.scheduled_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(ScheduledUpdate.scheduled_date <= date_to)
    return stmt


@updates.post("", response_model=ScheduledUpdateDetail, status_code=201, summary="4.2 Schedule an update")
async def create_update(payload: ScheduledUpdateCreate, actor: WriterUser, session: Db) -> ScheduledUpdateDetail:
    """Администратор или специалист записывает клиента на обновление."""
    row = await create_scheduled_update(
        session,
        actor=actor,
        client_configuration_id=payload.client_configuration_id,
        scheduled_date=payload.scheduled_date,
        comment=payload.comment,
    )
    update_id = row.id
    await commit_session(session)
    return scheduled_update_detail(await get_scheduled_update(session, update_id, with_history=True))


@updates.get("", response_model=Page[ScheduledUpdateRead], summary="4.3 List planned updates")
async def list_updates(
    _actor: StaffUser,
    session: Db,
    page: PageDep,
    status: UpdateStatus | None = None,
    client_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    assigned_specialist_id: UUID | None = None,
    q: str | None = Query(default=None, max_length=255),
) -> Page[ScheduledUpdateRead]:
    """Список заявок для сотрудников."""
    stmt = _update_filters(
        select(ScheduledUpdate),
        status=status,
        client_id=client_id,
        date_from=date_from,
        date_to=date_to,
        assigned_specialist_id=assigned_specialist_id,
        q=q,
    )
    total = await count_rows(session, stmt)
    rows = list(
        (
            await session.scalars(
                stmt.options(*update_options())
                .order_by(ScheduledUpdate.created_at.desc())
                .limit(page.limit)
                .offset(page.offset)
            )
        ).all()
    )
    return Page(
        items=[scheduled_update_read(row) for row in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@updates.get("/{update_id}", response_model=ScheduledUpdateDetail, summary="4.3–4.4 View an update and its status history")
async def read_update(update_id: UUID, _actor: StaffUser, session: Db) -> ScheduledUpdateDetail:
    """Заявка и история статусов."""
    row = await get_scheduled_update(session, update_id, with_history=True)
    return scheduled_update_detail(row)


@updates.patch("/{update_id}", response_model=ScheduledUpdateDetail, summary="4.2 Assign a date or edit the comment")
async def patch_update(
    update_id: UUID,
    payload: ScheduledUpdatePatch,
    actor: WriterUser,
    session: Db,
) -> ScheduledUpdateDetail:
    """Редактирование комментария или назначение даты администратором либо специалистом."""
    row = await get_scheduled_update(session, update_id, lock=True)
    if payload.scheduled_date is None and payload.comment is None:
        raise HTTPException(status_code=422, detail="Nothing to update")
    if payload.scheduled_date is not None:
        await assign_date(session, row, actor=actor, scheduled_date=payload.scheduled_date, comment=payload.comment)
    else:
        row.comment = payload.comment
    await commit_session(session)
    return scheduled_update_detail(await get_scheduled_update(session, update_id, with_history=True))


@updates.patch("/{update_id}/status", response_model=ScheduledUpdateDetail, summary="4.4 Change update status")
async def patch_status(
    update_id: UUID,
    payload: StatusChange,
    actor: WriterUser,
    session: Db,
) -> ScheduledUpdateDetail:
    """Смена статуса сотрудником сопровождения."""
    row = await get_scheduled_update(session, update_id, lock=True)
    await change_status(session, row, actor=actor, new_status=payload.status, comment=payload.comment)
    await commit_session(session)
    return scheduled_update_detail(await get_scheduled_update(session, update_id, with_history=True))
