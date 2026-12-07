import { Module } from '@nestjs/common';

import { DatabaseModule } from './db/database.module.js';
import { HealthModule } from './modules/health/health.module.js';
import { TasksModule } from './modules/tasks/tasks.module.js';

@Module({ imports: [DatabaseModule, HealthModule, TasksModule] })
export class AppModule {}
