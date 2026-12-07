/** Unit tests: the service with an in-memory fake store, no database and no HTTP. */
import type { Task } from '../db/schema.js';
import { NotFoundError } from '../shared/http/problem.js';
import { TaskStore } from '../repositories/task.repository.js';
import { TasksService } from './tasks.service.js';

class FakeStore extends TaskStore {
  private rows: Task[] = [];

  async list() {
    return this.rows;
  }
  async get(id: number) {
    return this.rows.find((row) => row.id === id);
  }
  async insert(data: { title: string; description?: string | null }) {
    const task: Task = {
      id: this.rows.length + 1,
      description: null,
      done: false,
      createdAt: new Date(),
      ...data,
    };
    this.rows.push(task);
    return task;
  }
  async update(id: number, data: Partial<Task>) {
    const task = await this.get(id);
    return task && Object.assign(task, data);
  }
  async remove(id: number) {
    const before = this.rows.length;
    this.rows = this.rows.filter((row) => row.id !== id);
    return this.rows.length < before;
  }
}

describe('TasksService', () => {
  it('trims the title when creating a task', async () => {
    const task = await new TasksService(new FakeStore()).create({
      title: '  Write the report  ',
    });

    expect(task).toMatchObject({ title: 'Write the report', done: false });
  });

  it('throws NotFoundError for a missing task', async () => {
    await expect(new TasksService(new FakeStore()).get(42)).rejects.toThrow(
      NotFoundError,
    );
  });

  it('marks a task as done', async () => {
    const service = new TasksService(new FakeStore());
    const { id } = await service.create({ title: 'Ship it' });

    expect((await service.update(id, { done: true })).done).toBe(true);
  });
});
