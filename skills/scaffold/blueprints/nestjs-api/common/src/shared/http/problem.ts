/** Uniform error responses using RFC 9457 Problem Details (application/problem+json). */
import {
  type ArgumentsHost,
  Catch,
  type ExceptionFilter,
  HttpException,
  Logger,
} from '@nestjs/common';
import type { Response } from 'express';

export class NotFoundError extends Error {
  constructor(entity: string, id: number | string) {
    super(`${entity} ${id} not found`);
    this.name = 'NotFoundError';
  }
}

/** Thrown by the validation pipe. `errors` lists every invalid field. */
export class ValidationError extends Error {
  constructor(readonly errors: unknown) {
    super('The request is invalid.');
    this.name = 'ValidationError';
  }
}

const TITLES: Record<number, string> = {
  400: 'Bad Request',
  404: 'Not Found',
  422: 'Validation Error',
  500: 'Internal Server Error',
};

/** Turns every error into Problem Details. Unknown errors become 500 without leaking details. */
@Catch()
export class ProblemDetailsFilter implements ExceptionFilter {
  private readonly logger = new Logger('Problem');

  catch(error: unknown, host: ArgumentsHost): void {
    let status = 500;
    let detail: string | undefined;
    let extra: Record<string, unknown> = {};

    if (error instanceof NotFoundError) {
      status = 404;
      detail = error.message;
    } else if (error instanceof ValidationError) {
      status = 422;
      detail = error.message;
      extra = { errors: error.errors };
    } else if (error instanceof HttpException) {
      status = error.getStatus();
      detail = error.message;
    } else {
      this.logger.error(error);
    }

    host
      .switchToHttp()
      .getResponse<Response>()
      .status(status)
      .type('application/problem+json')
      .json({
        type: 'about:blank',
        title: TITLES[status] ?? 'Error',
        status,
        ...(detail ? { detail } : {}),
        ...extra,
      });
  }
}
