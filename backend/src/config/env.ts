import { z } from 'zod';

const schema = z.object({
  MONGO_URI: z.string().regex(/^mongodb(?:\+srv)?:\/\//).optional(),
  MONGO_BACKEND_USERNAME: z.literal('maawa_backend').optional(),
  MONGO_BACKEND_PASSWORD: z.string().min(1).optional(),
  MONGO_DATABASE: z.literal('maawa').default('maawa'),
  MONGO_HOST: z.string().regex(/^[a-zA-Z0-9.-]+$/).default('127.0.0.1'),
  MONGO_PORT: z.coerce.number().int().min(1).max(65535).default(27017),
  API_PORT: z.coerce.number().int().min(1).max(65535).default(3000),
  PORT: z.coerce.number().int().min(1).max(65535).optional(),
  API_HOST: z.enum(['127.0.0.1', '0.0.0.0']).default('127.0.0.1'),
  SERVE_FRONTEND: z.enum(['true', 'false']).default('false').transform(v => v === 'true'),
  FRONTEND_ORIGIN: z.url({ protocol: /^https?$/ }).default('http://localhost:5173'),
}).superRefine((config, ctx) => {
  if (!config.MONGO_URI) {
    for (const key of ['MONGO_BACKEND_USERNAME', 'MONGO_BACKEND_PASSWORD'] as const) {
      if (!config[key]) ctx.addIssue({ code: 'custom', path: [key], message: 'Required for local MongoDB' });
    }
  }
});

export function readConfig() {
  const parsed = schema.safeParse({ ...process.env,
    FRONTEND_ORIGIN: process.env.FRONTEND_ORIGIN ?? process.env.RENDER_EXTERNAL_URL,
  });
  if (!parsed.success) {
    const keys = [...new Set(parsed.error.issues.map(issue => issue.path.join('.')))];
    throw new Error(`Invalid or missing environment settings: ${keys.join(', ')}`);
  }
  return parsed.data;
}
export type Config = ReturnType<typeof readConfig>;
