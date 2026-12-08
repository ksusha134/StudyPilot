"""Integration tests for the StudyPilot REST API."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from studypilot.api import create_app

START = "2026-12-07"
NEXT = "2026-12-08"


@pytest.fixture
def client(tmp_path) -> Iterator[TestClient]:
    """Use a fresh SQLite database for each API test."""
    database_path = tmp_path / "studypilot-test.db"
    app = create_app(f"sqlite:///{database_path}")
    with TestClient(app) as test_client:
        yield test_client


def create_discipline(client: TestClient, name: str = "Mathematics") -> dict:
    response = client.post("/api/disciplines", json={"name": name, "code": "MATH"})
    assert response.status_code == 201
    return response.json()


def create_task(
    client: TestClient,
    *,
    title: str = "Homework",
    deadline: str = NEXT,
    minutes: int = 60,
    discipline_id: int | None = None,
    **extra,
) -> dict:
    payload = {
        "title": title,
        "deadline": deadline,
        "estimated_minutes": minutes,
        **extra,
    }
    if discipline_id is not None:
        payload["discipline_id"] = discipline_id
    response = client.post("/api/tasks", json=payload)
    assert response.status_code == 201
    return response.json()


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "StudyPilot API"}


def test_create_and_list_disciplines(client: TestClient):
    created = create_discipline(client)
    response = client.get("/api/disciplines")
    assert response.status_code == 200
    assert response.json()[0]["id"] == created["id"]
    assert response.json()[0]["name"] == "Mathematics"


def test_duplicate_discipline_name_returns_conflict(client: TestClient):
    create_discipline(client)
    response = client.post("/api/disciplines", json={"name": "Mathematics"})
    assert response.status_code == 409


def test_blank_discipline_name_is_rejected(client: TestClient):
    response = client.post("/api/disciplines", json={"name": "   "})
    assert response.status_code == 422


def test_discipline_name_cannot_be_set_to_null(client: TestClient):
    discipline = create_discipline(client)
    response = client.patch(
        f"/api/disciplines/{discipline['id']}", json={"name": None}
    )
    assert response.status_code == 422


def test_get_and_update_discipline(client: TestClient):
    discipline = create_discipline(client)
    response = client.get(f"/api/disciplines/{discipline['id']}")
    assert response.status_code == 200
    updated = client.patch(
        f"/api/disciplines/{discipline['id']}", json={"teacher": "Ivanov"}
    )
    assert updated.status_code == 200
    assert updated.json()["teacher"] == "Ivanov"


def test_missing_discipline_returns_404(client: TestClient):
    response = client.get("/api/disciplines/999")
    assert response.status_code == 404


def test_delete_discipline_preserves_tasks_without_discipline(client: TestClient):
    discipline = create_discipline(client)
    task = create_task(client, discipline_id=discipline["id"])
    response = client.delete(f"/api/disciplines/{discipline['id']}")
    assert response.status_code == 204
    remaining_task = client.get(f"/api/tasks/{task['id']}")
    assert remaining_task.status_code == 200
    assert remaining_task.json()["discipline_id"] is None


def test_create_task_and_filter_by_discipline(client: TestClient):
    discipline = create_discipline(client)
    task = create_task(client, discipline_id=discipline["id"], title="Lab work")
    response = client.get(f"/api/tasks?discipline_id={discipline['id']}")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [task["id"]]


def test_task_cannot_reference_missing_discipline(client: TestClient):
    response = client.post(
        "/api/tasks",
        json={
            "title": "Lab",
            "deadline": NEXT,
            "estimated_minutes": 60,
            "discipline_id": 999,
        },
    )
    assert response.status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "Invalid duration", "deadline": NEXT, "estimated_minutes": 0},
        {"title": "Invalid priority", "deadline": NEXT, "estimated_minutes": 30, "priority": 4},
        {"title": "Invalid type", "deadline": NEXT, "estimated_minutes": 30, "task_type": "party"},
    ],
)
def test_invalid_task_data_returns_422(client: TestClient, payload: dict):
    response = client.post("/api/tasks", json=payload)
    assert response.status_code == 422


def test_update_task_and_mark_completed(client: TestClient):
    task = create_task(client)
    response = client.patch(
        f"/api/tasks/{task['id']}",
        json={"status": "completed", "estimated_minutes": 90},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["estimated_minutes"] == 90


def test_task_title_cannot_be_set_to_null(client: TestClient):
    task = create_task(client)
    response = client.patch(f"/api/tasks/{task['id']}", json={"title": None})
    assert response.status_code == 422


def test_blank_task_title_is_rejected(client: TestClient):
    response = client.post(
        "/api/tasks",
        json={"title": "   ", "deadline": NEXT, "estimated_minutes": 30},
    )
    assert response.status_code == 422


def test_filter_tasks_by_status(client: TestClient):
    create_task(client, title="Open task")
    create_task(client, title="Completed task", status="completed")
    response = client.get("/api/tasks?status=completed")
    assert response.status_code == 200
    assert [task["title"] for task in response.json()] == ["Completed task"]


def test_delete_task(client: TestClient):
    task = create_task(client)
    response = client.delete(f"/api/tasks/{task['id']}")
    assert response.status_code == 204
    assert client.get(f"/api/tasks/{task['id']}").status_code == 404


def test_upsert_and_list_availability(client: TestClient):
    first = client.put(f"/api/availability/{START}", json={"available_minutes": 90})
    second = client.put(f"/api/availability/{START}", json={"available_minutes": 120})
    assert first.status_code == 200
    assert second.json()["available_minutes"] == 120
    response = client.get(f"/api/availability?start_date={START}&end_date={NEXT}")
    assert response.status_code == 200
    assert response.json() == [{"day": START, "available_minutes": 120}]


def test_invalid_availability_returns_422(client: TestClient):
    response = client.put(f"/api/availability/{START}", json={"available_minutes": 1441})
    assert response.status_code == 422


def test_plan_uses_database_and_reports_overdue_work(client: TestClient):
    discipline = create_discipline(client)
    planned = create_task(
        client,
        title="Mathematics homework",
        deadline=NEXT,
        minutes=90,
        discipline_id=discipline["id"],
        priority=3,
    )
    overdue = create_task(client, title="Old essay", deadline="2026-12-06", minutes=20)
    create_task(client, title="Already completed", status="completed")
    client.put(f"/api/availability/{START}", json={"available_minutes": 60})
    client.put(f"/api/availability/{NEXT}", json={"available_minutes": 60})

    response = client.get(f"/api/plan?start_date={START}&end_date={NEXT}")

    assert response.status_code == 200
    result = response.json()
    assert [(item["day"], item["minutes"]) for item in result["sessions"]] == [
        (START, 60),
        (NEXT, 30),
    ]
    assert {item["task_id"] for item in result["sessions"]} == {planned["id"]}
    assert result["sessions"][0]["discipline_name"] == "Mathematics"
    assert result["unscheduled"] == [
        {
            "task_id": overdue["id"],
            "task_title": "Old essay",
            "minutes": 20,
            "reason": "overdue",
        }
    ]
    assert result["summary"] == {
        "scheduled_minutes": 90,
        "unscheduled_minutes": 20,
        "scheduled_tasks": 1,
        "unscheduled_tasks": 1,
    }


def test_plan_reports_insufficient_time_when_availability_is_missing(client: TestClient):
    task = create_task(client, minutes=45)
    response = client.get(f"/api/plan?start_date={START}&end_date={NEXT}")
    assert response.status_code == 200
    assert response.json()["unscheduled"] == [
        {
            "task_id": task["id"],
            "task_title": "Homework",
            "minutes": 45,
            "reason": "insufficient_time",
        }
    ]


def test_inverted_date_ranges_are_rejected(client: TestClient):
    response = client.get(f"/api/plan?start_date={NEXT}&end_date={START}")
    assert response.status_code == 422
