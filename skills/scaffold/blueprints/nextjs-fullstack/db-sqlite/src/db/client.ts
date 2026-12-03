/** Database connection (SQLite via libSQL). The app works with no .env: it defaults to ./dev.db. */
import { sql } from "drizzle-orm";
import { drizzle } from "drizzle-orm/libsql";
import { migrate } from "drizzle-orm/libsql/migrator";

import * as schema from "./schema";

export function createDb(url: string) {
  return drizzle({ connection: { url }, schema });
}

export type Db = ReturnType<typeof createDb>;

let dbPromise: Promise<Db> | undefined;

/** Lazily connect and apply migrations from ./drizzle once per process. */
export function getDb(): Promise<Db> {
  dbPromise ??= (async () => {
    const db = createDb(process.env.DATABASE_URL ?? "{{DEFAULT_DATABASE_URL}}");
    await migrate(db, { migrationsFolder: "drizzle" });
    return db;
  })();
  return dbPromise;
}

export async function ping(): Promise<void> {
  await (await getDb()).run(sql`select 1`);
}

/** Tests only: drop the cached connection so the next getDb() starts a fresh database. */
export function resetDbForTests(): void {
  dbPromise = undefined;
}
