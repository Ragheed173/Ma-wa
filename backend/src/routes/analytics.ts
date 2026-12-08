import { Router } from 'express';
import type { Db } from 'mongodb';
import { AnalyticsRepository } from '../repositories/analytics.js';
import { AnalyticsService, schemas } from '../services/analytics.js';
import { endpoint } from '../controllers/analytics.js';

export function analyticsRouter(db: Db) {
  const router = Router();
  const s = new AnalyticsService(new AnalyticsRepository(db));
  router.get('/overview', endpoint(schemas.overview,q=>s.overview(q)));
  router.get('/governorates', endpoint(schemas.governorates,q=>s.grouped(q,false)));
  router.get('/camps', endpoint(schemas.camps,q=>s.grouped(q,true)));
  router.get('/demolitions/monthly', endpoint(schemas.demolitionMonthly,q=>s.timeline(q,'monthly_demolitions','governorate',false)));
  router.get('/demolitions/daily', endpoint(schemas.demolitionDaily,q=>s.timeline(q,'daily_demolitions','governorate',true)));
  router.get('/protection/monthly', endpoint(schemas.protectionMonthly,q=>s.timeline(q,'monthly_protection','camp_name',false)));
  router.get('/protection/daily', endpoint(schemas.protectionDaily,q=>s.timeline(q,'daily_protection','camp_name',true)));
  router.get('/context', endpoint(schemas.context,q=>s.timeline(q,'monthly_regional_context','governorate',false)));
  router.get('/algorithms/minhash', endpoint(schemas.minhash,q=>s.minhash(q)));
  router.get('/algorithms/cms', endpoint(schemas.cms,()=>s.cms()));
  router.get('/algorithms/hll', endpoint(schemas.hll,()=>s.hll()));
  return router;
}
