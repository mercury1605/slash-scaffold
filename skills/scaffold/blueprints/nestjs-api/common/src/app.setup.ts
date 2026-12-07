/** Shared by main.ts and the tests, so the tests run the app exactly as it runs in production. */
import type { INestApplication } from '@nestjs/common';

import { ProblemDetailsFilter } from './shared/http/problem.js';

export function configureApp(app: INestApplication): void {
  app.setGlobalPrefix('api');
  app.useGlobalFilters(new ProblemDetailsFilter());
}
