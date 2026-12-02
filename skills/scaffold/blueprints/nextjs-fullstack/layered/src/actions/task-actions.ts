"use server";
/** Server actions used by the tasks UI. */
import { revalidatePath } from "next/cache";

import { getTaskService } from "@/services/task-service";
import { taskCreateSchema } from "@/validation/task";

export type CreateTaskState = { error?: string };

export async function createTaskAction(_prev: CreateTaskState, formData: FormData): Promise<CreateTaskState> {
  const parsed = taskCreateSchema.safeParse({ title: formData.get("title") ?? "" });
  if (!parsed.success) return { error: parsed.error.issues[0]?.message ?? "Invalid task" };
  await (await getTaskService()).createTask(parsed.data);
  revalidatePath("/");
  return {};
}

export async function toggleTaskAction(id: number, done: boolean): Promise<void> {
  await (await getTaskService()).updateTask(id, { done });
  revalidatePath("/");
}
