/** Database connection (SQLite via libSQL). The app works with no .env: it defaults to ./dev.db. */
import { sql } from 'drizzle-orm';
import { drizzle } from 'drizzle-orm/libsql';
import { migrate } from 'drizzle-orm/libsql/migrator';

import * as schema from './schema.js';

export type Db = ReturnType<typeof createDb>;

function createDb(url: string) {
  return drizzle({ connection: { url }, schema });
}

/** Connect and apply the migrations from ./drizzle. */
export async function connectDb(url: string): Promise<Db> {
  const db = createDb(url);
  await migrate(db, { migrationsFolder: 'drizzle' });
  return db;
}

export async function ping(db: Db): Promise<void> {
  await db.run(sql`select 1`);
}
