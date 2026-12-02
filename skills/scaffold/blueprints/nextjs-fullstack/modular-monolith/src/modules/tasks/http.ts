/** HTTP handlers for tasks. src/app/api/tasks/** only re-exports these, keeping the module self-contained. */
import { problem, parseId, toProblem } from "@/shared/http/problem";

import { getTaskService } from "./service";
import { taskCreateSchema, taskUpdateSchema } from "./validation";

type IdContext = { params: Promise<{ id: string }> };

async function readJson(request: Request): Promise<unknown> {
  try {
    return await request.json();
  } catch {
    return undefined;
  }
}

function validationProblem(issues: unknown) {
  return problem(422, "Validation Error", "The request body is invalid.", { errors: issues });
}

export async function listTasks() {
  try {
    return Response.json(await (await getTaskService()).listTasks());
  } catch (error) {
    return toProblem(error);
  }
}

export async function createTask(request: Request) {
  const parsed = taskCreateSchema.safeParse(await readJson(request));
  if (!parsed.success) return validationProblem(parsed.error.issues);
  try {
    return Response.json(await (await getTaskService()).createTask(parsed.data), { status: 201 });
  } catch (error) {
    return toProblem(error);
  }
}

export async function getTask(_request: Request, { params }: IdContext) {
  const id = parseId((await params).id);
  if (id === null) return problem(400, "Bad Request", "Task id must be a positive integer.");
  try {
    return Response.json(await (await getTaskService()).getTask(id));
  } catch (error) {
    return toProblem(error);
  }
}

export async function updateTask(request: Request, { params }: IdContext) {
  const id = parseId((await params).id);
  if (id === null) return problem(400, "Bad Request", "Task id must be a positive integer.");
  const parsed = taskUpdateSchema.safeParse(await readJson(request));
  if (!parsed.success) return validationProblem(parsed.error.issues);
  try {
    return Response.json(await (await getTaskService()).updateTask(id, parsed.data));
  } catch (error) {
    return toProblem(error);
  }
}

export async function deleteTask(_request: Request, { params }: IdContext) {
  const id = parseId((await params).id);
  if (id === null) return problem(400, "Bad Request", "Task id must be a positive integer.");
  try {
    await (await getTaskService()).deleteTask(id);
    return new Response(null, { status: 204 });
  } catch (error) {
    return toProblem(error);
  }
}
