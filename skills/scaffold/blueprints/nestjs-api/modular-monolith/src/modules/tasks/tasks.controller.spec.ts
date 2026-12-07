/** Integration tests: the real app (routes, validation, error format) on an in-memory database. */
import type { INestApplication } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import request from 'supertest';

import { AppModule } from '../../app.module.js';
import { configureApp } from '../../app.setup.js';

describe('/api/tasks', () => {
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

  it('supports the full CRUD cycle', async () => {
    const http = request(app.getHttpServer());

    const created = await http
      .post('/api/tasks')
      .send({ title: '  Write the report  ', description: 'Chapter 1' });
    expect(created.status).toBe(201);
    expect(created.body).toMatchObject({
      title: 'Write the report',
      done: false,
    });
    const { id } = created.body;

    expect((await http.get('/api/tasks')).body).toEqual([created.body]);
    expect((await http.get(`/api/tasks/${id}`)).body).toEqual(created.body);

    const updated = await http.patch(`/api/tasks/${id}`).send({ done: true });
    expect(updated.status).toBe(200);
    expect(updated.body.done).toBe(true);

    expect((await http.delete(`/api/tasks/${id}`)).status).toBe(204);
    expect((await http.get(`/api/tasks/${id}`)).status).toBe(404);
  });

  it('rejects an empty title with problem details', async () => {
    const response = await request(app.getHttpServer())
      .post('/api/tasks')
      .send({ title: '' });

    expect(response.status).toBe(422);
    expect(response.headers['content-type']).toContain(
      'application/problem+json',
    );
    expect(response.body.title).toBe('Validation Error');
  });

  it('returns 404 problem details for a missing task', async () => {
    const response = await request(app.getHttpServer()).get('/api/tasks/999');

    expect(response.status).toBe(404);
    expect(response.body.detail).toBe('Task 999 not found');
  });

  it('returns 400 for an id that is not a positive integer', async () => {
    expect(
      (await request(app.getHttpServer()).get('/api/tasks/abc')).status,
    ).toBe(400);
  });
});
