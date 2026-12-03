"""Data access for tasks. The only place in this module that talks to the database."""

from sqlmodel import Session, col, select

from app.modules.tasks.models import Task


class TaskRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self) -> list[Task]:
        return list(self.session.exec(select(Task).order_by(col(Task.id))))

    def get(self, task_id: int) -> Task | None:
        return self.session.get(Task, task_id)

    def save(self, task: Task) -> Task:
        self.session.add(task)
        self.session.commit()
        self.session.refresh(task)
        return task

    def delete(self, task: Task) -> None:
        self.session.delete(task)
        self.session.commit()
