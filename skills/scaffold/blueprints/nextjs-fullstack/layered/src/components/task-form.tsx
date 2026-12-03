"use client";

import { useActionState } from "react";

import { createTaskAction, type CreateTaskState } from "@/actions/task-actions";

export function TaskForm() {
  const [state, formAction, pending] = useActionState<CreateTaskState, FormData>(createTaskAction, {});
  return (
    <form action={formAction} className="flex flex-col gap-2">
      <div className="flex gap-2">
        <input
          name="title"
          placeholder="What needs to be done?"
          className="flex-1 rounded border border-gray-300 px-3 py-2 text-black"
          aria-label="Task title"
        />
        <button type="submit" disabled={pending} className="rounded bg-black px-4 py-2 text-white disabled:opacity-50">
          Add
        </button>
      </div>
      {state.error && <p className="text-sm text-red-600">{state.error}</p>}
    </form>
  );
}
