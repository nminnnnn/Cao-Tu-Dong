"use strict";
(async () => {
  const config = await chrome.storage.local.get({cvat: 'http://localhost:8080', local: 'http://127.0.0.1:8000', reuse: true});
  document.querySelector('#cvat').value = config.cvat;
  document.querySelector('#local').value = config.local;
  document.querySelector('#reuse').checked = config.reuse;
})();
document.querySelector('#options-form').addEventListener('submit', async event => {
  event.preventDefault(); const message = document.querySelector('#message');
  try {
    await chrome.storage.local.set({cvat: EgoPropLink.origin(document.querySelector('#cvat').value),
      local: EgoPropLink.origin(document.querySelector('#local').value, true), reuse: document.querySelector('#reuse').checked});
    message.textContent = 'Đã lưu cấu hình.'; message.className = '';
  } catch (error) {message.textContent = error.message; message.className = 'error';}
});
