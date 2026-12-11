/* Run against tests/serve_local_app_fixture.py. Browser dependency is QA-only. */
const baseUrl = 'http://127.0.0.1:' + (process.env.EGOPROP_TEST_PORT || 8011);
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require(path.resolve(process.argv[2] || 'results/egoprop-browser/node_modules/playwright'));
async function guideScreenshot(page, name) {
  const element = page.locator('.egoprop-tour, #workspace-guide[open]').first();
  await element.evaluate(async el => {
    await Promise.all(el.getAnimations({subtree:true}).map(animation => animation.finished.catch(() => {})));
  });
  await page.screenshot({path:'results/egoprop-browser/guide-' + name + '.png', animations:'disabled'});
}

async function checkWorkspaceGuide(page, sceneOpen) {
  const requests = [];
  const record = request => {
    if (new URL(request.url()).pathname.startsWith('/api/')) requests.push(request.method() + ' ' + new URL(request.url()).pathname);
  };
  const snapshot = () => page.evaluate(() => ({
    frame:document.querySelector('#timeline').value,
    step:document.querySelector('[aria-current=step]')?.dataset.step,
    view:[view.x, view.y, view.scale], dirty:boxDirty,
    editing:editMode, revision:session?.revision
  }));
  const before = await snapshot();
  page.on('request', record);
  await page.context().setOffline(true);
  for (const exit of ['#guide-later', '[aria-label="Đóng hướng dẫn"]']) {
    await page.locator('#help-button').click();
    await page.locator('#workspace-guide').locator(exit).click();
    assert.ok(await page.locator('#workspace-guide').isHidden());
  }
  await page.locator('#help-button').click();
  const welcome = page.locator('#workspace-guide[open]');
  await welcome.waitFor();
  if (sceneOpen) {
    await guideScreenshot(page,'welcome');
    await page.locator('body').evaluate(el => {el.dataset.theme='light';});
    await guideScreenshot(page,'welcome-light');
    await page.locator('body').evaluate(el => {el.dataset.theme='dark';});
  }
  await welcome.locator('#guide-start').click();
  const popover = page.locator('.egoprop-tour');
  await popover.waitFor();
  const count = Number((await popover.locator('.driver-popover-progress-text').innerText()).split('/')[1]);
  assert.equal(count, sceneOpen ? 8 : 3);
  for (let i=0; i<count; i++) {
    await popover.locator('.driver-popover-progress-text').filter({hasText:`${i+1} / ${count}`}).waitFor();
    await page.locator('.driver-overlay').waitFor();
    const target = page.locator('.driver-active-element');
    assert.ok(await target.evaluate(el => el.closest('[inert]') !== null));
    if (sceneOpen && [0,4,5,7].includes(i)) {
      const name = {0:'workflow',4:'timeline',5:'inspector',7:'apply'}[i];
      await guideScreenshot(page, name);
    }
    if (i === 4 && sceneOpen) {
      const size = page.viewportSize();
      await page.setViewportSize({width:390,height:844});
      await page.locator('body').evaluate(el => {el.dataset.theme='light';});
      await page.waitForFunction(() => {
        const r = document.querySelector('.egoprop-tour').getBoundingClientRect();
        return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight;
      });
      await guideScreenshot(page,'mobile-light');
      await page.locator('body').evaluate(el => {el.dataset.theme='dark';});
      await page.setViewportSize(size);
    }
    if (i===0) { await page.keyboard.press('e'); await page.keyboard.press('f'); await page.keyboard.press('w'); }
    await popover.locator('.driver-popover-next-btn').click();
  }
  await welcome.getByRole('heading',{name:'Đã hoàn tất hướng dẫn'}).waitFor();
  if (sceneOpen) await guideScreenshot(page,'done');
  await welcome.getByRole('button',{name:'Trở về workspace'}).click();
  assert.equal(await page.locator('.driver-overlay, .egoprop-tour, body > [inert]').count(),0);
  await page.locator('#help-button').click();
  await welcome.locator('#guide-shortcuts').click();
  await page.locator('#shortcut-help[open]').waitFor();
  await page.keyboard.press('Escape');
  await page.locator('#shortcut-help').waitFor({state:'hidden'});
  assert.deepEqual(await snapshot(),before);
  assert.deepEqual(requests,[]);
  page.off('request',record);
  await page.context().setOffline(false);
}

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
  await page.getByRole('link', {name: 'Mở workspace', exact: true}).first().click();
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
  await page.locator('#settings[open]').waitFor();
  await page.locator('#settings .close-dialog').click();
  await checkWorkspaceGuide(page, false);
  assert.equal(await page.locator('[data-step]').count(), 4);
  // Extension deep links enter the same workspace with a preselected frame.
  const review = await context.newPage();
  await review.goto(baseUrl + '/open?origin=http://localhost:8080&task=7&job=63&frame=21');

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
  await review.locator('#timeline[aria-valuetext^="Frame 21 "]').waitFor();
  assert.match(await review.locator('#confidence').innerText(), /Chưa có box/);
  const transport = review.locator('.playback-controls');
  for (const width of [1366, 390]) {
    await review.setViewportSize({width, height: 844});
    const panel = await review.locator('.timeline-panel').boundingBox();
    const controls = await transport.boundingBox();
    const heading = await review.locator('.timeline-heading').boundingBox();
    assert.ok(Math.abs(controls.x + controls.width / 2 - panel.x - panel.width / 2) <= 1);
    assert.ok(heading.x + heading.width <= controls.x || heading.y + heading.height <= controls.y);
  }
  await review.setViewportSize({width:1440, height:1000});
  const player = transport.locator('#play');
  const timelineFrames = review.locator('#timeline-strip button');
  const waitFrame = n => review.locator(`#timeline[aria-valuetext^="Frame ${n} "]`).waitFor();
  assert.ok(await transport.locator('#next-warning').isDisabled());
  await timelineFrames.first().click();
  await waitFrame(0);
  assert.ok(await transport.locator('#previous').isDisabled());
  await transport.locator('#next').click();
  await waitFrame(1);
  await transport.locator('#previous').click();
  await waitFrame(0);
  await player.focus();
  await transport.locator('#play-tip').waitFor();
  await player.press('Space');
  await transport.getByRole('button', {name:'Tạm dừng'}).waitFor();
  await review.waitForFunction(() => Number(document.querySelector('#timeline').value) > 0);
  await player.press('Space');
  assert.equal(await player.getAttribute('aria-label'), 'Phát');
  await player.click();
  await review.locator('#help-button').click();
  await review.locator('#workspace-guide[open]').waitFor();
  assert.equal(await player.getAttribute('aria-label'), 'Phát');
  await review.keyboard.press('Escape');
  assert.equal(await player.getAttribute('aria-label'), 'Phát');
  await timelineFrames.nth(39).click();
  await waitFrame(39);
  await player.click();
  await waitFrame(40);
  await review.waitForFunction(() => document.querySelector('#play').disabled);
  assert.ok(await transport.locator('#next').isDisabled());
  assert.equal(await player.getAttribute('aria-label'), 'Phát');
  await timelineFrames.nth(21).click();
  await waitFrame(21);
  await review.emulateMedia({reducedMotion:'reduce'});
  for (const theme of ['light','dark']) {
    await review.locator('body').evaluate((el, value) => {el.dataset.theme = value;}, theme);
    const previous = transport.locator('#previous');
    assert.equal(await previous.evaluate(el => getComputedStyle(el).transitionDuration), '0s');
    if (theme === 'dark') {
      assert.equal(await previous.evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(36, 51, 55)');
      assert.equal(await transport.locator('#next-warning').evaluate(el => getComputedStyle(el).color), 'rgb(98, 118, 113)');
    }
    await previous.focus();
    const tooltip = await transport.locator('#previous-tip').boundingBox();
    const button = await transport.locator('#previous').boundingBox();
    assert.ok(tooltip && tooltip.y + tooltip.height < button.y);
    assert.deepEqual([button.width,button.height], [34,34]);
    assert.equal((await transport.locator('#next-warning').boundingBox()).width, 42);
    await review.screenshot({path:`results/egoprop-browser/timeline-${theme}.png`});
  }
  await review.emulateMedia({reducedMotion:'no-preference'});
  await review.setViewportSize({width:390,height:844});
  await review.locator('#edit-step').click();
  await review.waitForFunction(() => !document.querySelector('#box-value-0').disabled);
  assert.equal(await review.locator('#corner-edit').getAttribute('aria-pressed'), 'true');
  assert.ok(await review.locator('.timeline-panel').isVisible());
  await review.screenshot({path:'results/egoprop-browser/guided-edit.png'});
  const x = review.locator('#box-value-0');
  await x.fill(String(Number(await x.inputValue()) + 0.05));
  await review.locator('#help-button').click();
  await review.locator('#guide-start').click();
  await review.locator('.egoprop-tour').waitFor();
  await review.keyboard.press('Escape');
  assert.ok(await review.evaluate(() => boxDirty && document.activeElement.id === 'box-value-0'));

  assert.ok(await review.locator('#generate').isDisabled());
  await x.press('Tab');
  await review.waitForFunction(() => !document.querySelector('#generate').disabled);
  await review.locator('#timeline-strip button').nth(21).click();
  await review.locator('#timeline[aria-valuetext^="Frame 21 "]').waitFor();
  await review.setViewportSize({width:1366,height:768});
  await page.goto(baseUrl + '/open?task=7&job=63');
  await page.waitForFunction(() => document.body.dataset.scene === 'open');
  assert.equal(await page.locator('#settings[open]').count(), 0);
  await page.goto(baseUrl + '/');
  await checkWorkspaceGuide(review, true);
  await review.locator('#workflow-next').click();
  await review.locator('#generation-status').filter({hasText: '35 prediction'}).waitFor({state:'attached', timeout: 30000});
  assert.equal(await review.locator('#timeline-strip button').count(), 41);
  await review.waitForFunction(() => !loadingFrame && session?.generated && !busy);
  await review.emulateMedia({reducedMotion:'reduce'});
  const originalFrame = await review.locator('#timeline').inputValue();
  const callsDuringTour = [];
  const watch = req => {if (req.url().includes('/api/')) callsDuringTour.push(req.url());};
  review.on('request', watch);
  for (let attempt = 0; attempt < 10; attempt++) {
    await review.locator('#help-button').click();
    await review.locator('#guide-start').click();
    const popover = review.locator('.egoprop-tour');
    await popover.waitFor();
    await review.keyboard.press('ArrowRight');
    await popover.locator('.driver-popover-progress-text').filter({hasText:'2 / 8'}).waitFor();
    await review.keyboard.press('ArrowLeft');
    await popover.locator('.driver-popover-progress-text').filter({hasText:'1 / 8'}).waitFor();
    await review.keyboard.press('Escape');
    await popover.waitFor({state:'hidden'});
    assert.equal(await review.locator('.driver-overlay,body > [inert]').count(),0);
  }
  review.off('request',watch);
  assert.deepEqual(callsDuringTour,[]);
  assert.equal(await review.locator('#timeline').inputValue(), originalFrame);
  await review.emulateMedia({reducedMotion:'no-preference'});

  const warnings = review.locator('#timeline-strip :is(button.red, button.yellow)');
  if (await warnings.count()) {
    const beforeWarning = Number(await review.locator('#timeline').inputValue());
    const firstWarning = Number((await warnings.first().getAttribute('aria-label')).match(/Frame (\d+)/)[1]);
    await timelineFrames.last().click();
    await waitFrame(40);
    if (firstWarning !== 40) {
      await transport.locator('#next-warning').click();
      await waitFrame(firstWarning);
    }
    await timelineFrames.nth(beforeWarning).click();
    await waitFrame(beforeWarning);
  }
  await review.locator('.inspector-menu summary').click();
  await review.locator('#tab-review').click();
  const colors = await review.locator('#timeline-strip button').evaluateAll(buttons =>
    Object.fromEntries(buttons.map(b => [b.classList[0], getComputedStyle(b).backgroundColor])));
  assert.equal(colors.keyframe,'rgb(103, 212, 222)');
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
  assert.equal(await review.locator('.workbar #inspector-button, .workbar #theme-switch').count(), 0);
  await review.locator('#corner-edit').click();
  const editX = review.locator('#box-value-0');
  const editedTile = review.locator('#timeline-strip button.active');
  const beforeSave = await editedTile.innerText();
  assert.notEqual(beforeSave, 'M');
  const originalX = Number(await editX.inputValue());
  await review.route('**/api/edit-box', route => route.fulfill({
    status:409, contentType:'application/json', body:JSON.stringify({error:'Lỗi lưu mô phỏng'})
  }), {times:1});
  const failedSave = review.waitForResponse(r => r.url().endsWith('/api/edit-box') && r.status() === 409);
  await editX.fill(String(originalX + .1));
  await editX.press('Tab');
  await failedSave;
  await review.waitForFunction(() => !document.querySelector('#save-box').disabled);
  assert.equal(await editedTile.innerText(), beforeSave);

  await editX.fill(String(originalX + .25));
  await editX.press('Tab');
  await review.waitForFunction(() => document.querySelector('#box-edit-status').textContent.includes('Đã lưu'));
  assert.equal(await editedTile.innerText(), 'M');
  assert.match(await editedTile.getAttribute('aria-label'), /Manual · Chỉnh sửa trên EgoProp\s+Đã lưu trong phiên/);
  assert.equal(await review.locator('.timeline-legend span').count(), 6);
  await review.mouse.move(0,0);
  await review.emulateMedia({reducedMotion:'reduce'});
  for (const theme of ['light','dark']) {
    await review.locator('body').evaluate((el,t) => {el.dataset.theme=t;}, theme);
    await editedTile.focus();
    const tip = review.locator('#frame-tooltip');
    const bounds = await editedTile.boundingBox();
    const tipBounds = await tip.boundingBox();
    assert.ok(tipBounds && tipBounds.y + tipBounds.height <= bounds.y);
    assert.equal(await editedTile.evaluate(el => getComputedStyle(el).backgroundColor), 'rgb(231, 160, 205)');
    assert.equal(await editedTile.evaluate(el => getComputedStyle(el).outlineColor),
      theme === 'dark' ? 'rgb(255, 255, 255)' : 'rgb(20, 34, 42)');
    await review.screenshot({path:`results/egoprop-browser/confidence-${theme}.png`});
  }
  await editedTile.press('Escape');
  assert.ok(await review.locator('#frame-tooltip').isHidden());
  await review.emulateMedia({reducedMotion:'no-preference'});
  await review.locator('#workflow-next').click();
  assert.ok(await review.locator('#finish-export').isEnabled());
  await review.locator('#workflow-next').click();
  await review.locator('#apply-dialog').waitFor();
  assert.match(await review.locator('#apply-preview').innerText(), /35 đề xuất/);
  await review.screenshot({path:'results/egoprop-browser/v4-apply.png'});
  await review.locator('#cancel-apply').click();
  await review.locator('#timeline-strip button').nth(21).click();
  await review.locator('#timeline[aria-valuetext^="Frame 21 "]').waitFor();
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
  assert.match(await review.locator('#timeline').getAttribute('aria-valuetext'), /Frame 21/);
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
  await review.locator('#settings-button').click();
  await review.locator('#logout').click();
  await review.waitForURL('**/login');
  assert.equal((await context.request.get(baseUrl + '/api/status').then(r=>r.json())).authenticated, false);
  await page.goto(baseUrl + '/guide.html');
  assert.equal(await page.locator('h1').count(), 1);
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('Browser smoke passed: launcher, URL validation, BEV, 35 predictions, apply/reload, responsive layouts.');
})().catch(error => {console.error(error); process.exit(1);});
