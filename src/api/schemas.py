"""Схемы тел запросов и ответов REST API."""

import re
from datetime import date, datetime
from typing import Annotated, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from src.data.models import NotificationType, RoleCode, UpdateStatus

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Страница списка: элементы, сколько их всего, limit и offset."""
    items: list[T]
    total: int
    limit: int
    offset: int


class RoleRead(BaseModel):
    """Должность сотрудника из справочника. Пользователя компании в этом списке нет."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: RoleCode
    name: str


class UserRead(BaseModel):
    """Сотрудник или пользователь компании, без пароля. role=client — это пользователь компании."""
    id: UUID
    full_name: str
    email: EmailStr
    phone: str | None
    is_active: bool
    role: RoleCode
    client_id: UUID | None
    client_name: str | None
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    """Регистрация. Для роли client обязателен client_id."""
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    role: RoleCode
    client_id: UUID | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("full_name", "phone")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class UserUpdate(BaseModel):
    """Частичное изменение. Нет поля в JSON — колонка не меняется."""
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    password: str | None = Field(default=None, min_length=6, max_length=128)
    is_active: bool | None = None
    role: RoleCode | None = None
    client_id: UUID | None = None

    @field_validator("full_name", "phone")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TokenResponse(BaseModel):
    """Результат входа: токен, срок в секундах, роль и карточка."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    role: RoleCode
    user: UserRead


class LoginRequest(BaseModel):
    """Почта и пароль."""
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ClientRead(BaseModel):
    """Организация-клиент."""
    id: UUID
    company_name: str
    phone: str
    email: EmailStr
    responsible_employee_id: UUID | None
    responsible_employee_name: str | None
    created_at: datetime
    updated_at: datetime


class ClientCreate(BaseModel):
    """Новый клиент."""
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(min_length=1, max_length=255)
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+7[0-9]{10}$")]
    email: EmailStr
    responsible_employee_id: UUID | None = None

    @field_validator("company_name")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ClientUpdate(BaseModel):
    """Правка клиента. responsible_employee_id: null снимает ответственного."""
    model_config = ConfigDict(extra="forbid")

    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = Field(default=None, min_length=1, max_length=32)
    email: EmailStr | None = None
    responsible_employee_id: UUID | None = None

    @field_validator("company_name", "phone")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip().lower()


class VersionRead(BaseModel):
    """Релиз конфигурации."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    configuration_id: UUID
    version: str
    released_at: date | None
    is_current: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ConfigurationRead(BaseModel):
    """Конфигурация каталога и номер актуального релиза."""
    id: UUID
    name: str
    description: str | None
    current_version: str | None
    created_at: datetime
    updated_at: datetime


class ConfigurationDetail(ConfigurationRead):
    """Конфигурация со всеми релизами."""
    versions: list[VersionRead]


