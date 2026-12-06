"""Выгрузка отчётов руководителя в Excel."""

from collections.abc import Iterable
from datetime import date, datetime
from io import BytesIO

from xlsxwriter import Workbook

from src.api.schemas import OutdatedReport, UpdatedClientsReport, UpdatesReport
from src.services.common import REPORT_TIMEZONE

Cell = str | int | date | datetime | None
Column = tuple[str, int]


def _period(date_from: date | None, date_to: date | None) -> str:
    if date_from and date_to:
        return f"Период с {date_from:%d.%m.%Y} по {date_to:%d.%m.%Y}"
    if date_from:
        return f"Период с {date_from:%d.%m.%Y}"
    if date_to:
        return f"Период по {date_to:%d.%m.%Y}"
    return "Период за всё время"


def _add_sheet(
    workbook: Workbook,
    title: str,
    context: str,
    columns: tuple[Column, ...],
    rows: Iterable[tuple[Cell, ...]],
    *,
    filter_rows: bool = True,
) -> None:
    sheet = workbook.add_worksheet(title)
    sheet.hide_gridlines(2)
    title_format = workbook.add_format({"bold": True, "font_size": 14, "font_color": "#182744"})
    header = workbook.add_format({"bold": True, "bg_color": "#E5EDFA", "font_color": "#182744"})
    date_format = workbook.add_format({"num_format": "dd.mm.yyyy"})
    timestamp = workbook.add_format({"num_format": "dd.mm.yyyy hh:mm"})
    sheet.write(1, 0, title, title_format)
    sheet.write(2, 0, context)
    for column, (label, width) in enumerate(columns):
        sheet.set_column(column, column, width)
        sheet.write(4, column, label, header)
    last_row = 4
    for row_index, row in enumerate(rows, start=5):
        last_row = row_index
        for column, value in enumerate(row):
            if isinstance(value, datetime):
                local = value.astimezone(REPORT_TIMEZONE).replace(tzinfo=None)
                sheet.write_datetime(row_index, column, local, timestamp)
            elif isinstance(value, date):
                sheet.write_datetime(row_index, column, value, date_format)
            elif value is not None:
                sheet.write(row_index, column, value)
    sheet.freeze_panes(5, 0)
    if filter_rows and last_row > 4:
        sheet.autofilter(4, 0, last_row, len(columns) - 1)


def _plan_and_actual(workbook: Workbook, report: UpdatesReport, query: str | None) -> None:
    context = _period(report.date_from, report.date_to)
    if query and query.strip():
        context += f" · Организация содержит «{query.strip()}»"
    _add_sheet(
        workbook, "План и факт", context, (("Показатель", 38), ("Количество", 16)),
        (("Запланировано", report.scheduled_count), ("Выполнено", report.completed_count)),
        filter_rows=False,
    )
    columns = (
        ("Организация", 34), ("Конфигурация", 38),
        ("Первая дата записи", 22), ("Назначено на", 17), ("Завершено (МСК)", 23),
    )
    _add_sheet(
        workbook, "Запланировано", context, columns,
        ((item.company_name, item.configuration_name, item.initial_scheduled_date, item.scheduled_date, item.completed_at)
         for item in report.scheduled),
    )
    _add_sheet(
        workbook, "Выполнено", context, columns,
        ((item.company_name, item.configuration_name, item.initial_scheduled_date, item.scheduled_date, item.completed_at)
         for item in report.completed),
    )


def _updated_clients(workbook: Workbook, report: UpdatedClientsReport, query: str | None) -> None:
    context = _period(report.date_from, report.date_to)
    if query and query.strip():
        context += f" · Организация содержит «{query.strip()}»"
    _add_sheet(
        workbook, "Обновлённые организации", context,
        (("Организация", 38), ("Выполнено обновлений", 24)),
        ((client.company_name, len(client.updates)) for client in report.clients),
    )
    _add_sheet(
        workbook, "Выполненные обновления", context,
        (
            ("Организация", 36), ("Конфигурация", 34), ("С версии", 15),
            ("На версию", 15), ("Назначено на", 17), ("Завершено (МСК)", 24), ("Специалист", 32),
        ),
        (
            (client.company_name, item.configuration_name, item.source_version, item.target_version,
             item.scheduled_date, item.completed_at, item.assigned_specialist_name)
            for client in report.clients
            for item in client.updates
        ),
    )


def _outdated_clients(workbook: Workbook, report: OutdatedReport, query: str | None) -> None:
    historical = report.date_from is not None or report.date_to is not None
    period = _period(report.date_from, report.date_to) if historical else "На дату формирования"
    context = f"{period} · Организаций: {report.total_clients} · Баз: {report.total_configurations}"
    if query and query.strip():
        context += f" · Поиск «{query.strip()}»"
    _add_sheet(
        workbook, "Устаревшие базы", context,
        (
            ("Организация", 35), ("Конфигурация", 34), ("Информационная база", 32),
            ("Установлено", 16), ("Актуальная версия", 21), ("Почта", 31), ("Телефон", 24),
            ("Дата проверки (МСК)", 23),
        ),
        (
            (client.company_name, item.configuration_name, item.infobase_name, item.installed_version,
             item.current_version, client.email, client.phone, item.checked_at)
            for client in report.clients
            for item in client.configurations
        ),
    )


def report_workbook(report: UpdatesReport | UpdatedClientsReport | OutdatedReport, query: str | None) -> bytes:
    output = BytesIO()
    with Workbook(output, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as workbook:
        if isinstance(report, UpdatesReport):
            _plan_and_actual(workbook, report, query)
        elif isinstance(report, UpdatedClientsReport):
            _updated_clients(workbook, report, query)
        else:
            _outdated_clients(workbook, report, query)
    return output.getvalue()
