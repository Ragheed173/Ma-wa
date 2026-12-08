import { readConfig } from './config/env.js';
import { connectMongo } from './db/mongo.js';
import { createApp } from './app.js';

async function main() {
  const config = readConfig();
  const { client, db } = await connectMongo(config);
  console.log('MongoDB connected: maawa (backend account)');
  const port = config.PORT ?? config.API_PORT;
  let server;
  try {
    const app = createApp(db, config.FRONTEND_ORIGIN, config.SERVE_FRONTEND);
    server = app.listen(port, config.API_HOST, () => {
      console.log(`Maawa HTTP listening on ${config.API_HOST}:${port}`);
    });
  } catch (error) {
    await client.close().catch(() => undefined);
    throw error;
  }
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
  const label = error instanceof Error && /^(Invalid or missing environment settings:|Frontend build missing;)/.test(error.message)
    ? error.message : error instanceof Error ? error.name : 'UnknownError';
  console.error('Maawa API startup failed:', label);
  process.exitCode = 1;
});
