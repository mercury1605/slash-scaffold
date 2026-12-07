/** HTTP endpoints for tasks: parse and validate the request, call the service, shape the response. */
import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  Param,
  Patch,
  Post,
} from '@nestjs/common';

import { ParseIdPipe } from '../shared/http/parse-id.pipe.js';
import { ZodPipe } from '../shared/http/zod.pipe.js';
import { TasksService } from '../services/tasks.service.js';
import {
  type TaskCreate,
  taskCreateSchema,
  type TaskUpdate,
  taskUpdateSchema,
} from '../validation/task.validation.js';

@Controller('tasks')
export class TasksController {
  constructor(private readonly tasks: TasksService) {}

  @Get()
  list() {
    return this.tasks.list();
  }

  @Post()
  create(@Body(new ZodPipe(taskCreateSchema)) body: TaskCreate) {
    return this.tasks.create(body);
  }

  @Get(':id')
  get(@Param('id', new ParseIdPipe()) id: number) {
    return this.tasks.get(id);
  }

  @Patch(':id')
  update(
    @Param('id', new ParseIdPipe()) id: number,
    @Body(new ZodPipe(taskUpdateSchema)) body: TaskUpdate,
  ) {
    return this.tasks.update(id, body);
  }

  @Delete(':id')
  @HttpCode(204)
  remove(@Param('id', new ParseIdPipe()) id: number) {
    return this.tasks.remove(id);
  }
}
