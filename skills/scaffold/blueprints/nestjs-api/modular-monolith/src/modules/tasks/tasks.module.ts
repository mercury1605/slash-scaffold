import { Module } from '@nestjs/common';

import { TasksController } from './tasks.controller.js';
import { TaskRepository, TaskStore } from './tasks.repository.js';
import { TasksService } from './tasks.service.js';

@Module({
  controllers: [TasksController],
  providers: [TasksService, { provide: TaskStore, useClass: TaskRepository }],
})
export class TasksModule {}
