/** Business rules for tasks. Knows nothing about HTTP or React. */
import { getDb } from "@/db/client";
import type { Task } from "@/db/schema";
import { NotFoundError } from "@/lib/problem";

import { createTaskRepository, type TaskStore } from "@/repositories/task-repository";
import type { TaskCreate, TaskUpdate } from "@/validation/task";

export function createTaskService(store: TaskStore) {
  async function getTask(id: number): Promise<Task> {
    const task = await store.get(id);
    if (!task) throw new NotFoundError("Task", id);
    return task;
  }

  return {
    listTasks: () => store.list(),
    getTask,
    createTask: (data: TaskCreate) =>
      store.insert({ title: data.title.trim(), description: data.description ?? null }),
    async updateTask(id: number, data: TaskUpdate): Promise<Task> {
      const task = await store.update(id, data);
      if (!task) throw new NotFoundError("Task", id);
      return task;
    },
    async deleteTask(id: number): Promise<void> {
      if (!(await store.remove(id))) throw new NotFoundError("Task", id);
    },
  };
}

export type TaskService = ReturnType<typeof createTaskService>;

/** The service wired to the real database. Used by route handlers, pages and server actions. */
export async function getTaskService(): Promise<TaskService> {
  return createTaskService(createTaskRepository(await getDb()));
}
