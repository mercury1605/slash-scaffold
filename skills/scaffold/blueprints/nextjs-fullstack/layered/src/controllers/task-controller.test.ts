/** Integration tests: the HTTP handlers behind src/app/api/tasks, against an in-memory database. */
import { describe, expect, it } from "vitest";

import {
  createTask as POST,
  deleteTask as DELETE,
  getTask as getOne,
  listTasks as list,
  updateTask as PATCH,
} from "./task-controller";

const json = (body: unknown) =>
  new Request("http://test/api/tasks", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
const ctx = (id: number | string) => ({ params: Promise.resolve({ id: String(id) }) });

describe("tasks API", () => {
  it("supports the full CRUD cycle", async () => {
    const created = await POST(json({ title: "  Write the report  ", description: "Chapter 1" }));
    expect(created.status).toBe(201);
    const task = await created.json();
    expect(task).toMatchObject({ title: "Write the report", done: false });

    expect(await (await list()).json()).toEqual([task]);
    expect(await (await getOne(new Request("http://test"), ctx(task.id))).json()).toEqual(task);

    const updated = await PATCH(json({ done: true }), ctx(task.id));
    expect(updated.status).toBe(200);
    expect((await updated.json()).done).toBe(true);

    expect((await DELETE(new Request("http://test"), ctx(task.id))).status).toBe(204);
    expect((await getOne(new Request("http://test"), ctx(task.id))).status).toBe(404);
  });

  it("rejects an empty title with problem details", async () => {
    const response = await POST(json({ title: "" }));

    expect(response.status).toBe(422);
    expect(response.headers.get("content-type")).toContain("application/problem+json");
    expect((await response.json()).title).toBe("Validation Error");
  });

  it("returns 404 for a missing task", async () => {
    const response = await getOne(new Request("http://test"), ctx(999));

    expect(response.status).toBe(404);
    expect((await response.json()).detail).toBe("Task 999 not found");
  });
});
