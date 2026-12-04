#!/usr/bin/env python3
"""Повторный прогон основных сценариев ТЗ после миграции и наполнения.

Запуск: python scripts/smoke.py
Адрес задаётся переменной BASE_URL, по умолчанию http://127.0.0.1:8000.
"""


from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from calendar import monthrange
from datetime import date, datetime, time as clock, timedelta
from io import BytesIO
from urllib.parse import urlencode
from xml.etree import ElementTree
from zipfile import ZipFile
from zoneinfo import ZoneInfo

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
STAMP = int(time.time())


class SmokeError(SystemExit):
    """Останавливает прогон с ненулевым кодом и текстом, какой шаг сломался."""
    pass


def request(method: str, path: str, token: str | None = None, body=None, expected: int | tuple[int, ...] = 200):
    """HTTP-запрос к API. expected — допустимые коды, тело разбирается как JSON."""
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
            status = response.status
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
    if isinstance(expected, int):
        expected = (expected,)
    if status not in expected:
        raise SmokeError(f"{method} {path} -> {status}, expected {expected}: {raw[:500]!r}")
    if not raw:
        return None
    return json.loads(raw)


def ok(label: str) -> None:
    """Печатает успешный шаг."""
    print(f"OK {label}")


def check_excel(path: str, token: str, expected_cells: dict[str, str], expected_text: str | None = None) -> None:
    request_path = f"{path}&format=xlsx" if "?" in path else f"{path}?format=xlsx"
    req = urllib.request.Request(BASE + request_path, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as response:
        if response.headers.get_content_type() != "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
            raise SmokeError(f"{path} did not return Excel")
        workbook = response.read()
    with ZipFile(BytesIO(workbook)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        for address, expected in expected_cells.items():
            actual = sheet.findtext(f".//{{*}}c[@r='{address}']/{{*}}v")
            if actual != expected:
                raise SmokeError(f"{path} Excel cell {address}: expected {expected}, got {actual}")
        if expected_text and expected_text not in archive.read("xl/sharedStrings.xml").decode():
            raise SmokeError(f"{path} missing expected value in Excel: {expected_text}")


def login(email: str, password: str) -> str:
    """Возвращает access_token демо-пользователя."""
    payload = request("POST", "/api/auth/login", body={"email": email, "password": password})
    if not payload.get("access_token") or not payload.get("role"):
        raise SmokeError(f"login payload missing token: {payload}")
    return payload["access_token"]


def main() -> None:
    """Проходит требования 1–5 на отдельных данных и читает демо-строки Ромашки и Василька."""
    for _ in range(30):
        try:
            health = request("GET", "/health")
            break
        except (urllib.error.URLError, SmokeError):
            time.sleep(1)
    else:
        raise SmokeError(f"API did not become ready at {BASE}/health")
    if health.get("status") != "ok" or health.get("database") != "ok":
        raise SmokeError(f"unhealthy: {health}")
    ok("GET /health")

    ready = request("GET", "/health/ready")
    if not ready.get("demo_seeded") or ready.get("status") != "ok":
        raise SmokeError(f"not ready: {ready}")
    ok("GET /health/ready demo seed")

    spec = request("GET", "/openapi.json")
    for path in (
        "/health",
        "/health/ready",
        "/api/auth/login",
        "/api/users",
        "/api/clients",
        "/api/configurations",
        "/api/version-checks/run",
        "/api/version-checks/outdated",
        "/api/notifications",
        "/api/update-slots/dates",
        "/api/scheduled-updates",
        "/api/reports/updated-clients",
        "/api/reports/updates",
        "/api/reports/outdated-clients",
    ):
        if path not in spec["paths"]:
            raise SmokeError(f"openapi missing {path}")
    docs = urllib.request.Request(BASE + "/docs")
    with urllib.request.urlopen(docs, timeout=30) as response:
        if response.status != 200:
            raise SmokeError("docs are not served")
    ok("openapi and /docs")

    request("POST", "/api/auth/login", body={"email": "admin@example.com", "password": "nope"}, expected=401)
    admin = login("admin@example.com", "admin123")
    specialist = login("specialist@example.com", "specialist123")
    manager = login("manager@example.com", "manager123")
    client = login("client@example.com", "client123")
    me = request("GET", "/api/auth/me", client)
    if me["role"] != "client":
        raise SmokeError(me)
    ok("auth four roles")

    request("POST", "/api/users", client, {"full_name": "X", "email": "x@example.com", "password": "secret12", "role": "client"}, expected=403)
    request("POST", "/api/users", specialist, {"full_name": "X", "email": "x@example.com", "password": "secret12", "role": "specialist"}, expected=403)
    request("POST", "/api/clients", manager, {"company_name": "Nope", "phone": "+70000000000", "email": "nope@example.com"}, expected=403)
    request("GET", "/api/reports/updates", client, expected=403)
    ok("role guards")

    users = request("GET", "/api/users?" + urlencode({"q": "Мария", "role": "specialist"}), admin)
    if users["total"] < 1:
        raise SmokeError(users)
    roles = request("GET", "/api/roles", admin)
    if {item["code"] for item in roles} != {"admin", "specialist", "manager"}:
        raise SmokeError(roles)
    ok("1.1 users and roles")

    clients = request("GET", "/api/clients?" + urlencode({"q": "Ромашка"}), specialist)
    if clients["total"] < 1:
        raise SmokeError(clients)
    romashka = clients["items"][0]["id"]
    configs = request("GET", "/api/configurations?" + urlencode({"q": "Бухгалтерия"}), specialist)
    if configs["total"] < 1 or not configs["items"][0]["current_version"]:
        raise SmokeError(configs)
    installed = request("GET", f"/api/clients/{romashka}/configurations", specialist)
    if not any(item["is_outdated"] for item in installed["items"]):
        raise SmokeError(installed)
    ok("1.2–1.4 demo clients and configurations")

    company = f"ООО Проверка {STAMP}"
    created_client = request(
        "POST",
        "/api/clients",
        specialist,
        {
            "company_name": company,
            "phone": f"+7{STAMP}",
            "email": f"smoke-co-{STAMP}@example.com",
        },
        expected=201,
    )
    blank = request(
        "POST",
        "/api/clients",
        admin,
        {
            "company_name": f"ООО Пустая {STAMP}",
            "phone": f"+8{STAMP}",
            "email": f"blank-{STAMP}@example.com",
        },
        expected=201,
    )
    portal = request(
        "POST",
        "/api/users",
        admin,
        {
            "full_name": f"Клиент {STAMP}",
            "email": f"smoke-{STAMP}@example.com",
            "password": "smoke12345",
            "role": "client",
            "client_id": created_client["id"],
        },
        expected=201,
    )
    if portal["role"] != "client" or portal["client_id"] != created_client["id"]:
        raise SmokeError(portal)
    configuration = request(
        "POST",
        "/api/configurations",
        specialist,
        {"name": f"СмоукКонфигурация {STAMP}", "description": "smoke"},
        expected=201,
    )
    old = request(
        "POST",
        f"/api/configurations/{configuration['id']}/versions",
        specialist,
        {"version": "1.0.0", "is_current": False, "released_at": "2025-01-01"},
        expected=201,
    )
    current = request(
        "POST",
        f"/api/configurations/{configuration['id']}/versions",
        specialist,
        {"version": "1.0.1", "is_current": True, "released_at": "2026-01-01"},
        expected=201,
    )
    if not current["is_current"] or old["is_current"]:
        fresh_old = request("GET", f"/api/configurations/{configuration['id']}", specialist)
        old_flag = next(item for item in fresh_old["versions"] if item["version"] == "1.0.0")
        if old_flag["is_current"] or not current["is_current"]:
            raise SmokeError(fresh_old)
    installation = request(
        "POST",
        f"/api/clients/{created_client['id']}/configurations",
        specialist,
        {
            "configuration_id": configuration["id"],
            "installed_version_id": old["id"],
            "infobase_name": f"smoke_{STAMP}",
        },
        expected=201,
    )
    if installation["is_outdated"] is not True:
        raise SmokeError(installation)
    ok("1.2–1.4 create client, user, configuration, installation")

    run = request(
        "POST",
        "/api/version-checks/run",
        specialist,
        {"client_configuration_id": installation["id"]},
        expected=201,
    )
    if len(run["created"]) != 1 or run["created"][0]["is_outdated"] is not True:
        raise SmokeError(run)
    history = request(
        "GET",
        "/api/version-checks?" + urlencode({"client_configuration_id": installation["id"], "is_outdated": "true"}),
        specialist,
    )
    if history["total"] < 1:
        raise SmokeError(history)
    ok("2.1 and 2.3 version check history")

    outdated = request("GET", "/api/version-checks/outdated?" + urlencode({"q": company}), specialist)
    if outdated["total_clients"] != 1:
        raise SmokeError(outdated)
    demo_outdated = request("GET", "/api/version-checks/outdated?" + urlencode({"q": "Ромашка"}), specialist)
    if demo_outdated["total_clients"] < 1:
        raise SmokeError(demo_outdated)
    ok("2.2 clients needing an update")

    notes = request(
        "POST",
        "/api/notifications",
        specialist,
        {"client_id": created_client["id"], "client_configuration_id": installation["id"]},
        expected=201,
    )
    if len(notes) != 1 or notes[0]["type"] != "update_available":
        raise SmokeError(notes)
    portal_token = login(f"smoke-{STAMP}@example.com", "smoke12345")
    inbox = request("GET", "/api/notifications", portal_token)
    if inbox["unread"] < 1 or not any(item["id"] == notes[0]["id"] for item in inbox["items"]):
        raise SmokeError(inbox)
    read = request("POST", f"/api/notifications/{notes[0]['id']}/read", portal_token)
    if read["is_read"] is not True:
        raise SmokeError(read)
    ok("3.1–3.3 notification delivered to the client")

    slot_day = date.today() + timedelta(days=30 + (STAMP % 400))
    hour = 8 + (STAMP % 9)
    minute = (STAMP // 9) % 60
    second = (STAMP // 500) % 60
    start = clock(hour, minute, second)
    end = clock(hour + 1, minute, second)
    slot = request(
        "POST",
        "/api/update-slots",
        specialist,
        {
            "slot_date": slot_day.isoformat(),
            "start_time": start.isoformat(),
            "end_time": end.isoformat(),
            "capacity": 1,
        },
        expected=201,
    )
    dates = request(
        "GET",
        "/api/update-slots/dates?" + urlencode({"date_from": slot_day.isoformat(), "date_to": slot_day.isoformat()}),
        specialist,
    )
    if not any(item["slot_date"] == slot_day.isoformat() for item in dates):
        raise SmokeError(dates)
    ok("4.1 available dates")

    for path in ("/api/update-slots", "/api/update-slots/dates", f"/api/update-slots/{slot['id']}", "/api/scheduled-updates"):
        request("GET", path, portal_token, expected=403)
    for body in ({"client_configuration_id": installation["id"]}, {
        "client_configuration_id": installation["id"], "slot_id": slot["id"],
    }):
        request("POST", "/api/scheduled-updates", portal_token, body, expected=403)
    pending = request(
        "POST",
        "/api/scheduled-updates",
        specialist,
        {"client_configuration_id": installation["id"], "comment": "smoke"},
        expected=201,
    )
    if pending["status"] != "requested" or pending["slot_id"] is not None:
        raise SmokeError(pending)
    update_path = f"/api/scheduled-updates/{pending['id']}"
    request("GET", update_path, portal_token, expected=403)
    request("PATCH", update_path, portal_token, {"slot_id": slot["id"]}, expected=403)
    booked = request("PATCH", update_path, specialist, {"slot_id": slot["id"]})
    if booked["status"] != "scheduled" or booked["slot_date"] != slot_day.isoformat():
        raise SmokeError(booked)
    if not booked["status_history"]:
        raise SmokeError(booked)
    inbox = request("GET", "/api/notifications?type=update_scheduled", portal_token)
    if not any(
        note["scheduled_update_id"] == booked["id"]
        and f"{slot_day:%d.%m.%Y} {start:%H:%M}–{end:%H:%M}" in note["message"]
        for note in inbox["items"]
    ):
        raise SmokeError(inbox)
    ok("4.2 specialist assigns the date and client sees it in a notification")

    planned = request(
        "GET",
        "/api/scheduled-updates?" + urlencode({"status": "scheduled", "q": company}),
        specialist,
    )
    if planned["total"] < 1:
        raise SmokeError(planned)
    detail = request("GET", f"/api/scheduled-updates/{booked['id']}", specialist)
    if detail["company_name"] != company:
        raise SmokeError(detail)
    ok("4.3 staff list and view")

    progress = request(
        "PATCH",
        f"/api/scheduled-updates/{booked['id']}/status",
        specialist,
        {"status": "in_progress"},
    )
    if progress["status"] != "in_progress":
        raise SmokeError(progress)
    done = request(
        "PATCH",
        f"/api/scheduled-updates/{booked['id']}/status",
        specialist,
        {"status": "completed", "comment": "установлено"},
    )
    if done["status"] != "completed" or done["target_version"] != "1.0.1":
        raise SmokeError(done)
    if not any(item["new_status"] == "completed" for item in done["status_history"]):
        raise SmokeError(done)
    request(
        "PATCH",
        f"/api/scheduled-updates/{booked['id']}/status",
        specialist,
        {"status": "requested"},
        expected=409,
    )
    refreshed = request("GET", f"/api/client-configurations/{installation['id']}", specialist)
    if refreshed["is_outdated"] is not False or refreshed["installed_version"] != "1.0.1":
        raise SmokeError(refreshed)
    again = request(
        "POST",
        "/api/version-checks/run",
        specialist,
        {"client_configuration_id": installation["id"]},
        expected=201,
    )
    if again["created"][0]["is_outdated"] is not False:
        raise SmokeError(again)
    inbox = request("GET", "/api/notifications?" + urlencode({"type": "update_completed"}), portal_token)
    if inbox["total"] < 1:
        raise SmokeError(inbox)
    ok("4.4 status changes and installed version advanced")

    completion_day = datetime.fromisoformat(done["completed_at"]).astimezone(ZoneInfo("Europe/Moscow")).date()
    month_from = completion_day.replace(day=1)
    month_to = completion_day.replace(day=monthrange(completion_day.year, completion_day.month)[1])
    month_filter = urlencode({"q": company, "date_from": month_from, "date_to": month_to})
    updated_path = f"/api/reports/updated-clients?{month_filter}"
    updated = request("GET", updated_path, manager)
    if updated["total_clients"] != 1 or updated["clients"][0]["updates"][0]["target_version"] != "1.0.1":
        raise SmokeError(updated)
    demo_updated = request("GET", "/api/reports/updated-clients?" + urlencode({"q": "Василёк"}), manager)
    if demo_updated["total_updates"] < 1:
        raise SmokeError(demo_updated)
    ok("5.1 clients whose configurations were updated")

    summary = request("GET", "/api/reports/updates", manager)
    expected_planned = (
        summary["by_status"]["requested"]
        + summary["by_status"]["scheduled"]
        + summary["by_status"]["in_progress"]
    )
    if summary["planned_count"] != expected_planned or summary["completed_count"] < 1:
        raise SmokeError(summary)
    if not any(item["company_name"] == company for item in summary["completed"]):
        raise SmokeError(summary)
    completed_month = request("GET", f"/api/reports/updates?{month_filter}", manager)
    if completed_month["scheduled_count"] != int(month_from <= slot_day <= month_to) or completed_month["completed_count"] != 1:
        raise SmokeError(completed_month)
    slot_filter = urlencode({"q": company, "date_from": slot_day, "date_to": slot_day})
    slot_path = f"/api/reports/updates?{slot_filter}"
    on_schedule = request("GET", slot_path, manager)
    if on_schedule["scheduled_count"] != 1 or on_schedule["completed_count"] != 0:
        raise SmokeError(on_schedule)
    head_outdated = request("GET", "/api/reports/outdated-clients?" + urlencode({"q": "Ромашка"}), manager)
    if head_outdated["total_clients"] < 1:
        raise SmokeError(head_outdated)
    gone = request("GET", "/api/reports/outdated-clients?" + urlencode({"q": company}), manager)
    if gone["total_clients"] != 0:
        raise SmokeError(gone)
    original_check = run["created"][0]
    check_day = datetime.fromisoformat(original_check["checked_at"]).astimezone(ZoneInfo("Europe/Moscow")).date()
    check_filter = urlencode({"q": company, "date_from": check_day, "date_to": check_day})
    historical_path = f"/api/reports/outdated-clients?{check_filter}"
    historical = request("GET", historical_path, manager)
    if historical["total_configurations"] != 1:
        raise SmokeError(historical)
    snapshot = historical["clients"][0]["configurations"][0]
    if snapshot["checked_at"] != original_check["checked_at"] or snapshot["installed_version"] != "1.0.0":
        raise SmokeError(snapshot)
    earlier = urlencode({"q": company, "date_to": check_day - timedelta(days=1)})
    for kind in ("updated-clients", "outdated-clients"):
        previous = request("GET", f"/api/reports/{kind}?{earlier}", manager)
        if previous["total_clients"] != 0:
            raise SmokeError(previous)
        request("GET", f"/api/reports/{kind}?date_from=2025-02-01&date_to=2025-01-01", manager, expected=422)
    ok("5.2 completed vs planned, and the head's outdated list")
    check_excel(slot_path, manager, {"B6": "1", "B7": "0"}, company)
    check_excel(updated_path, manager, {"B6": "1"}, company)
    check_excel("/api/reports/outdated-clients?" + urlencode({"q": "Ромашка"}), manager, {}, "Ромашка")
    check_excel(historical_path, manager, {}, f"Период с {check_day:%d.%m.%Y} по {check_day:%d.%m.%Y}")
    request("GET", "/api/reports/updates?format=xlsx", client, expected=403)
    ok("5.3 Excel exports and permissions")

    request("DELETE", f"/api/clients/{blank['id']}", admin, expected=204)
    request("DELETE", f"/api/clients/{created_client['id']}", specialist, expected=409)
    ok("history blocks client delete; empty client can be removed")
    print(f"smoke passed against {BASE} at {datetime.now().isoformat(timespec='seconds')}")


if __name__ == "__main__":
    try:
        main()
    except SmokeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
