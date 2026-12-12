/** Loads tasks from a TaskStore and keeps them in React state. Components never touch the store directly. */
import { useCallback, useEffect, useState } from 'react'

import type { Task } from '../schemas/task'
import type { TaskStore } from '../services/task-store'

export function useTasks(store: TaskStore) {
  const [tasks, setTasks] = useState<Task[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    store
      .list()
      .then((loaded) => {
        if (!cancelled) setTasks(loaded)
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof Error ? e.message : 'Could not load tasks')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [store])

  const run = useCallback(async (action: () => Promise<void>) => {
    setError(null)
    try {
      await action()
      return true
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong')
      return false
    }
  }, [])

  const add = useCallback(
    (title: string) =>
      run(async () => {
        const created = await store.create(title)
        setTasks((current) => [...current, created])
      }),
    [run, store],
  )

  const toggle = useCallback(
    (task: Task) =>
      run(async () => {
        const updated = await store.update(task.id, { done: !task.done })
        setTasks((current) => current.map((t) => (t.id === updated.id ? updated : t)))
      }),
    [run, store],
  )

  const remove = useCallback(
    (id: number) =>
      run(async () => {
        await store.remove(id)
        setTasks((current) => current.filter((t) => t.id !== id))
      }),
    [run, store],
  )

  return { tasks, loading, error, add, toggle, remove }
}
