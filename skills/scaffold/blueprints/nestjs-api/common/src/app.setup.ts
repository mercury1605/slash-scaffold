/** Shared by main.ts and the tests, so the tests run the app exactly as it runs in production. */
import type { INestApplication } from '@nestjs/common';

import { ProblemDetailsFilter } from './shared/http/problem.js';

export function configureApp(app: INestApplication): void {
  app.setGlobalPrefix('api');
  app.useGlobalFilters(new ProblemDetailsFilter());

  // Browser origins allowed to call the API, comma separated; empty disables CORS.
  // The default is the Vite dev server, so a React frontend works without setup.
  const origins = (process.env.CORS_ORIGINS ?? 'http://localhost:5173')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean);
  if (origins.length > 0) app.enableCors({ origin: origins });
}
