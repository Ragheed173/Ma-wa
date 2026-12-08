import { z } from 'zod';

const schema = z.object({
  MONGO_BACKEND_USERNAME: z.literal('maawa_backend'),
  MONGO_BACKEND_PASSWORD: z.string().min(1),
  MONGO_DATABASE: z.literal('maawa').default('maawa'),
  MONGO_HOST: z.string().regex(/^[a-zA-Z0-9.-]+$/).default('127.0.0.1'),
  MONGO_PORT: z.coerce.number().int().min(1).max(65535).default(27017),
  API_PORT: z.coerce.number().int().min(1).max(65535).default(3000),
  FRONTEND_ORIGIN: z.url({ protocol: /^https?$/ }).default('http://localhost:5173'),
});

export function readConfig() {
  const parsed = schema.safeParse(process.env);
  if (!parsed.success) {
    const keys = [...new Set(parsed.error.issues.map(issue => issue.path.join('.')))];
    throw new Error(`Invalid or missing environment settings: ${keys.join(', ')}`);
  }
  return parsed.data;
}
export type Config = ReturnType<typeof readConfig>;
