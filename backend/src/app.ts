import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import type { Db } from 'mongodb';
import { healthRouter } from './routes/health.js';
import { analyticsRouter } from './routes/analytics.js';
import { notFound, errorHandler } from './middleware/errors.js';

export function createApp(db: Db, frontendOrigin: string) {
  const app = express();
  app.disable('x-powered-by');
  app.use(helmet());
  app.use(cors({ origin: frontendOrigin, methods: ['GET'] }));
  app.use('/api/health', healthRouter(db));
  app.use('/api', analyticsRouter(db));
  app.use(notFound);
  app.use(errorHandler);
  return app;
}
