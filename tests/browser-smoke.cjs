/* Run against tests/serve_local_app_fixture.py. Browser dependency is QA-only. */
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require(path.resolve(process.argv[2] || 'results/egoprop-browser/node_modules/playwright'));
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true});
  const context = await browser.newContext({viewport: {width: 1440, height: 1000}});
  const errors = [];
  context.on('page', p => p.on('pageerror', e => errors.push(e.message)));
  const page = await context.newPage();
  await page.goto('http://127.0.0.1:8011');
  await page.screenshot({path: 'results/egoprop-browser/landing-desktop.png', fullPage: true});
  assert.equal(await page.locator('h1').count(), 1);
  assert.equal(await page.locator('#open-form').count(), 0);
  await page.getByRole('link', {name: 'Start', exact: true}).first().click();
  await page.waitForURL('**/start.html');
  await page.locator('#job-url').fill('http://wrong.test/tasks/7/jobs/63');
  await page.locator('#open-form button').click();
  assert.match(await page.locator('#job-preview').innerText(), /không khớp/);
  await page.locator('#job-url').fill('http://localhost:8080/tasks/7/jobs/63?frame=21&token=do-not-forward');
  const [review] = await Promise.all([context.waitForEvent('page'), page.locator('#open-form button').click()]);
  await review.waitForLoadState();
  assert.equal(new URL(review.url()).searchParams.get('frame'), '21');
  assert.equal(review.url().includes('do-not-forward'), false);
  await review.locator('#track option').filter({hasText: '#19'}).waitFor({state: 'attached'});
  await review.locator('[data-step="1"]').click();
  for (const [field, name] of [['manifest','manifest.json'],['mapping','frames.csv'],['data-root','scans/']]) {
    await review.locator('[data-browse="'+field+'"]').click();
    await review.locator('#browse-list').getByRole('button', {name,exact:true}).click();
    if(field==='data-root') await review.locator('#choose-folder').click();
    assert.equal(await review.locator('#'+field).inputValue(), name.replace(/\/$/,''));
  }
  await review.locator('#track').selectOption('20');
  assert.match(await review.locator('#track-info').innerText(), /#20/);
  await review.locator('#track').selectOption('19');
  await review.locator('#mapping').fill('frames.csv');
  await review.locator('#data-root').fill('scans');
  await review.locator('#scene-form button[type=submit]').click();
  await review.locator('#frame-label').filter({hasText: 'Frame 21'}).waitFor();
  assert.match(await review.locator('#confidence').innerText(), /Chưa có box/);
  await review.locator('[data-step="2"]').click();
  await review.locator('#generate').click();
  await review.locator('#generation-status').filter({hasText: '35 prediction'}).waitFor({timeout: 30000});
  assert.equal(await review.locator('#timeline-strip button').count(), 41);
  await review.locator('[data-step="3"]').click();
  const colors = await review.locator('#timeline-strip button').evaluateAll(buttons =>
    Object.fromEntries(buttons.map(b => [b.classList[0], getComputedStyle(b).backgroundColor])));
  assert.equal(colors.manual,'rgb(65, 115, 138)');
  for (const [level,color] of Object.entries({green:'rgb(38, 118, 83)', yellow:'rgb(231, 172, 66)', red:'rgb(185, 55, 66)'})) {
    if (level in colors) assert.equal(colors[level],color);
  }
  await review.waitForFunction(() => !document.querySelector('#review-next').disabled);
  await review.locator('#bev').focus();
  await review.keyboard.press('Enter');
  await review.locator('#decision-state').filter({hasText:'1/35'}).waitFor();
  await review.waitForFunction(() => !document.querySelector('#undo-review').disabled);
  await review.keyboard.press('Control+z');
  await review.locator('#frame-label').filter({hasText:'Frame 21'}).waitFor();
  await review.locator('#decision-state').filter({hasText:'0/35'}).waitFor();
  for (const width of [1366,1920]) {
    await review.setViewportSize({width,height:width===1366?768:1080});
    assert.ok(await review.evaluate(()=>document.querySelector('.timeline-panel').getBoundingClientRect().bottom<=innerHeight+1));
  }
  await review.setViewportSize({width:1440,height:900});
  await review.keyboard.press('f');
  await review.locator('#tab-info').click();
  await review.locator('#verify-form').evaluate(form => form.closest('details').open = true);
  await review.locator('#frame-link').fill('http://localhost:8080/tasks/7/jobs/63?frame=21');
  await review.locator('#pcd-verified').check();
  await review.locator('#verify-form button').click();
  await review.locator('[data-step="4"]').click();
  await review.locator('#apply-dialog').waitFor({state: 'visible'});
  assert.match(await review.locator('#apply-preview').innerText(), /35 prediction/);
  await review.locator('#confirm-apply').click();
  await review.locator('#review-status').filter({hasText: 'Đã áp dụng'}).waitFor();
  await review.locator('#reload').click();
  await review.locator('#detail-read').filter({hasNotText: 'Chưa tải lại'}).waitFor();
  assert.match(await review.locator('#frame-label').innerText(), /Frame 21/);
  await review.locator('#zoom-in').click();
  await review.locator('#show-points').uncheck();
  await review.locator('#show-points').check();
  await review.screenshot({path: 'results/egoprop-browser/review-desktop.png', fullPage: true});
  for (const target of [page, review]) {
    await target.setViewportSize({width: 390, height: 844});
    assert.ok(await target.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'mobile horizontal overflow');
  }
  await page.screenshot({path: 'results/egoprop-browser/landing-mobile.png', fullPage: true});
  await review.screenshot({path: 'results/egoprop-browser/review-mobile.png', fullPage: true});
  await page.goto('http://127.0.0.1:8011/guide.html');
  assert.equal(await page.locator('h1').count(), 1);
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('Browser smoke passed: launcher, URL validation, BEV, 35 predictions, apply/reload, responsive layouts.');
})().catch(error => {console.error(error); process.exit(1);});
