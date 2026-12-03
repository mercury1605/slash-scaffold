"""Integration tests: real FastAPI app, in-memory SQLite."""

from fastapi.testclient import TestClient


def test_task_crud_happy_path(client: TestClient) -> None:
    created = client.post("/api/tasks", json={"title": "  Write the report  ", "description": "Chapter 1"})
    assert created.status_code == 201
    task = created.json()
    assert task["title"] == "Write the report"
    assert task["done"] is False

    assert client.get("/api/tasks").json() == [task]
    assert client.get(f"/api/tasks/{task['id']}").json() == task

    updated = client.patch(f"/api/tasks/{task['id']}", json={"done": True})
    assert updated.status_code == 200
    assert updated.json()["done"] is True

    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert client.get(f"/api/tasks/{task['id']}").status_code == 404


def test_create_task_rejects_empty_title(client: TestClient) -> None:
    response = client.post("/api/tasks", json={"title": ""})

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["title"] == "Validation Error"


def test_missing_task_returns_problem_details(client: TestClient) -> None:
    response = client.get("/api/tasks/999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Task 999 not found"
