"use strict";
let currentJob, config;
const defaults = {cvat: 'http://localhost:8080', local: 'http://127.0.0.1:8000', reuse: true};
const message = document.querySelector('#message');
document.querySelector('#settings').addEventListener('click', () => chrome.runtime.openOptionsPage());
(async () => {
  try {
    config = await chrome.storage.local.get(defaults);
    const [tab] = await chrome.tabs.query({active: true, currentWindow: true});
    currentJob = EgoPropLink.parseJob(tab?.url || '', config.cvat);
    document.querySelector('#job-info').textContent = `Task ${currentJob.task} · Job ${currentJob.job}${currentJob.frame === undefined ? '\nFrame: tiếp tục vị trí đã nhớ' : `\nFrame ${currentJob.frame}`}`;
    document.querySelector('#job-info').style.whiteSpace = 'pre-line';
    document.querySelector('#open').disabled = false;
  } catch (error) {
    document.querySelector('#job-info').textContent = error.message;
    message.textContent = 'Mở đúng tab job CVAT hoặc cập nhật địa chỉ trong cấu hình.';
    message.className = 'error';
  }
})();
document.querySelector('#open').addEventListener('click', async () => {
  const button = document.querySelector('#open'); button.disabled = true;
  try {
    const url = EgoPropLink.localLink(config.local, currentJob);
    let existing;
    if (config.reuse) {
      // Track only the tab this extension opened; no broad tabs/host permission needed.
      const stored = await chrome.storage.session.get('egopropTab');
      if (Number.isInteger(stored.egopropTab)) {
        try {
          const candidate = await chrome.tabs.get(stored.egopropTab);
          if (candidate.url && new URL(candidate.url).origin === EgoPropLink.origin(config.local, true)
              && new URL(candidate.url).pathname === '/open') existing = candidate;
        } catch { existing = undefined; }
      }
    }
    const tab = existing ? await chrome.tabs.update(existing.id, {url, active: true}) : await chrome.tabs.create({url});
    await chrome.storage.session.set({egopropTab: tab.id});
    if (tab.windowId !== undefined) await chrome.windows.update(tab.windowId, {focused: true});
    message.textContent = 'Đã mở EgoProp local. Nếu dịch vụ chưa chạy, khởi động rồi bấm lại.';
  } catch (error) {message.textContent = error.message; message.className = 'error';}
  finally {button.disabled = false;}
});
