/**
 * Database connection (PostgreSQL via postgres.js). Start the database with: docker compose up -d --wait db
 * Tests use DATABASE_URL=pglite://memory, an in-process Postgres (PGlite), so they never need Docker.
 */
import { sql } from 'drizzle-orm';
import type { PgDatabase, PgQueryResultHKT } from 'drizzle-orm/pg-core';

import * as schema from './schema.js';

export type Db = PgDatabase<PgQueryResultHKT, typeof schema>;

/** Connect and apply the migrations from ./drizzle. */
export async function connectDb(url: string): Promise<Db> {
  if (url.startsWith('pglite://')) {
    const { PGlite } = await import('@electric-sql/pglite');
    const { drizzle } = await import('drizzle-orm/pglite');
    const { migrate } = await import('drizzle-orm/pglite/migrator');
    const db = drizzle({ client: new PGlite(), schema });
    await migrate(db, { migrationsFolder: 'drizzle' });
    return db;
  }
  const { drizzle } = await import('drizzle-orm/postgres-js');
  const { migrate } = await import('drizzle-orm/postgres-js/migrator');
  const db = drizzle({ connection: url, schema });
  await migrate(db, { migrationsFolder: 'drizzle' });
  return db;
}

export async function ping(db: Db): Promise<void> {
  await db.execute(sql`select 1`);
}
