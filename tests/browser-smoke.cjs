/* Run against tests/serve_local_app_fixture.py. Browser dependency is QA-only. */
const baseUrl = 'http://127.0.0.1:' + (process.env.EGOPROP_TEST_PORT || 8011);
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require(path.resolve(process.argv[2] || 'results/egoprop-browser/node_modules/playwright'));
(async () => {
  const browser = await chromium.launch({channel: 'msedge', headless: true, args: ['--disable-gpu']});
  const context = await browser.newContext({viewport: {width: 1440, height: 1000}});
  const errors = [];
  context.on('page', p => p.on('pageerror', e => errors.push(e.message)));
  const page = await context.newPage();
  await page.goto(baseUrl);
  await page.screenshot({path: 'results/egoprop-browser/landing-desktop.png', fullPage: true});
  assert.equal(await page.locator('h1').count(), 1);
  assert.equal(await page.locator('#open-form').count(), 0);
  await page.getByRole('link', {name: 'Start', exact: true}).first().click();
  await page.waitForURL('**/login');
  // A legacy cookie scoped to /api must not hide the current login cookie.
  await context.addCookies([{
    name:'egoprop_session', value:'stale-other-local-service',
    domain:new URL(baseUrl).hostname, path:'/api'
  }]);
  await page.locator('#username').fill('tester');
  await page.locator('#password').fill('wrong');
  await page.locator('#submit').click();
  await page.getByRole('alert').filter({hasText: 'Invalid fixture credentials'}).waitFor();
  await page.locator('#password').fill('fixture-password');
  await page.locator('#submit').click();
  await page.waitForURL('**/task.html');
  await page.goto(baseUrl + '/login');
  await page.waitForURL('**/task.html');
  await page.locator('#logout').click();
  await page.waitForURL('**/login');
  assert.equal((await context.request.get(baseUrl + '/api/status').then(r=>r.json())).authenticated, false);
  await page.locator('#username').fill('tester');
  await page.locator('#password').fill('fixture-password');
  await page.locator('#submit').click();
  await page.waitForURL('**/task.html');
  assert.equal(await page.locator('#bev').count(), 0);
  await page.getByLabel('Địa chỉ task CVAT').fill('http://localhost:8080/tasks/7');
  await page.getByRole('button', {name:'Tiếp tục'}).click();
  await page.waitForURL('**/open?**job=63');
  await page.locator('#context-title').filter({hasText:'Job 63'}).waitFor();
  await page.locator('#settings[open]').waitFor();
  assert.equal(await page.locator('[data-step]').count(), 4);
  // Extension deep links enter the same workspace with a preselected frame.
  const review = await context.newPage();
  await review.goto(baseUrl + '/open?origin=http://localhost:8080&task=7&job=63&frame=21');
  await review.locator('#context-title').filter({hasText:'Job 63'}).waitFor();

  await review.locator('#settings[open]').waitFor();
  await review.getByLabel('Bộ dữ liệu').selectOption('fixture');
  await review.locator('#settings .close-dialog').click();
  await review.getByRole('button', {name: 'Cài đặt', exact: true}).click();
  await review.getByRole('dialog', {name: 'Cài đặt workspace'}).waitFor();
  assert.equal(await review.locator('#track').evaluate(el => el === document.activeElement), true);
  await review.locator('#track').selectOption('20');
  assert.match(await review.locator('#track-info').innerText(), /#20/);
  await review.locator('#track').selectOption('19');
  await review.locator('#scene-form button[type=submit]').click();
  await review.locator('#frame-label').filter({hasText: 'Frame 21'}).waitFor();
  assert.match(await review.locator('#confidence').innerText(), /Chưa có box/);
  await review.setViewportSize({width:390,height:844});
  await review.locator('#edit-step').click();
  await review.waitForFunction(() => !document.querySelector('#box-value-0').disabled);
  assert.equal(await review.locator('#edit-mode').getAttribute('aria-pressed'), 'true');
  assert.ok(await review.locator('.timeline-panel').isVisible());
  await review.screenshot({path:'results/egoprop-browser/guided-edit.png'});
  const x = review.locator('#box-value-0');
  await x.fill(String(Number(await x.inputValue()) + 0.05));
  assert.ok(await review.locator('#generate').isDisabled());
  await x.press('Tab');
  await review.waitForFunction(() => !document.querySelector('#generate').disabled);
  await review.locator('#timeline-strip button').nth(21).click();
  await review.locator('#frame-label').filter({hasText: 'Frame 21'}).waitFor();
  await review.setViewportSize({width:1366,height:768});
  await page.goto(baseUrl + '/open?task=7&job=63');
  await page.waitForFunction(() => document.body.dataset.scene === 'open');
  assert.equal(await page.locator('#settings[open]').count(), 0);
  await page.goto(baseUrl + '/');
  await review.locator('#generate').click();
  await review.locator('#generation-status').filter({hasText: '35 prediction'}).waitFor({state:'attached', timeout: 30000});
  assert.equal(await review.locator('#timeline-strip button').count(), 41);
  await review.locator('.inspector-menu summary').click();
  await review.locator('#tab-review').click();
  const colors = await review.locator('#timeline-strip button').evaluateAll(buttons =>
    Object.fromEntries(buttons.map(b => [b.classList[0], getComputedStyle(b).backgroundColor])));
  assert.equal(colors.manual,'rgb(65, 115, 138)');
  for (const [level,color] of Object.entries({green:'rgb(38, 118, 83)', yellow:'rgb(231, 172, 66)', red:'rgb(185, 55, 66)'})) {
    if (level in colors) assert.equal(colors[level],color);
  }
  assert.equal(await review.locator('#review-next').isVisible(), false);
  for (const [width,height] of [[1366,768],[1920,1080],[2560,1440],[1092,614]]) {
    await review.setViewportSize({width,height});
    const layout = await review.evaluate(() => {
      const steps = document.querySelector('.workflow').getBoundingClientRect();
      return document.documentElement.scrollWidth <= innerWidth &&
        steps.bottom <= document.querySelector('.workarea').getBoundingClientRect().top + 1 &&
        document.querySelector('.timeline-panel').getBoundingClientRect().bottom <= innerHeight;
    });
    assert.ok(layout, 'Workspace layout at ' + width);
  }
  await review.setViewportSize({width:1366,height:768});
  assert.deepEqual(await review.locator('.workflow [data-step]').allTextContents(), ['1','2','3','4']);
  assert.equal(await review.locator('#review-step').getAttribute('aria-current'), 'step');
  assert.ok(await review.locator('.workflow [data-step]').evaluateAll(buttons =>
    buttons.every(button => getComputedStyle(button).backgroundColor === 'rgba(0, 0, 0, 0)')));
  await review.locator('#review-step').focus();
  await review.locator('#workflow-tip-3').waitFor({state:'visible'});
  await review.locator('#bev').focus();
  await review.locator('.workflow ol').evaluate(async el => {
    await Promise.all(el.getAnimations({subtree:true}).map(animation => animation.finished));
  });
  await review.screenshot({path:'results/egoprop-browser/numeric-tabs-dark.png'});
  await review.locator('#theme-switch').click();
  await review.screenshot({path:'results/egoprop-browser/numeric-tabs-light.png'});
  await review.locator('#theme-switch').click();
  await review.locator('#corner-edit').click();
  const editX = review.locator('#box-value-0');
  await editX.fill(String(Number(await editX.inputValue()) + .25));
  await editX.press('Tab');
  await review.waitForFunction(() => !document.querySelector('#undo-box').disabled);
  await review.locator('#review-step').click();
  assert.ok(await review.locator('#finish-export').isEnabled());
  await review.locator('#apply-step').click();
  await review.locator('#apply-dialog').waitFor();
  assert.match(await review.locator('#apply-preview').innerText(), /35 đề xuất/);
  await review.screenshot({path:'results/egoprop-browser/v4-apply.png'});
  await review.locator('#cancel-apply').click();
  await review.locator('#timeline-strip button').nth(21).click();
  await review.locator('#frame-label').filter({hasText:'Frame 21'}).waitFor();
  await review.keyboard.press('f');
  await review.locator('.inspector-menu summary').click();
  await review.locator('#tab-info').click();
  await review.locator('#verify-form').evaluate(form => form.closest('details').open = true);
  await review.locator('#frame-link').fill('http://localhost:8080/tasks/7/jobs/63?frame=21');
  await review.locator('#pcd-verified').check();
  await review.locator('#verify-form button').click();
  await review.locator('#finish-export').click();

  await review.locator('#apply-dialog').waitFor({state: 'visible'});
  assert.match(await review.locator('#apply-preview').innerText(), /35 đề xuất/);
  await review.locator('#confirm-apply').click();
  await review.locator('#review-status').filter({hasText: 'Đã áp dụng'}).waitFor();
  await review.locator('#reload').click();
  await review.locator('#detail-read').filter({hasNotText: 'Chưa tải lại'}).waitFor({state:'attached'});
  assert.match(await review.locator('#frame-label').innerText(), /Frame 21/);
  await review.locator('#settings-button').click();
  await review.locator('.camera-settings').evaluate(el => el.closest('details').open = true);
  await review.locator('#zoom-in').click();
  await review.locator('#show-points').uncheck();
  await review.locator('#show-points').check();
  await review.locator('#settings .close-dialog').click();
  await review.screenshot({path: 'results/egoprop-browser/review-desktop.png', fullPage: true});
  for (const target of [page, review]) {
    await target.setViewportSize({width: 390, height: 844});
    assert.ok(await target.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'mobile horizontal overflow');
  }
  await page.screenshot({path: 'results/egoprop-browser/landing-mobile.png', fullPage: true});
  await review.screenshot({path: 'results/egoprop-browser/review-mobile.png', fullPage: true});
  await review.locator('#logout').click();
  await review.waitForURL('**/login');
  assert.equal((await context.request.get(baseUrl + '/api/status').then(r=>r.json())).authenticated, false);
  await page.goto(baseUrl + '/guide.html');
  assert.equal(await page.locator('h1').count(), 1);
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('Browser smoke passed: launcher, URL validation, BEV, 35 predictions, apply/reload, responsive layouts.');
})().catch(error => {console.error(error); process.exit(1);});
