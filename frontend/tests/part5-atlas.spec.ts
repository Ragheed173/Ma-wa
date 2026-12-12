import {test,expect} from '@playwright/test';
const base=(process.env.DASHBOARD_URL||'http://127.0.0.1:5173').replace(/\/$/,'');
test('unified navigation keeps V1 and reads V2 overview',async({page})=>{await page.goto(base);await expect(page.locator('.metric strong').first()).toHaveText('1,117');await page.getByRole('link',{name:'Expansion overview',exact:true}).click();await expect(page.locator('.atlas-kpi strong')).toHaveText(['3,028','3','1,521','64','5']);await page.getByRole('link',{name:'Overview',exact:true}).click();await expect(page.locator('.metric strong').first()).toHaveText('1,117');});
test('thematic date and theme filters, gap and reset',async({page})=>{
  await page.goto(base+'/#v2-thematic');
  const total=page.getByTestId('v2-filter-total');
  const theme=page.getByRole('combobox',{name:'Theme',exact:true});
  const region=page.getByRole('combobox',{name:'Region',exact:true});
  const from=page.getByLabel('From month',{exact:true});
  const to=page.getByLabel('To month',{exact:true});
  const apply=page.getByRole('button',{name:'Apply filters',exact:true});
  const panel=page.locator('.atlas-panel').filter({has:page.getByRole('heading',{name:'Theme memberships',exact:true})});
  const bars=panel.locator('.atlas-bar-row');
  await expect(total).toHaveText('3,028');
  await expect(bars).toHaveCount(3);
  await theme.selectOption('food');
  const [response]=await Promise.all([
    page.waitForResponse(r=>{const u=new URL(r.url());return u.pathname==='/api/v2/thematic/themes'&&u.searchParams.get('theme')==='food'&&r.ok();}),
    apply.click()
  ]);
  const result=await response.json();
  expect(result.data.length).toBeGreaterThan(0);
  expect(result.data.every((r:{theme:string})=>r.theme==='food')).toBeTruthy();
  await expect(bars).toHaveCount(1);
  await expect(bars.first()).toContainText(/food/i);
  // Theme membership filtering must not alter the distinct regional-ID total.
  await expect(total).toHaveText('3,028');
  await region.selectOption('West Bank');
  const [regional]=await Promise.all([
    page.waitForResponse(r=>{const u=new URL(r.url());return u.pathname==='/api/v2/thematic/monthly'&&u.searchParams.get('region')==='West Bank'&&r.ok();}),
    apply.click()
  ]);
  const regionalData=await regional.json();
  expect(regionalData.data.length).toBeGreaterThan(0);
  expect(regionalData.data.every((r:{region:string})=>r.region==='West Bank')).toBeTruthy();
  const regionalTotal=regionalData.data.reduce((n:number,r:{distinct_publisher_ids:number|string})=>n+Number(r.distinct_publisher_ids),0);
  await expect(total).toHaveText(new Intl.NumberFormat('en').format(regionalTotal));
  await from.fill('1900-01');
  await to.fill('1900-12');
  await apply.click();
  await expect(total).toHaveText('—');
  await page.getByRole('button',{name:'Reset',exact:true}).click();
  await expect(total).toHaveText('3,028');
  await expect(theme).toHaveValue('');
  await expect(region).toHaveValue('');
  await expect(from).toHaveValue('');
  await expect(to).toHaveValue('');
  await expect(bars).toHaveCount(3);
});
test('camp data and published source links',async({page})=>{await page.goto(base+'/#v2-damage');await expect(page.locator('.atlas-damage')).toHaveCount(3);await expect(page.locator('.atlas-damage-value')).toHaveText(['680','434','407']);await expect(page.locator('.atlas-damage .atlas-link')).toHaveCount(3);});
test('algorithm comparison tabs',async({page})=>{await page.goto(base+'/#v2-algorithms');await expect(page.locator('.atlas-panel')).toContainText('214,809');await page.getByRole('button',{name:'Count-Min Sketch',exact:true}).click();await expect(page.locator('.atlas-panel')).toContainText('126,514');await page.getByRole('button',{name:'HyperLogLog',exact:true}).click();await expect(page.locator('.atlas-panel')).toContainText('5,167');});
test('Arabic RTL, dark mode and responsive page',async({page})=>{await page.goto(base+'/#v2-overview');await expect(page.locator('.atlas-kpi strong').first()).toHaveText('3,028');await page.getByRole('button',{name:'Switch to Arabic'}).click();await expect(page.locator('html')).toHaveAttribute('dir','rtl');await expect(page.getByRole('heading',{name:'التوسّع البحثي',level:1})).toBeVisible();await page.getByRole('button',{name:'التبديل إلى الوضع الداكن'}).click();await expect(page.locator('html')).toHaveAttribute('data-theme','dark');await page.setViewportSize({width:390,height:844});await expect(page.locator('.atlas-kpi strong').first()).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBeTruthy();});
test('V2 API failure does not render fake data',async({page})=>{await page.route('**/api/v2/overview',r=>r.fulfill({status:503,contentType:'application/json',body:'{}'}));await page.goto(base+'/#v2-overview');await expect(page.locator('.atlas-error')).toBeVisible();await expect(page.locator('.atlas-kpi')).toHaveCount(0);});
