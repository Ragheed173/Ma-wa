import { Router } from 'express';
import type { Db } from 'mongodb';

export function healthRouter(db: Db) {
  const router = Router();
  router.get('/', async (_req, res) => {
    try {
      await db.command({ ping: 1 });
      res.json({ status: 'ok', service: 'maawa-api', database: 'connected' });
    } catch {
      res.status(503).json({ status: 'unavailable', service: 'maawa-api', database: 'unavailable' });
    }
  });
  return router;
}