class ConfigurationCreate(BaseModel):
    """Новая конфигурация каталога."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        return value.strip()


class ConfigurationUpdate(BaseModel):
    """Название или описание."""
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()


class VersionCreate(BaseModel):
    """Новый релиз. Первый в каталоге становится актуальным сам."""
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1, max_length=64)
    released_at: date | None = None
    is_current: bool = False
    notes: str | None = None

    @field_validator("version")
    @classmethod
    def strip_version(cls, value: str) -> str:
        return value.strip()


class VersionUpdate(BaseModel):
    """Дата выпуска, заметка или признак актуальности."""
    model_config = ConfigDict(extra="forbid")

    released_at: date | None = None
    is_current: bool | None = None
    notes: str | None = None


class ClientConfigurationRead(BaseModel):
    """Установка у клиента: что стоит и что актуально."""
    id: UUID
    client_id: UUID
    company_name: str
    configuration_id: UUID
    configuration_name: str
    installed_version_id: UUID
    installed_version: str
    current_version_id: UUID | None
    current_version: str | None
    is_outdated: bool | None
    infobase_name: str | None
    last_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ClientConfigurationCreate(BaseModel):
    """Привязка конфигурации и выбранного релиза к клиенту."""
    model_config = ConfigDict(extra="forbid")

    configuration_id: UUID
    installed_version_id: UUID
    infobase_name: str | None = Field(default=None, max_length=255)

    @field_validator("infobase_name")
    @classmethod
    def strip_infobase(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ClientConfigurationUpdate(BaseModel):
    """Новый установленный релиз или имя базы."""
    model_config = ConfigDict(extra="forbid")

    installed_version_id: UUID | None = None
    infobase_name: str | None = Field(default=None, max_length=255)

    @field_validator("infobase_name")
    @classmethod
    def strip_infobase(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class VersionCheckRead(BaseModel):
    """Сохранённый результат сравнения версий."""
    id: UUID
    client_configuration_id: UUID
    client_id: UUID
    company_name: str
    configuration_name: str
    installed_version_id: UUID
    installed_version: str
    actual_version_id: UUID
    actual_version: str
    is_outdated: bool
    checked_at: datetime
    checked_by_id: UUID
    checked_by_name: str


class RunChecksRequest(BaseModel):
    """Пустой объект проверяет всех. Иначе один клиент или одна установка."""
    model_config = ConfigDict(extra="forbid")

    client_id: UUID | None = None
    client_configuration_id: UUID | None = None


class SkippedCheck(BaseModel):
    """Почему установку не сравнили."""
    client_configuration_id: UUID
    reason: str


class RunChecksResponse(BaseModel):
    """Новые проверки и пропущенные установки."""
    created: list[VersionCheckRead]
    skipped: list[SkippedCheck]


class OutdatedConfiguration(BaseModel):
    """Установка, где релиз отстаёт от актуального."""
    client_configuration_id: UUID
    configuration_id: UUID
    configuration_name: str
    infobase_name: str | None
    installed_version_id: UUID
    installed_version: str
    current_version_id: UUID
    current_version: str
    checked_at: datetime | None = None


class OutdatedClient(BaseModel):
    """Клиент и список его устаревших конфигураций."""
    client_id: UUID
    company_name: str
    email: str
    phone: str
    configurations: list[OutdatedConfiguration]


class OutdatedReport(BaseModel):
    """Сводка «кому нужно обновление»."""
    total_clients: int
    total_configurations: int
    clients: list[OutdatedClient]
    date_from: date | None = None
    date_to: date | None = None


class NotificationRead(BaseModel):
    """Одно уведомление."""
    id: UUID
    type: NotificationType
    title: str
    message: str
    is_read: bool
    created_at: datetime
    client_id: UUID
    company_name: str
    client_configuration_id: UUID | None
    configuration_name: str | None
    scheduled_update_id: UUID | None
    recipient_id: UUID
    created_by_id: UUID | None


class NotificationList(BaseModel):
    """Лента и счётчик непрочитанных."""
    items: list[NotificationRead]
    total: int
    unread: int
    limit: int
    offset: int


class NotificationCreate(BaseModel):
    """Кому и о какой установке сообщить. message можно не передавать, если указана установка."""
    model_config = ConfigDict(extra="forbid")

    client_id: UUID
    client_configuration_id: UUID | None = None
    title: str | None = Field(default=None, max_length=255)
    message: str | None = None


def _calendar_date(value: object) -> object:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return value
    if type(value) is date:
        return value
    raise ValueError("Use a calendar date in YYYY-MM-DD format")


CalendarDate = Annotated[date, BeforeValidator(_calendar_date)]


class StatusEventRead(BaseModel):
    """Факт смены статуса."""
    id: UUID
    old_status: UpdateStatus | None
    new_status: UpdateStatus
    comment: str | None
    changed_at: datetime
    changed_by_id: UUID
    changed_by_name: str


class ScheduledUpdateRead(BaseModel):
    """Заявка без истории."""
    id: UUID
    status: UpdateStatus
    comment: str | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    client_id: UUID
    company_name: str
    client_configuration_id: UUID
    configuration_name: str
    infobase_name: str | None
    source_version_id: UUID | None
    source_version: str | None
    target_version_id: UUID | None
    target_version: str | None
    scheduled_date: date | None
    requested_by_id: UUID
    requested_by_name: str
    assigned_specialist_id: UUID | None
    assigned_specialist_name: str | None


class ScheduledUpdateDetail(ScheduledUpdateRead):
    """Заявка и цепочка статусов."""
    status_history: list[StatusEventRead]


class ScheduledUpdateCreate(BaseModel):
    """Запись на календарную дату."""
    model_config = ConfigDict(extra="forbid")

    client_configuration_id: UUID
    scheduled_date: CalendarDate
    comment: str | None = Field(default=None, max_length=4000)


class ScheduledUpdatePatch(BaseModel):
    """Новая дата или комментарий."""
    model_config = ConfigDict(extra="forbid")

    scheduled_date: CalendarDate | None = None
    comment: str | None = Field(default=None, max_length=4000)


class StatusChange(BaseModel):
    """Целевой статус перехода."""
    model_config = ConfigDict(extra="forbid")

    status: UpdateStatus
    comment: str | None = Field(default=None, max_length=4000)


class UpdatedConfigurationReport(BaseModel):
    """Выполненное обновление: было и стало."""
    scheduled_update_id: UUID
    client_configuration_id: UUID
    configuration_name: str
    source_version: str | None
    target_version: str | None
    scheduled_date: date | None
    completed_at: datetime
    assigned_specialist_name: str | None


class UpdatedClientReport(BaseModel):
    """Клиент и его выполненные обновления."""
    client_id: UUID
    company_name: str
    updates: list[UpdatedConfigurationReport]


class UpdatedClientsReport(BaseModel):
    """Отчёт по клиентам, чьи конфигурации обновили."""
    date_from: date | None
    date_to: date | None
    total_clients: int
    total_updates: int
    clients: list[UpdatedClientReport]


class UpdateBrief(BaseModel):
    """Короткая строка заявки для сводки."""
    id: UUID
    status: UpdateStatus
    client_id: UUID
    company_name: str
    configuration_name: str
    initial_scheduled_date: date | None
    scheduled_date: date | None
    completed_at: datetime | None


class UpdatesReport(BaseModel):
    """План по первоначальной дате и факт по дате завершения."""
    date_from: date | None
    date_to: date | None
    scheduled_count: int
    completed_count: int
    scheduled: list[UpdateBrief]
    completed: list[UpdateBrief]
