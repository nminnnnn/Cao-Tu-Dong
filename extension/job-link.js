/* Shared navigation contract; copied byte-for-byte into extension/job-link.js. */
(function (root) {
  "use strict";
  function origin(value, loopback = false) {
    const url = new URL(value);
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
        !['', '/'].includes(url.pathname) || url.search || url.hash) {
      throw new Error('Địa chỉ phải là HTTP(S) origin, không chứa đường dẫn hoặc thông tin đăng nhập.');
    }
    if (loopback && !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)) {
      throw new Error('Dịch vụ local phải dùng localhost hoặc địa chỉ loopback.');
    }
    return url.origin;
  }
  function integer(value, zero = false) {
    if (!/^\d+$/.test(value) || !Number.isSafeInteger(Number(value)) || Number(value) < (zero ? 0 : 1)) {
      throw new Error('Task/job/frame phải là số nguyên hợp lệ.');
    }
    return Number(value);
  }
  function parseJob(value, expectedOrigin) {
    let url;
    try { url = new URL(value); } catch { throw new Error('Hãy dán URL đầy đủ của job CVAT.'); }
    if (url.origin !== origin(expectedOrigin) || url.username || url.password) {
      throw new Error('Máy chủ CVAT không khớp địa chỉ đã cấu hình.');
    }
    const match = url.pathname.match(/^\/tasks\/(\d+)\/jobs\/(\d+)\/?$/);
    if (!match) throw new Error('Mở một job CVAT có đường dẫn /tasks/…/jobs/….');
    const result = {origin: url.origin, task: integer(match[1]), job: integer(match[2])};
    if (url.searchParams.has('frame')) {
      if (url.searchParams.getAll('frame').length !== 1) throw new Error('URL có nhiều tham số frame.');
      result.frame = integer(url.searchParams.get('frame'), true);
    }
    return result;
  }
  function localLink(localOrigin, job) {
    const url = new URL('/open', origin(localOrigin, true));
    for (const key of ['origin', 'task', 'job', 'frame']) {
      if (job[key] !== undefined) url.searchParams.set(key, job[key]);
    }
    return url.href;
  }
  root.EgoPropLink = Object.freeze({origin, parseJob, localLink});
})(globalThis);
