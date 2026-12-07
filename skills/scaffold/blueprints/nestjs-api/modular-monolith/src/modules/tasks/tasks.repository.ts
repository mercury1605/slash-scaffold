/** Data access for tasks. The only file in this module that talks to the database. */
import { Inject, Injectable } from '@nestjs/common';
import { asc, eq } from 'drizzle-orm';

import { type NewTask, type Task, tasks } from '../../db/schema.js';
import { DB, type Db } from '../../db/database.module.js';

/** What the service needs from storage. The service depends on this, so tests can pass a fake. */
export abstract class TaskStore {
  abstract list(): Promise<Task[]>;
  abstract get(id: number): Promise<Task | undefined>;
  abstract insert(data: NewTask): Promise<Task>;
  abstract update(
    id: number,
    data: Partial<NewTask>,
  ): Promise<Task | undefined>;
  abstract remove(id: number): Promise<boolean>;
}

@Injectable()
export class TaskRepository extends TaskStore {
  constructor(@Inject(DB) private readonly db: Db) {
    super();
  }

  list() {
    return this.db.select().from(tasks).orderBy(asc(tasks.id));
  }

  async get(id: number) {
    const [task] = await this.db
      .select()
      .from(tasks)
      .where(eq(tasks.id, id))
      .limit(1);
    return task;
  }

  async insert(data: NewTask) {
    const [task] = await this.db.insert(tasks).values(data).returning();
    return task;
  }

  async update(id: number, data: Partial<NewTask>) {
    if (Object.keys(data).length === 0) return this.get(id);
    const [task] = await this.db
      .update(tasks)
      .set(data)
      .where(eq(tasks.id, id))
      .returning();
    return task;
  }

  async remove(id: number) {
    const deleted = await this.db
      .delete(tasks)
      .where(eq(tasks.id, id))
      .returning({ id: tasks.id });
    return deleted.length > 0;
  }
}
