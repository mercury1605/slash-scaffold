import { connection } from "next/server";
import { Suspense } from "react";

import { TaskForm } from "@/components/task-form";
import { TaskList } from "@/components/task-list";
import { getTaskService } from "@/services/task-service";

/** Reads tasks on every request; streamed in so the rest of the page can be prerendered. */
async function Tasks() {
  await connection();
  const tasks = await (await getTaskService()).listTasks();
  return <TaskList tasks={tasks} />;
}

export default function HomePage() {
  return (
    <main className="mx-auto flex w-full max-w-xl flex-col gap-6 p-8">
      <h1 className="text-2xl font-semibold">{{PROJECT_NAME}}</h1>
      <TaskForm />
      <Suspense fallback={<p className="text-gray-500">Loading tasks…</p>}>
        <Tasks />
      </Suspense>
      <p className="text-sm text-gray-500">
        API: <code>/api/health</code>, <code>/api/tasks</code>
      </p>
    </main>
  );
}
