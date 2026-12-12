/** CORS: the React dev server may call the API from the browser, other origins may not. */
import type { INestApplication } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import request from 'supertest';

import { AppModule } from './app.module.js';
import { configureApp } from './app.setup.js';

const DEV_ORIGIN = 'http://localhost:5173';

describe('CORS', () => {
  let app: INestApplication;

  beforeEach(async () => {
    const moduleRef = await Test.createTestingModule({
      imports: [AppModule],
    }).compile();
    app = moduleRef.createNestApplication();
    configureApp(app);
    await app.init();
  });

  afterEach(() => app.close());

  const preflight = (origin: string) =>
    request(app.getHttpServer())
      .options('/api/tasks/1')
      .set('Origin', origin)
      .set('Access-Control-Request-Method', 'PATCH');

  it('allows the dev frontend origin', async () => {
    const response = await preflight(DEV_ORIGIN);

    expect(response.headers['access-control-allow-origin']).toBe(DEV_ORIGIN);
  });

  it('does not allow other origins', async () => {
    const response = await preflight('https://evil.example');

    expect(response.headers['access-control-allow-origin']).toBeUndefined();
  });
});
