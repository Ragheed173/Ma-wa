import type { Db, Document, Sort } from 'mongodb';

export const demolitionFields = ['incident_records', 'total_structures', 'total_displaced'];
export const protectionFields = ['protection_records', 'destruction_reports', 'damage_reports', 'unknown_destruction_records'];
const options = { maxTimeMS: 10000 };
export type Page = { limit: number; offset: number };

export class AnalyticsRepository {
  constructor(private readonly db: Db) {}

  async summarize(collection: string, filter: Document, fields: string[], location?: string) {
    const group: Document = { _id: location ? `$${location}` : null, source_rows: { $sum: 1 } };
    const project: Document = { _id: 0, source_rows: 1 };
    for (const field of fields) {
      group[field] = { $sum: `$${field}` };
      project[field] = 1;
    }
    if (location) project[location] = '$_id';
    const pipeline: Document[] = [{ $match: filter }, { $group: group }, { $project: project }];
    if (location) pipeline.push({ $sort: { [location === 'governorate' ? 'total_displaced' : fields[0]]: -1, [location]: 1 } });
    return this.db.collection(collection).aggregate(pipeline, options).toArray();
  }

  async page(collection: string, filter: Document, sort: Sort, page: Page, projection: Document = { _id: 0 }) {
    const coll = this.db.collection(collection);
    const [rows, total] = await Promise.all([
      coll.find(filter, { projection, ...options }).sort(sort).skip(page.offset).limit(page.limit).toArray(),
      coll.countDocuments(filter, options),
    ]);
    return { rows, total };
  }

  async all(collection: string, sort: Sort, projection: Document = { _id: 0 }) {
    return this.db.collection(collection).find({}, { projection, ...options }).sort(sort).toArray();
  }

  async one(collection: string, projection: Document = { _id: 0 }) {
    return this.db.collection(collection).findOne({}, { projection, ...options });
  }

  async count(collection: string, filter: Document) {
    return this.db.collection(collection).countDocuments(filter, options);
  }
}
