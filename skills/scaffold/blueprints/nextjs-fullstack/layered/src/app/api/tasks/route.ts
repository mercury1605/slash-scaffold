import { connection } from "next/server";

import { createTask, listTasks } from "@/controllers/task-controller";

export async function GET() {
  await connection(); // never prerender the task list at build time
  return listTasks();
}

export { createTask as POST };
