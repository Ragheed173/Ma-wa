import { test, expect } from '@playwright/test';
const base = process.env.DASHBOARD_URL || 'http://localhost:5173';
test.beforeEach(async ({page})=>{await page.goto(base);await expect(page.getByRole('heading',{name:'Displacement overview'})).toBeVisible();await expect(page.locator('.metrics').first().locator('.metric').first()).toContainText('1,117');});
test('historical overview and comparisons',async({page})=>{
  await expect(page.locator('.metric strong')).toHaveText(['1,117','3,588','6,384','1,064','4','403']);
  await expect(page.locator('#governorates .bar-row')).toHaveCount(11);
  await expect(page.locator('#camps tbody tr')).toHaveCount(3);
});
test('overview empty and reset',async({page})=>{
  await page.getByLabel('From month',{exact:true}).fill('1900-01');await page.getByLabel('To month',{exact:true}).fill('1900-12');
  await page.getByRole('button',{name:'Apply filters',exact:true}).click();
  await expect(page.locator('#governorates')).toContainText('No recorded data');
  await expect(page.locator('.metrics').first().locator('.metric').first().locator('strong')).toHaveText('—');
  await page.getByRole('button',{name:'Reset',exact:true}).click();await expect(page.locator('.metric strong').first()).toHaveText('1,117');
});
test('invalid date range rejected',async({page})=>{
  await page.getByLabel('From month',{exact:true}).fill('2025-12');await page.getByLabel('To month',{exact:true}).fill('2025-01');await page.getByRole('button',{name:'Apply filters',exact:true}).click();
  await expect(page.getByText('Start month must not follow end month.')).toBeVisible();
});
test('daily timeline and UTC date filter',async({page})=>{
  const panel=page.locator('#demolition-timeline');await page.getByRole('link',{name:'Demolition timeline',exact:true}).click();await expect(page.getByRole('link',{name:'Demolition timeline',exact:true})).toHaveAttribute('aria-current','location');
  await panel.getByLabel('Granularity').selectOption('daily');await panel.getByLabel('Governorate').selectOption('Jenin');await panel.getByLabel('From',{exact:true}).fill('2025-01-15');await panel.getByLabel('To (exclusive)',{exact:true}).fill('2025-01-16');await panel.getByRole('button',{name:'Apply dates'}).click();
  await expect(panel.getByText(/1 of 1 rows/)).toBeVisible();await panel.getByText('View underlying data (1 rows)',{exact:true}).click();await expect(panel.locator('tbody tr')).toHaveCount(1);await expect(panel.locator('tbody')).toContainText('2025-01-15');
});
test('coverage pagination and missing values',async({page})=>{
  await page.getByRole('link',{name:'Source coverage',exact:true}).click();
  const panel=page.locator('#context');await expect(panel.locator('.mini-stats strong')).toHaveText(['32','3','55']);await panel.getByText('View regional context (90 rows)',{exact:true}).click();
  await expect(panel.locator('.paginated-table tbody tr')).toHaveCount(10);await expect(panel.locator('.paginated-table tbody')).toContainText('—');await expect(panel.getByText('Page 1 of 9')).toBeVisible();
  await panel.getByRole('button',{name:'Next',exact:true}).click();await expect(panel.getByText('Page 2 of 9')).toBeVisible();await panel.getByRole('button',{name:'Previous',exact:true}).click();await expect(panel.getByText('Page 1 of 9')).toBeVisible();
});
test('algorithm results and candidate filter',async({page})=>{
  await page.getByRole('link',{name:'MinHash LSH',exact:true}).click();
  const minhash=page.locator('#minhash');await expect(minhash.locator('.mini-stats strong').first()).toHaveText('143,577');await expect(minhash.locator('tbody tr')).toHaveCount(10);
  await minhash.getByLabel('Publication lag').selectOption('false');await expect(minhash.locator('tbody tr')).toHaveCount(2);await expect(minhash.locator('tbody')).toContainText('unverified');
  await page.getByRole('link',{name:'Count-Min Sketch',exact:true}).click();await expect(page.locator('#cms tbody tr')).toHaveCount(10);
  await page.getByRole('link',{name:'HyperLogLog',exact:true}).click();await expect(page.locator('#hll .mini-stats strong')).toHaveText(['4,981','4,981','4,981']);
});
test('mobile layout',async({page})=>{
  await page.setViewportSize({width:390,height:844});await expect(page.locator('.metric strong').first()).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();
});

