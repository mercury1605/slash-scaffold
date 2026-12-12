/** The tasks screen: add form, list, toggle and delete. Talks to the data only through useTasks. */
import { type FormEvent, useState } from 'react'

import type { TaskStore } from '../services/task-store'
import { useTasks } from '../hooks/use-tasks'

export function TaskList({ store }: { store: TaskStore }) {
  const { tasks, loading, error, add, toggle, remove } = useTasks(store)
  const [title, setTitle] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (await add(title)) setTitle('')
  }

  return (
    <section>
      <form onSubmit={submit}>
        <label htmlFor="new-task" hidden>
          New task
        </label>
        <input id="new-task" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="What needs doing?" />
        <button type="submit">Add</button>
      </form>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {loading ? (
        <p>Loading…</p>
      ) : tasks.length === 0 ? (
        <p>No tasks yet.</p>
      ) : (
        <ul>
          {tasks.map((task) => (
            <li key={task.id}>
              <input
                type="checkbox"
                checked={task.done}
                onChange={() => toggle(task)}
                aria-label={`Mark ${task.title} done`}
              />
              <span className={task.done ? 'done' : undefined}>{task.title}</span>
              <button type="button" onClick={() => remove(task.id)} aria-label={`Delete ${task.title}`}>
                Delete
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
