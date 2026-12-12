/**
 * Where tasks live. The UI only knows the TaskStore interface, so storage can change without touching it:
 * LocalTaskStore keeps tasks in the browser (the default, no server needed) and HttpTaskStore talks to a
 * REST API with the same contract as the NestJS and FastAPI blueprints (GET/POST /tasks, PATCH/DELETE /tasks/:id).
 */
import { type Task, type TaskPatch, taskListSchema, taskSchema, titleSchema } from '../schemas/task'

export class TaskError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'TaskError'
  }
}

export interface TaskStore {
  list(): Promise<Task[]>
  create(title: string): Promise<Task>
  update(id: number, patch: TaskPatch): Promise<Task>
  remove(id: number): Promise<void>
}

function checkTitle(title: string): string {
  const parsed = titleSchema.safeParse(title)
  if (!parsed.success) throw new TaskError(parsed.error.issues[0]?.message ?? 'Invalid title')
  return parsed.data
}

export class LocalTaskStore implements TaskStore {
  private readonly storage: Storage
  private readonly key: string

  constructor(storage: Storage = localStorage, key = 'tasks') {
    this.storage = storage
    this.key = key
  }

  private read(): Task[] {
    const raw = this.storage.getItem(this.key)
    if (raw === null) return []
    try {
      const parsed = taskListSchema.safeParse(JSON.parse(raw))
      if (parsed.success) return parsed.data
    } catch {
      // not JSON: fall through to the backup
    }
    // Keep what cannot be read: the next write replaces the main key.
    this.storage.setItem(`${this.key}.bak`, raw)
    return []
  }

  private write(tasks: Task[]): void {
    this.storage.setItem(this.key, JSON.stringify(tasks))
  }

  async list(): Promise<Task[]> {
    return this.read()
  }

  async create(title: string): Promise<Task> {
    const tasks = this.read()
    const task: Task = { id: Math.max(0, ...tasks.map((t) => t.id)) + 1, title: checkTitle(title), done: false }
    this.write([...tasks, task])
    return task
  }

  async update(id: number, patch: TaskPatch): Promise<Task> {
    const tasks = this.read()
    const current = tasks.find((t) => t.id === id)
    if (!current) throw new TaskError(`Task ${id} not found`)
    const next: Task = {
      ...current,
      ...(patch.title !== undefined && { title: checkTitle(patch.title) }),
      ...(patch.done !== undefined && { done: patch.done }),
    }
    this.write(tasks.map((t) => (t.id === id ? next : t)))
    return next
  }

  async remove(id: number): Promise<void> {
    const tasks = this.read()
    if (!tasks.some((t) => t.id === id)) throw new TaskError(`Task ${id} not found`)
    this.write(tasks.filter((t) => t.id !== id))
  }
}

export class HttpTaskStore implements TaskStore {
  private readonly baseUrl: string
  private readonly fetcher: typeof fetch

  constructor(baseUrl: string, fetcher: typeof fetch = (...args) => fetch(...args)) {
    this.baseUrl = baseUrl.replace(/\/+$/, '')
    this.fetcher = fetcher
  }

  private async request(path: string, init?: RequestInit): Promise<unknown> {
    const response = await this.fetcher(`${this.baseUrl}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
    if (!response.ok) {
      // The API blueprints answer with RFC 9457 Problem Details: prefer its `detail` text.
      const problem = (await response.json().catch(() => null)) as { detail?: string; title?: string } | null
      throw new TaskError(problem?.detail ?? problem?.title ?? `Request failed (${response.status})`)
    }
    return response.status === 204 ? undefined : response.json()
  }

  async list(): Promise<Task[]> {
    return taskListSchema.parse(await this.request('/tasks'))
  }

  async create(title: string): Promise<Task> {
    return taskSchema.parse(
      await this.request('/tasks', { method: 'POST', body: JSON.stringify({ title: checkTitle(title) }) }),
    )
  }

  async update(id: number, patch: TaskPatch): Promise<Task> {
    return taskSchema.parse(await this.request(`/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }))
  }

  async remove(id: number): Promise<void> {
    await this.request(`/tasks/${id}`, { method: 'DELETE' })
  }
}

/** A blank or missing URL means "keep tasks in the browser". */
export function createTaskStore(apiUrl?: string): TaskStore {
  const url = apiUrl?.trim()
  return url ? new HttpTaskStore(url) : new LocalTaskStore()
}