test('workspace navigation and history',async({page})=>{
  await expect(page.locator('#minhash')).toBeHidden();
  await page.getByRole('link',{name:'Governorates',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Governorate comparison',exact:true})).toBeVisible();
  await expect(page.locator('#governorates .bar-row')).toHaveCount(11);
  await expect(page.locator('#camps')).toHaveCount(0);
  await page.getByRole('link',{name:'Camp protection',exact:true}).click();
  await expect(page.locator('#camps tbody tr')).toHaveCount(3);
  await page.goBack();
  await expect(page.getByRole('heading',{name:'Governorate comparison',exact:true})).toBeVisible();
  await page.goto(new URL('#hll',base).href);
  await expect(page.getByRole('heading',{name:'HyperLogLog',exact:true,level:1})).toBeVisible();
  await expect(page.locator('#hll')).toBeVisible();
  await expect(page.locator('#cms')).toBeHidden();
});


test('research comparison details',async({page})=>{
  await page.getByRole('link',{name:'Governorates',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Governorate records',exact:true})).toBeVisible();
  await expect(page.locator('.research-detail tbody tr')).toHaveCount(11);
  await page.getByRole('link',{name:'Camp protection',exact:true}).click();
  await expect(page.locator('.camp-measure-row')).toHaveCount(9);
  await page.getByRole('link',{name:'Source coverage',exact:true}).click();
  await expect(page.locator('.coverage-legend strong')).toHaveText(['35.6%','3.3%','61.1%']);
  await page.getByRole('link',{name:'Demolition timeline',exact:true}).click();
  await expect(page.locator('#demolition-timeline .timeline-summary')).toBeVisible();
  await page.getByRole('link',{name:'Methodology',exact:true}).click();
  await expect(page.locator('.method-grid article')).toHaveCount(4);
});

test('geographic explorer uses filtered API totals',async({page})=>{
  const panel=page.locator('.geo-panel');
  await expect(panel.getByRole('heading',{name:'Geographic distribution'})).toBeVisible();
  await expect(panel.locator('.geo-map path')).toHaveCount(11);
  await panel.getByRole('button',{name:/^Tulkarm:/}).click();
  await expect(panel.locator('dd')).toHaveText(['1,482','39','288']);
  await panel.getByLabel('Map measure').selectOption('total_structures');
  await expect(panel.getByLabel('Map measure')).toHaveValue('total_structures');
  await page.getByLabel('From month',{exact:true}).fill('1900-01');
  await page.getByLabel('To month',{exact:true}).fill('1900-12');
  await page.getByRole('button',{name:'Apply filters',exact:true}).click();
  await expect(panel.locator('dd')).toHaveText(['—','—','—']);
  await expect(panel.locator('.geo-map path[fill="url(#maawa-no-data)"]')).toHaveCount(11);
});


test('map zoom, names and filtered share',async({page})=>{
 const panel=page.locator('.geo-panel');
 await expect(panel.locator('.geo-map path')).toHaveCount(11);
 await expect(panel).toHaveAttribute('translate','no');
 await panel.getByLabel('Governorate',{exact:true}).selectOption('Nablus');
 await expect(panel.getByLabel('Governorate',{exact:true})).toHaveValue('Nablus');
 await expect(panel.locator('dd')).toHaveText(['288','69','241']);
 await expect(panel.locator('.geo-share strong')).toHaveText('4.5%');
 const initial=await panel.locator('svg.geo-map').getAttribute('viewBox');
 await panel.getByRole('button',{name:'Zoom in',exact:true}).click();
 await expect(panel.locator('svg.geo-map')).not.toHaveAttribute('viewBox',initial!);
 await panel.getByRole('button',{name:'Reset map',exact:true}).click();
 await expect(panel.locator('svg.geo-map')).toHaveAttribute('viewBox',initial!);
 await panel.getByLabel('Names',{exact:true}).uncheck();
 await expect(panel.locator('.geo-labels')).toHaveCount(0);
});
test('coverage matrix and CSV export',async({page})=>{
 await page.getByRole('link',{name:'Source coverage',exact:true}).click();
 const panel=page.locator('#context');
 await expect(panel.locator('.coverage-heatmap tbody tr')).toHaveCount(2);
 await expect(panel.locator('.coverage-heatmap .coverage-cell.both[role="img"]')).toHaveCount(32);
 const downloadPromise=page.waitForEvent('download');
 await panel.getByRole('button',{name:'Export coverage CSV'}).click();
 const download=await downloadPromise;
 expect(download.suggestedFilename()).toBe('maawa-regional-coverage.csv');
});

test('native Arabic overview preserves geographic values and language',async({page})=>{
 const panel=page.locator('.geo-panel');
 await expect(panel.locator('.geo-map path')).toHaveCount(11);
 await panel.getByLabel('Governorate',{exact:true}).selectOption('Nablus');
 const paths=await panel.locator('.geo-map path').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('d')));
 await page.getByRole('button',{name:'Switch to Arabic'}).click();
 await expect(page.locator('html')).toHaveAttribute('lang','ar');
 await expect(page.locator('html')).toHaveAttribute('dir','rtl');
 await expect(page.getByRole('heading',{name:'نظرة عامة على النزوح'})).toBeVisible();
 await expect(panel.getByLabel('المحافظة',{exact:true})).toHaveValue('Nablus');
 await expect(panel.locator('dd')).toHaveText(['288','69','241']);
 await expect(panel.locator('.geo-labels')).toContainText('نابلس');
 expect(await panel.locator('.geo-map path').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('d')))).toEqual(paths);
 await panel.getByLabel('المحافظة',{exact:true}).selectOption('Tulkarm');
 await expect(panel.locator('dd')).toHaveText(['1,482','39','288']);
 await page.reload();
 await expect(page.locator('html')).toHaveAttribute('lang','ar');
 await page.getByRole('button',{name:'Switch to English'}).click();
 await expect(page.getByRole('heading',{name:'Displacement overview'})).toBeVisible();
 await expect(page.locator('html')).toHaveAttribute('dir','ltr');
});

