import { describe, expect, it, vi } from 'vitest'

import { HttpTaskStore, LocalTaskStore, TaskError, createTaskStore } from './task-store'

describe('LocalTaskStore', () => {
  it('creates, lists, updates and removes tasks', async () => {
    const store = new LocalTaskStore()
    const created = await store.create('  Write tests  ')
    expect(created).toEqual({ id: 1, title: 'Write tests', done: false })
    expect(await store.list()).toEqual([created])

    const updated = await store.update(1, { done: true })
    expect(updated.done).toBe(true)

    await store.remove(1)
    expect(await store.list()).toEqual([])
  })

  it('rejects an empty title', async () => {
    await expect(new LocalTaskStore().create('   ')).rejects.toThrow('Title is required')
  })

  it('rejects a missing task', async () => {
    await expect(new LocalTaskStore().update(42, { done: true })).rejects.toThrow(TaskError)
  })

  it('keeps tasks between instances and ignores corrupt data', async () => {
    await new LocalTaskStore().create('Persist me')
    expect(await new LocalTaskStore().list()).toHaveLength(1)
    localStorage.setItem('tasks', '{not json')
    expect(await new LocalTaskStore().list()).toEqual([])
    await new LocalTaskStore().create('After')
    expect(localStorage.getItem('tasks.bak')).toBe('{not json')
  })
})

describe('HttpTaskStore', () => {
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })

  it('parses a list from the API and calls the right URL', async () => {
    const fetcher = vi.fn().mockResolvedValue(json([{ id: 1, title: 'A', done: false, createdAt: 'x' }]))
    const store = new HttpTaskStore('http://api.test/api/', fetcher)
    expect(await store.list()).toEqual([{ id: 1, title: 'A', done: false }])
    expect(fetcher.mock.calls[0]?.[0]).toBe('http://api.test/api/tasks')
  })

  it('shows the Problem Details text when the API rejects a request', async () => {
    const fetcher = vi.fn().mockResolvedValue(json({ title: 'Not Found', detail: 'Task 9 not found' }, 404))
    await expect(new HttpTaskStore('http://api.test', fetcher).update(9, { done: true })).rejects.toThrow(
      'Task 9 not found',
    )
  })
})

describe('createTaskStore', () => {
  it('uses the API only when a URL is configured', () => {
    expect(createTaskStore()).toBeInstanceOf(LocalTaskStore)
    expect(createTaskStore('  ')).toBeInstanceOf(LocalTaskStore)
    expect(createTaskStore('http://localhost:3000/api')).toBeInstanceOf(HttpTaskStore)
  })
})
