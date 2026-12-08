import type { RequestHandler } from 'express';
import { z } from 'zod';
import { jsonSafe } from '../services/analytics.js';

export function endpoint<T extends z.ZodType>(schema: T, handler: (query: z.output<T>) => Promise<unknown>): RequestHandler {
  return async (req, res) => {
    const parsed = schema.safeParse(req.query);
    if (!parsed.success) {
      res.status(400).json({error:'INVALID_QUERY',message:'Invalid query parameters',details:parsed.error.issues.map(i=>({field:i.path.join('.'),message:i.message}))});
      return;
    }
    res.json(jsonSafe(await handler(parsed.data)));
  };
}
