/** Unit tests: the service with an in-memory fake store, no database or HTTP. */
import { describe, expect, it } from "vitest";

import type { Task } from "@/db/schema";
import { NotFoundError } from "@/lib/problem";

import type { TaskStore } from "@/repositories/task-repository";
import { createTaskService } from "@/services/task-service";

function fakeStore(): TaskStore {
  const rows = new Map<number, Task>();
  let nextId = 1;
  return {
    list: async () => [...rows.values()],
    get: async (id) => rows.get(id),
    async insert(data) {
      const task: Task = {
        id: nextId++,
        title: data.title,
        description: data.description ?? null,
        done: data.done ?? false,
        createdAt: new Date(),
      };
      rows.set(task.id, task);
      return task;
    },
    async update(id, data) {
      const task = rows.get(id);
      if (!task) return undefined;
      const next = { ...task, ...data } as Task;
      rows.set(id, next);
      return next;
    },
    remove: async (id) => rows.delete(id),
  };
}

describe("task service", () => {
  it("trims the title on create", async () => {
    const task = await createTaskService(fakeStore()).createTask({ title: "  Buy milk " });
    expect(task.title).toBe("Buy milk");
  });

  it("only changes the given fields on update", async () => {
    const service = createTaskService(fakeStore());
    const task = await service.createTask({ title: "Buy milk", description: "2 litres" });

    const updated = await service.updateTask(task.id, { done: true });

    expect(updated).toMatchObject({ done: true, description: "2 litres" });
  });

  it("throws NotFoundError for a missing task", async () => {
    await expect(createTaskService(fakeStore()).getTask(42)).rejects.toBeInstanceOf(NotFoundError);
  });
});
