import type { ErrorRequestHandler, RequestHandler } from 'express';

export const notFound: RequestHandler = (_req, res) => {
  res.status(404).json({ error: 'NOT_FOUND', message: 'Route not found' });
};

export const errorHandler: ErrorRequestHandler = (error: unknown, _req, res, next) => {
  if (res.headersSent) { next(error); return; }
  console.error('[request] unexpected error:', error instanceof Error ? error.name : 'UnknownError');
  res.status(500).json({ error: 'INTERNAL_ERROR', message: 'Unexpected server error' });
};
