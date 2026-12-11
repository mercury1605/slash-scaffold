/** Shapes the app trusts. Anything that comes from localStorage or the network is parsed with these first. */
import { z } from 'zod'

export const taskSchema = z.object({
  id: z.number().int(),
  title: z.string(),
  description: z.string().nullish(),
  done: z.boolean(),
})

export const taskListSchema = z.array(taskSchema)

/** Rule for a new or renamed task title (same rule as the API blueprints: trimmed, 1 to 200 characters). */
export const titleSchema = z
  .string()
  .trim()
  .min(1, 'Title is required')
  .max(200, 'Title is too long (200 characters max)')

export type Task = z.infer<typeof taskSchema>
export type TaskPatch = { title?: string; done?: boolean }