test('Arabic analytical timelines keep canonical API filters',async({page})=>{
 await page.getByRole('button',{name:'Switch to Arabic'}).click();
 await page.getByRole('link',{name:'التسلسل الزمني للهدم',exact:true}).click();
 const panel=page.locator('#demolition-timeline');
 await panel.getByLabel('الدقة الزمنية').selectOption('daily');
 await panel.getByLabel('المحافظة',{exact:true}).selectOption('Jenin');
 await expect(panel.getByLabel('المحافظة',{exact:true})).toHaveValue('Jenin');
 await panel.getByLabel('من',{exact:true}).fill('2025-01-15');
 await panel.getByLabel('إلى (غير شامل)',{exact:true}).fill('2025-01-16');
 await panel.getByRole('button',{name:'تطبيق التواريخ'}).click();
 await expect(panel.getByText('عرض البيانات الأصلية (1 صفًا)',{exact:true})).toBeVisible();
 await panel.getByText('عرض البيانات الأصلية (1 صفًا)',{exact:true}).click();
 await expect(panel.locator('tbody tr')).toHaveCount(1);
 await expect(panel.locator('tbody')).toContainText('2025-01-15');
 await page.getByRole('button',{name:'Switch to English'}).click();
 await expect(panel.getByLabel('Governorate',{exact:true})).toHaveValue('Jenin');
 await expect(panel.getByLabel('Granularity')).toHaveValue('daily');
});

test('Arabic coverage and algorithms retain historical counts',async({page})=>{
 await page.getByRole('button',{name:'Switch to Arabic'}).click();
 await page.getByRole('link',{name:'تغطية المصادر',exact:true}).click();
 const context=page.locator('#context');
 await expect(context.locator('.mini-stats strong')).toHaveText(['32','3','55']);
 await expect(context.getByRole('heading',{name:'مصفوفة التغطية الشهرية'})).toBeVisible();
 await context.getByLabel('المحافظة',{exact:true}).selectOption('Jenin');
 await expect(context.locator('.coverage-heatmap tbody tr')).toHaveCount(1);
 await expect(context.getByRole('button',{name:'تنزيل تغطية المصادر بصيغة CSV'})).toBeVisible();
 await page.getByRole('link',{name:'MinHash LSH',exact:true}).click();
 const minhash=page.locator('#minhash');
 await minhash.getByLabel('الفاصل الزمني للنشر').selectOption('false');
 await expect(minhash.locator('tbody tr')).toHaveCount(2);
 await expect(minhash.locator('tbody')).toContainText('غير متحقق منه');
 await page.getByRole('link',{name:'Count-Min Sketch',exact:true}).click();
 await expect(page.locator('#cms tbody')).toContainText('demolition');
 await page.getByRole('link',{name:'HyperLogLog',exact:true}).click();
 await expect(page.locator('#hll .mini-stats strong')).toHaveText(['4,981','4,981','4,981']);
});

test('theme and navigation preferences persist without changing historical totals',async({page})=>{
 await page.getByRole('button',{name:'Switch to dark mode'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await page.getByRole('button',{name:'Collapse navigation'}).click();
 await expect(page.locator('#workspace-navigation')).toBeHidden();
 await page.reload();
 await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
 await expect(page.locator('#workspace-navigation')).toBeHidden();
 await expect(page.locator('.metric strong')).toHaveText(['1,117','3,588','6,384','1,064','4','403']);
 await page.getByRole('button',{name:'Expand navigation'}).click();
 await expect(page.locator('#workspace-navigation')).toBeVisible();
 await page.getByRole('button',{name:'Switch to light mode'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme','light');
});

test('research architecture and source catalog support both languages',async({page})=>{
 await page.getByRole('link',{name:'Pipeline architecture',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Pipeline architecture',exact:true})).toBeVisible();
 await page.locator('#pipeline').getByRole('button',{name:/MongoDB.*6,579 documents/}).click();
 await expect(page.locator('.pipeline-inspector')).toContainText('16 collections · 6,579 documents');
 await page.getByRole('link',{name:'Data sources',exact:true}).click();
 await expect(page.locator('.inventory-count')).toHaveText(['1,117','2,781','442','129','11']);
 await page.getByRole('button',{name:'Switch to Arabic'}).click();
 await expect(page.getByRole('heading',{name:'مصادر البيانات',exact:true})).toBeVisible();
 await expect(page.locator('.inventory-count')).toHaveText(['1,117','2,781','442','129','11']);
 await page.getByRole('link',{name:'معمارية مسار البيانات',exact:true}).click();
 await expect(page.locator('#pipeline')).toBeVisible();
 await page.getByRole('button',{name:'التبديل إلى الوضع الداكن'}).click();
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();
});
