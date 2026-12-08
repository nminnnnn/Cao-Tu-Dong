"use strict";
const form = document.querySelector('#open-form');
const jobInput = document.querySelector('#job-url');
const cvatInput = document.querySelector('#cvat-origin');
const localInput = document.querySelector('#local-origin');
const preview = document.querySelector('#job-preview');
try {
  const config = JSON.parse(localStorage.getItem('egoprop:config') || '{}');
  cvatInput.value = config.cvat || cvatInput.value;
  localInput.value = config.local || (['127.0.0.1', 'localhost'].includes(location.hostname) ? location.origin : localInput.value);
} catch { /* Storage may be disabled; navigation still works. */ }
function showPreview() {
  try {
    const job = EgoPropLink.parseJob(jobInput.value, cvatInput.value);
    preview.textContent = `Task ${job.task} · Job ${job.job}${job.frame === undefined ? ' · Tiếp tục frame đã nhớ' : ` · Frame ${job.frame}`}`;
    preview.classList.remove('error');
  } catch (error) { preview.textContent = error.message; preview.classList.add('error'); }
}
jobInput.addEventListener('input', showPreview);
cvatInput.addEventListener('input', showPreview);
form.addEventListener('submit', event => {
  event.preventDefault();
  try {
    const job = EgoPropLink.parseJob(jobInput.value, cvatInput.value);
    const link = EgoPropLink.localLink(localInput.value, job);
    try { localStorage.setItem('egoprop:config', JSON.stringify({cvat: EgoPropLink.origin(cvatInput.value), local: EgoPropLink.origin(localInput.value, true)})); } catch { /* optional */ }
    const anchor = document.createElement('a');
    anchor.href = link; anchor.target = '_blank'; anchor.rel = 'noopener noreferrer'; anchor.click();
    preview.textContent = 'Đã mở trang local. Nếu không kết nối được, khởi động dịch vụ rồi bấm lại.';
    preview.classList.remove('error');
  } catch (error) { preview.textContent = error.message; preview.classList.add('error'); }
});
