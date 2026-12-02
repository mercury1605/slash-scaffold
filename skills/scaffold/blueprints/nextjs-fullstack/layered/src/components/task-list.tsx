import type { Task } from "@/db/schema";

import { toggleTaskAction } from "@/actions/task-actions";

export function TaskList({ tasks }: { tasks: Task[] }) {
  if (tasks.length === 0) return <p className="text-gray-500">No tasks yet. Add the first one above.</p>;
  return (
    <ul className="flex flex-col gap-2">
      {tasks.map((task) => (
        <li key={task.id} className="flex items-center gap-3 rounded border border-gray-200 px-3 py-2">
          <form action={toggleTaskAction.bind(null, task.id, !task.done)}>
            <button type="submit" aria-label={task.done ? "Mark as not done" : "Mark as done"}>
              {task.done ? "☑" : "☐"}
            </button>
          </form>
          <span className={task.done ? "line-through text-gray-500" : ""}>{task.title}</span>
        </li>
      ))}
    </ul>
  );
}
