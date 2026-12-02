/** Data access for tasks. The only file in this module that talks to the database. */
import { asc, eq } from "drizzle-orm";

import type { Db } from "@/db/client";
import { tasks, type NewTask, type Task } from "@/db/schema";

export interface TaskStore {
  list(): Promise<Task[]>;
  get(id: number): Promise<Task | undefined>;
  insert(data: NewTask): Promise<Task>;
  update(id: number, data: Partial<NewTask>): Promise<Task | undefined>;
  remove(id: number): Promise<boolean>;
}

export function createTaskRepository(db: Db): TaskStore {
  return {
    list: () => db.select().from(tasks).orderBy(asc(tasks.id)),
    async get(id) {
      const [task] = await db.select().from(tasks).where(eq(tasks.id, id)).limit(1);
      return task;
    },
    async insert(data) {
      const [task] = await db.insert(tasks).values(data).returning();
      return task;
    },
    async update(id, data) {
      const [task] = await db.update(tasks).set(data).where(eq(tasks.id, id)).returning();
      return task;
    },
    async remove(id) {
      const deleted = await db.delete(tasks).where(eq(tasks.id, id)).returning({ id: tasks.id });
      return deleted.length > 0;
    },
  };
}
