"""Unit tests: the service with an in-memory fake store, no database or HTTP."""

import pytest

from app.core.errors import NotFoundError
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import TaskCreate, TaskUpdate
from app.modules.tasks.service import TaskService


class FakeStore:
    def __init__(self) -> None:
        self.tasks: dict[int, Task] = {}

    def list(self) -> list[Task]:
        return list(self.tasks.values())

    def get(self, task_id: int) -> Task | None:
        return self.tasks.get(task_id)

    def save(self, task: Task) -> Task:
        if task.id is None:
            task.id = len(self.tasks) + 1
        self.tasks[task.id] = task
        return task

    def delete(self, task: Task) -> None:
        assert task.id is not None
        del self.tasks[task.id]


def test_create_trims_title() -> None:
    service = TaskService(FakeStore())

    task = service.create_task(TaskCreate(title="  Buy milk "))

    assert task.title == "Buy milk"


def test_update_only_changes_given_fields() -> None:
    service = TaskService(FakeStore())
    task = service.create_task(TaskCreate(title="Buy milk", description="2 litres"))
    assert task.id is not None

    updated = service.update_task(task.id, TaskUpdate(done=True))

    assert updated.done is True
    assert updated.description == "2 litres"


def test_get_missing_task_raises() -> None:
    with pytest.raises(NotFoundError):
        TaskService(FakeStore()).get_task(42)
