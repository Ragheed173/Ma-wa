import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import type { Db } from 'mongodb';
import { healthRouter } from './routes/health.js';
import { analyticsRouter } from './routes/analytics.js';
import { notFound, errorHandler } from './middleware/errors.js';

export function createApp(db: Db, frontendOrigin: string, serveFrontend = false) {
  const app = express();
  app.disable('x-powered-by');
  // Keep CSP enabled; disable HTTPS upgrading only for local HTTP testing.
  app.use(helmet(frontendOrigin.startsWith('http://') ? {
    contentSecurityPolicy: { directives: { upgradeInsecureRequests: null } },
  } : {}));
  app.use(cors({ origin: frontendOrigin, methods: ['GET'] }));
  app.use('/api/health', healthRouter(db));
  app.use('/api', analyticsRouter(db));
  // Preserve JSON 404 responses for API paths, rather than returning an HTML page.
  app.use('/api', notFound);
  if (serveFrontend) {
    const frontendDist = fileURLToPath(new URL('../../frontend/dist/', import.meta.url));
    if (!existsSync(join(frontendDist, 'index.html'))) {
      throw new Error('Frontend build missing; build frontend before starting combined service');
    }
    app.use(express.static(frontendDist));
    // The UI uses hash-based navigation, so no catch-all SPA route is needed.
  }
  app.use(notFound);
  app.use(errorHandler);
  return app;
}
