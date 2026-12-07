/** Business rules for tasks. Knows nothing about HTTP. */
import { Injectable } from '@nestjs/common';

import type { Task } from '../db/schema.js';
import { NotFoundError } from '../shared/http/problem.js';
import { TaskStore } from '../repositories/task.repository.js';
import type { TaskCreate, TaskUpdate } from '../validation/task.validation.js';

@Injectable()
export class TasksService {
  constructor(private readonly store: TaskStore) {}

  list(): Promise<Task[]> {
    return this.store.list();
  }

  async get(id: number): Promise<Task> {
    const task = await this.store.get(id);
    if (!task) throw new NotFoundError('Task', id);
    return task;
  }

  create(data: TaskCreate): Promise<Task> {
    return this.store.insert({
      title: data.title.trim(),
      description: data.description ?? null,
    });
  }

  async update(id: number, data: TaskUpdate): Promise<Task> {
    const task = await this.store.update(id, data);
    if (!task) throw new NotFoundError('Task', id);
    return task;
  }

  async remove(id: number): Promise<void> {
    if (!(await this.store.remove(id))) throw new NotFoundError('Task', id);
  }
}
