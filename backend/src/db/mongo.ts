import { MongoClient } from 'mongodb';
import type { Config } from '../config/env.js';

export async function connectMongo(config: Config) {
  const client = config.MONGO_URI
    ? new MongoClient(config.MONGO_URI, {
        tls: true, maxPoolSize: 10,
        serverSelectionTimeoutMS: 20000, connectTimeoutMS: 10000,
      })
    : new MongoClient(`mongodb://${config.MONGO_HOST}:${config.MONGO_PORT}`, {
        auth: { username: config.MONGO_BACKEND_USERNAME!, password: config.MONGO_BACKEND_PASSWORD! },
        authSource: config.MONGO_DATABASE,
        maxPoolSize: 10, serverSelectionTimeoutMS: 5000, connectTimeoutMS: 5000,
      });
  try {
    await client.connect();
    const db = client.db(config.MONGO_DATABASE);
    await db.command({ ping: 1 });
    return { client, db };
  } catch (error) {
    await client.close().catch(() => undefined);
    throw error;
  }
}
