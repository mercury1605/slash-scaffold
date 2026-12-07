/** Validates a request body or parameter with a Zod schema. Failures become 422 Problem Details. */
import { type PipeTransform } from '@nestjs/common';
import type { ZodType } from 'zod';

import { ValidationError } from './problem.js';

export class ZodPipe<T> implements PipeTransform<unknown, T> {
  constructor(private readonly schema: ZodType<T>) {}

  transform(value: unknown): T {
    const result = this.schema.safeParse(value);
    if (!result.success) throw new ValidationError(result.error.issues);
    return result.data;
  }
}
