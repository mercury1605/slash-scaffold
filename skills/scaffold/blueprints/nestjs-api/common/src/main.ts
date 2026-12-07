import { existsSync } from 'node:fs';

import { NestFactory } from '@nestjs/core';

import { AppModule } from './app.module.js';
import { configureApp } from './app.setup.js';

/** Read .env if there is one. The app also runs without it, using the defaults. */
if (existsSync('.env')) process.loadEnvFile('.env');

const app = await NestFactory.create(AppModule);
configureApp(app);
await app.listen(process.env.PORT ?? 3000);
