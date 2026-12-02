"""HTTP layer for tasks: parse input, call the service, shape the output."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlmodel import Session

from app.core.db import get_session
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import TaskCreate, TaskRead, TaskUpdate
from app.modules.tasks.service import TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])


def get_task_service(session: Annotated[Session, Depends(get_session)]) -> TaskService:
    return TaskService(TaskRepository(session))


Service = Annotated[TaskService, Depends(get_task_service)]


@router.get("")
def list_tasks(service: Service) -> list[TaskRead]:
    return [TaskRead.model_validate(task) for task in service.list_tasks()]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, service: Service) -> TaskRead:
    return TaskRead.model_validate(service.create_task(data))


@router.get("/{task_id}")
def get_task(task_id: int, service: Service) -> TaskRead:
    return TaskRead.model_validate(service.get_task(task_id))


@router.patch("/{task_id}")
def update_task(task_id: int, data: TaskUpdate, service: Service) -> TaskRead:
    return TaskRead.model_validate(service.update_task(task_id, data))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, service: Service) -> None:
    service.delete_task(task_id)
