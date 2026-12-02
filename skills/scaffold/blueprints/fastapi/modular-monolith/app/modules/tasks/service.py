"""Business rules for tasks. Knows nothing about HTTP."""

from typing import Protocol

from app.core.errors import NotFoundError
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import TaskCreate, TaskUpdate


class TaskStore(Protocol):
    def list(self) -> list[Task]: ...
    def get(self, task_id: int) -> Task | None: ...
    def save(self, task: Task) -> Task: ...
    def delete(self, task: Task) -> None: ...


class TaskService:
    def __init__(self, repository: TaskStore) -> None:
        self.repository = repository

    def list_tasks(self) -> list[Task]:
        return self.repository.list()

    def get_task(self, task_id: int) -> Task:
        task = self.repository.get(task_id)
        if task is None:
            raise NotFoundError("Task", task_id)
        return task

    def create_task(self, data: TaskCreate) -> Task:
        title = data.title.strip()
        return self.repository.save(Task(title=title, description=data.description))

    def update_task(self, task_id: int, data: TaskUpdate) -> Task:
        task = self.get_task(task_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(task, field, value.strip() if field == "title" else value)
        return self.repository.save(task)

    def delete_task(self, task_id: int) -> None:
        self.repository.delete(self.get_task(task_id))
