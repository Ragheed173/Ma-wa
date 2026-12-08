import { readConfig } from './config/env.js';
import { connectMongo } from './db/mongo.js';
import { createApp } from './app.js';

async function main() {
  const config = readConfig();
  const { client, db } = await connectMongo(config);
  console.log('MongoDB connected: maawa (backend account)');
  const app = createApp(db, config.FRONTEND_ORIGIN);
  const server = app.listen(config.API_PORT, '127.0.0.1', () => {
    console.log(`Maawa API listening at http://127.0.0.1:${config.API_PORT}`);
  });
  server.once('error', (error: NodeJS.ErrnoException) => {
    console.error('HTTP startup failed:', error.code ?? error.name);
    void client.close().finally(() => { process.exitCode = 1; });
  });
  let stopping = false;
  const shutdown = () => {
    if (stopping) return;
    stopping = true;
    server.close(() => {
      void client.close().catch(() => { process.exitCode = 1; });
    });
  };
  process.once('SIGINT', shutdown);
  process.once('SIGTERM', shutdown);
}

main().catch((error: unknown) => {
  // Never print the driver error or connection configuration (may contain credentials).
  const label = error instanceof Error && error.message.startsWith('Invalid or missing environment settings:')
    ? error.message : error instanceof Error ? error.name : 'UnknownError';
  console.error('Maawa API startup failed:', label);
  process.exitCode = 1;
});
