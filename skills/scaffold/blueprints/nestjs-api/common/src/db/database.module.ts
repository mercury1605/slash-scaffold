/** Provides the database to every module. Connects once per application and applies migrations from ./drizzle. */
import { Global, Module } from '@nestjs/common';

import { connectDb, type Db } from './client.js';

const DEFAULT_URL = '{{DEFAULT_DATABASE_URL}}';

export const DB = Symbol('DB');
export type { Db };

@Global()
@Module({
  providers: [
    {
      provide: DB,
      useFactory: () => connectDb(process.env.DATABASE_URL ?? DEFAULT_URL),
    },
  ],
  exports: [DB],
})
export class DatabaseModule {}
