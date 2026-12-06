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
from datetime import datetime, timedelta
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
        "/api/scheduled-updates",
        "/api/reports/updated-clients",
        "/api/reports/updates",
        "/api/reports/outdated-clients",
    ):
        if path not in spec["paths"]:
            raise SmokeError(f"openapi missing {path}")
    for path in ("/api/update-slots", "/api/update-slots/dates"):
        if path in spec["paths"]:
            raise SmokeError(f"obsolete planning endpoint: {path}")
    docs = urllib.request.Request(BASE + "/docs")
    with urllib.request.urlopen(docs, timeout=30) as response:
        if response.status != 200:
            raise SmokeError("docs are not served")
    ok("openapi and /docs")

    request("POST", "/api/auth/login", body={"email": "admin@example.com", "password": "nope"}, expected=401)
    admin = login("admin@example.com", "admin123")
    specialist = login("specialist@example.com", "specialist123")
    manager = login("manager@example.com", "manager123")
    manager_profile = request("GET", "/api/auth/me", manager)
    if manager_profile["full_name"] != "Софья Лане":
        raise SmokeError(manager_profile)
    client = login("client@example.com", "client123")
    me = request("GET", "/api/auth/me", client)
    if me["role"] != "client":
        raise SmokeError(me)
    ok("auth four roles")

    request("POST", "/api/users", client, {"full_name": "X", "email": "x@example.com", "password": "secret12", "role": "client"}, expected=403)
    request("POST", "/api/users", specialist, {"full_name": "X", "email": "x@example.com", "password": "secret12", "role": "specialist"}, expected=403)
    request("POST", "/api/clients", manager, {"company_name": "Nope", "phone": "+70000000000", "email": "nope@example.com"}, expected=403)
    request("POST", "/api/clients", specialist, {"company_name": "Nope", "phone": "+70000000000", "email": "nope@example.com"}, expected=403)
    request("GET", "/api/reports/outdated-clients", client, expected=403)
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
    specialist_profile = request("GET", "/api/auth/me", specialist)
    company_payload = {
        "company_name": company,
        "phone": f"+7{STAMP % 10_000_000_000:010d}",
        "email": f"smoke-co-{STAMP}@example.com",
    }
    for token in (admin, manager, client):
        profile = request("GET", "/api/auth/me", token)
        request("POST", "/api/clients", admin, {**company_payload, "responsible_employee_id": profile["id"]}, expected=422)
    created_client = request(
        "POST",
        "/api/clients",
        admin,
        {**company_payload, "responsible_employee_id": specialist_profile["id"]},
        expected=201,
    )
    if created_client["responsible_employee_id"] != specialist_profile["id"]:
        raise SmokeError(created_client)
    client_path = f"/api/clients/{created_client['id']}"
    request("PATCH", client_path, specialist, {"responsible_employee_id": manager_profile["id"]}, expected=422)
    cleared = request("PATCH", client_path, specialist, {"responsible_employee_id": None})
    if cleared["responsible_employee_id"] is not None:
        raise SmokeError(cleared)
    restored = request("PATCH", client_path, admin, {"responsible_employee_id": specialist_profile["id"]})
    if restored["responsible_employee_id"] != specialist_profile["id"]:
        raise SmokeError(restored)
    blank = request(
        "POST",
        "/api/clients",
        admin,
        {
            "company_name": f"ООО Пустая {STAMP}",
            "phone": f"+7{(STAMP + 5_000_000_000) % 10_000_000_000:010d}",
            "email": f"blank-{STAMP}@example.com",
        },
        expected=201,
    )
    client_user = {
        "full_name": f"Клиент {STAMP}",
        "email": f"smoke-{STAMP}@example.com",
        "password": "smoke12345",
        "role": "client",
    }
    request("POST", "/api/users", admin, client_user, expected=422)
    portal = request("POST", "/api/users", admin, {**client_user, "client_id": created_client["id"]}, expected=201)
    if portal["role"] != "client" or portal["client_id"] != created_client["id"] or portal["client_name"] != company:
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
    if "Необходимо обновить конфигурацию." not in notes[0]["message"] or notes[0]["scheduled_update_id"] is not None:
        raise SmokeError(notes)
    portal_token = login(f"smoke-{STAMP}@example.com", "smoke12345")
    inbox = request("GET", "/api/notifications", portal_token)
    if inbox["unread"] < 1 or not any(item["id"] == notes[0]["id"] for item in inbox["items"]):
        raise SmokeError(inbox)
    read = request("POST", f"/api/notifications/{notes[0]['id']}/read", portal_token)
    if read["is_read"] is not True:
        raise SmokeError(read)
    ok("3.1–3.3 notification delivered to the client")

    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    plan_date = today + timedelta(days=2)
    new_date = plan_date + timedelta(days=1)
    schedule_endpoint = "/api/scheduled-updates"
    booking = {"client_configuration_id": installation["id"], "scheduled_date": plan_date.isoformat()}
    request("POST", schedule_endpoint, portal_token, booking, expected=403)
    request("POST", schedule_endpoint, manager, booking, expected=403)
    request("POST", schedule_endpoint, specialist, {"client_configuration_id": installation["id"]}, expected=422)
    request("POST", schedule_endpoint, specialist, {**booking, "scheduled_date": f"{plan_date}T00:00:00"}, expected=422)
    booked = request("POST", schedule_endpoint, specialist, booking, expected=201)
    update_path = f"{schedule_endpoint}/{booked['id']}"
    if booked["scheduled_date"] != str(plan_date) or booked["status"] != "scheduled":
        raise SmokeError(booked)
    request("POST", schedule_endpoint, specialist, booking, expected=409)
    request("GET", update_path, portal_token, expected=403)
    request("PATCH", update_path, portal_token, {"scheduled_date": str(new_date)}, expected=403)
    plan_path = "/api/reports/updates?" + urlencode({"q": company, "date_from": plan_date, "date_to": plan_date})
    report_path = "/api/reports/updates?" + urlencode({"q": company})
    initial_plan = request("GET", plan_path, manager)
    if (initial_plan["scheduled_count"], initial_plan["completed_count"]) != (1, 0):
        raise SmokeError(initial_plan)

    moved = request("PATCH", update_path, specialist, {"scheduled_date": str(new_date)})
    if moved["scheduled_date"] != str(new_date):
        raise SmokeError(moved)
    moved_plan = request("GET", plan_path, manager)["scheduled"][0]
    if (moved_plan["initial_scheduled_date"], moved_plan["scheduled_date"]) != (str(plan_date), str(new_date)):
        raise SmokeError(moved_plan)
    inbox = request("GET", "/api/notifications?type=update_scheduled", portal_token)
    if not any(note["scheduled_update_id"] == booked["id"] and note["message"].endswith(f"{new_date:%d.%m.%Y}.")
               for note in inbox["items"]):
        raise SmokeError(inbox)
    request("PATCH", f"{update_path}/status", specialist, {"status": "in_progress"})
    done = request("PATCH", f"{update_path}/status", specialist, {"status": "completed"})
    if done["status"] != "completed" or not done["completed_at"]:
        raise SmokeError(done)
    stable_plan = request("GET", plan_path, manager)
    if (stable_plan["scheduled_count"], stable_plan["completed_count"]) != (1, 0):
        raise SmokeError(stable_plan)
    plan_and_actual = request("GET", report_path, manager)
    if (plan_and_actual["scheduled_count"], plan_and_actual["completed_count"]) != (1, 1):
        raise SmokeError(plan_and_actual)
    check_excel(report_path, manager, {"B6": "1", "B7": "1"}, company)
    request("GET", report_path, portal_token, expected=403)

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
    ok("date-only booking, staff permissions, stable plan, completion and recheck")

    updated_path = "/api/reports/updated-clients?" + urlencode({"q": "Василёк"})
    updated = request("GET", updated_path, manager)
    if updated["total_clients"] != 1 or updated["clients"][0]["updates"][0]["target_version"] != "3.1.32":
        raise SmokeError(updated)
    demo_update = updated["clients"][0]["updates"][0]
    demo_day = datetime.fromisoformat(demo_update["completed_at"]).astimezone(ZoneInfo("Europe/Moscow")).date()
    demo_filter = urlencode({"q": "Василёк", "date_from": demo_day, "date_to": demo_day})
    demo_plan = request("GET", f"/api/reports/updates?{demo_filter}", manager)
    if not any(item["id"] == demo_update["scheduled_update_id"] for item in demo_plan["scheduled"]):
        raise SmokeError(demo_plan)
    ok("completed update history")

    head_outdated = request("GET", "/api/reports/outdated-clients?" + urlencode({"q": "Ромашка"}), manager)
    if head_outdated["total_clients"] < 1:
        raise SmokeError(head_outdated)
    gone = request("GET", "/api/reports/outdated-clients?" + urlencode({"q": company}), manager)
    if gone["total_clients"] != 0:
        raise SmokeError(gone)
    last_check_day = datetime.fromisoformat(again["created"][0]["checked_at"]).astimezone(ZoneInfo("Europe/Moscow")).date()
    latest_filter = urlencode({"q": company, "date_from": check_day, "date_to": last_check_day})
    latest_report = request("GET", f"/api/reports/outdated-clients?{latest_filter}", manager)
    if latest_report["total_configurations"] != 0:
        raise SmokeError(latest_report)
    earlier = urlencode({"q": company, "date_to": check_day - timedelta(days=1)})
    for kind in ("updated-clients", "outdated-clients"):
        previous = request("GET", f"/api/reports/{kind}?{earlier}", manager)
        if previous["total_clients"] != 0:
            raise SmokeError(previous)
        request("GET", f"/api/reports/{kind}?date_from=2025-02-01&date_to=2025-01-01", manager, expected=422)
    ok("current and historical outdated bases")
    check_excel(updated_path, manager, {}, "Василёк")
    check_excel("/api/reports/outdated-clients?" + urlencode({"q": "Ромашка"}), manager, {}, "Ромашка")
    check_excel(historical_path, manager, {}, f"Период с {check_day:%d.%m.%Y} по {check_day:%d.%m.%Y}")
    request("GET", "/api/reports/outdated-clients?format=xlsx", client, expected=403)
    ok("5.3 Excel exports and permissions")

    request("DELETE", f"/api/clients/{blank['id']}", admin, expected=204)
    ok("empty client can be removed")
    print(f"smoke passed against {BASE} at {datetime.now().isoformat(timespec='seconds')}")


if __name__ == "__main__":
    try:
        main()
    except SmokeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
