/**
 * Database connection (PostgreSQL via postgres.js). Start the database with: docker compose up -d --wait db
 * Tests use DATABASE_URL=pglite://memory, an in-process Postgres (PGlite), so they never need Docker.
 */
import { sql } from "drizzle-orm";
import type { PgDatabase, PgQueryResultHKT } from "drizzle-orm/pg-core";

import * as schema from "./schema";

export type Db = PgDatabase<PgQueryResultHKT, typeof schema>;

async function connect(url: string): Promise<Db> {
  if (url.startsWith("pglite://")) {
    const { PGlite } = await import("@electric-sql/pglite");
    const { drizzle } = await import("drizzle-orm/pglite");
    const { migrate } = await import("drizzle-orm/pglite/migrator");
    const db = drizzle({ client: new PGlite(), schema });
    await migrate(db, { migrationsFolder: "drizzle" });
    return db;
  }
  const { drizzle } = await import("drizzle-orm/postgres-js");
  const { migrate } = await import("drizzle-orm/postgres-js/migrator");
  const db = drizzle({ connection: url, schema });
  await migrate(db, { migrationsFolder: "drizzle" });
  return db;
}

let dbPromise: Promise<Db> | undefined;

/** Lazily connect and apply migrations from ./drizzle once per process. */
export function getDb(): Promise<Db> {
  dbPromise ??= connect(process.env.DATABASE_URL ?? "{{DEFAULT_DATABASE_URL}}");
  return dbPromise;
}

export async function ping(): Promise<void> {
  await (await getDb()).execute(sql`select 1`);
}

/** Tests only: drop the cached connection so the next getDb() starts a fresh database. */
export function resetDbForTests(): void {
  dbPromise = undefined;
}
