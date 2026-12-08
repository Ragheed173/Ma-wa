import { readConfig } from '../config/env.js';
import { connectMongo } from '../db/mongo.js';

// Frozen historical snapshot regression check, not production business logic.
const expected = {
  daily_demolitions: 863, daily_protection: 740,
  monthly_demolitions: 230, monthly_protection: 116, monthly_regional_context: 90,
  minhash_matches: 13, minhash_metrics: 1, minhash_stability: 1,
  cms_frequencies: 4496, cms_domain_frequencies: 10, cms_metrics: 1, cms_sketch: 1,
  hll_metrics: 3, hll_sketches: 3, hll_merged: 1, algorithm_manifest: 10,
};

async function main() {
  const { client, db } = await connectMongo(readConfig());
  try {
    const names = (await db.listCollections({}, { nameOnly: true }).toArray()).map(c => c.name).sort();
    if (JSON.stringify(names) !== JSON.stringify(Object.keys(expected).sort())) {
      throw new Error('Collection set does not match frozen historical snapshot');
    }
    let total = 0;
    for (const [name, count] of Object.entries(expected)) {
      const actual = await db.collection(name).countDocuments();
      if (actual !== count) throw new Error(`Unexpected count for ${name}: ${actual} (expected ${count})`);
      total += actual;
      console.log(`${name}: ${actual} PASSED`);
    }
    if (total !== 6579) throw new Error('Unexpected historical total');
    console.log(`MongoDB snapshot: ${names.length} collections, ${total} documents`);
    console.log('Backend MongoDB Connection Test PASSED!');
  } finally {
    await client.close();
  }
}
main().catch((error: unknown) => {
  // Report only known, non-secret validation messages.
  const safe = error instanceof Error && /^(Invalid or missing environment settings:|Collection set does not match|Unexpected count for |Unexpected historical total)/.test(error.message);
  console.error('Backend MongoDB Connection Test FAILED:', safe && error instanceof Error ? error.message : error instanceof Error ? error.name : 'UnknownError');
  process.exitCode = 1;
});
