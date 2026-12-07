import { Controller, Get, Inject } from '@nestjs/common';

import { ping } from '../../db/client.js';
import { DB, type Db } from '../../db/database.module.js';

@Controller('health')
export class HealthController {
  constructor(@Inject(DB) private readonly db: Db) {}

  @Get()
  async check() {
    await ping(this.db);
    return { status: 'ok', version: '0.1.0', database: 'ok' };
  }
}
