import { Module } from '@nestjs/common';

import { HealthController } from './controllers/health.controller.js';
import { TasksController } from './controllers/tasks.controller.js';
import { DatabaseModule } from './db/database.module.js';
import { TaskRepository, TaskStore } from './repositories/task.repository.js';
import { TasksService } from './services/tasks.service.js';

@Module({
  imports: [DatabaseModule],
  controllers: [HealthController, TasksController],
  providers: [TasksService, { provide: TaskStore, useClass: TaskRepository }],
})
export class AppModule {}
