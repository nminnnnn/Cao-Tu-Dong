"use strict";
const $ = selector => document.querySelector(selector);
let status, job, session, frame, index = 0, frameRequest = 0, playing = null, busy = false, poll = null;
let loadingFrame = false, editMode = false;
let geometryHistory = [], geometryRedo = [];
let geometryContext = '';
function workflowStep() {
  if (session?.run?.status === 'running') return 2;
  if ((session?.revision && session.applied === session.revision) || frozenApply || session?.pending_write) return 4;
  if (editMode) return 1;
  return session?.generated ? 3 : 1;
}
let boxDirty = false, boxDraft = null;
let csrf = '', openAfterApply = false, frozenApply = null, toastTimer;
const params = new URLSearchParams(location.search);
const rememberedFields = ['job-url', 'track'];
let savedTrack = '';
function settingsCookieName() {
  return 'egoprop_paths_' + encodeURIComponent(status.cvat_origin + (status.account_scope || ''));
}
function rememberSettings() {
  if (!status) return;
  const values = Object.fromEntries(rememberedFields.map(id => [id, $('#' + id).value]));
  const encoded = encodeURIComponent(JSON.stringify(values));
  if (encoded.length > 3500) {
    notify('Đường dẫn quá dài để lưu trong cookie.', true);
    return;
  }
  document.cookie = settingsCookieName() + '=' + encoded + '; Max-Age=86400; Path=/; SameSite=Strict';
}
function restoreSettings() {
  const name = settingsCookieName() + '=';
  const cookie = document.cookie.split('; ').find(value => value.startsWith(name));
  if (!cookie) return;
  try {
    const values = JSON.parse(decodeURIComponent(cookie.slice(name.length)));
    for (const id of rememberedFields) {
      if (id === 'track') savedTrack = values[id] || '';
      else if (typeof values[id] === 'string') $('#' + id).value = values[id];
    }
  } catch { /* An expired or malformed cookie leaves the form available for input. */ }
}
for (const id of rememberedFields) {
  $('#' + id).addEventListener('change', rememberSettings);
  if (id !== 'track') $('#' + id).addEventListener('input', rememberSettings);
}
const view = {scale: 7, x: 0, y: 0, centered: false};
const reasons = {
  ghost_suspect: 'Rất ít điểm LiDAR trong box; kiểm tra che khuất hoặc xe đã ra khỏi vùng nhìn.',
  low_lidar_points: 'Số điểm LiDAR thấp.', lidar_drop: 'Mật độ điểm giảm so với keyframe gần nhất.',
  fast_object: 'Vận tốc suy ra từ keyframe cao.', fast_turn: 'Hướng xe thay đổi nhanh.',
  far_from_keyframe: 'Frame cách xa keyframe.', point_misfit: 'Mẫu điểm LiDAR lệch với box dự đoán.',
  motion_mismatch: 'Box bất đồng với các quỹ đạo mà keyframe cho phép.'
};
function notify(message, error = false) {
  if (error) { window.alert(message); return; }
  clearTimeout(toastTimer); $('#toast').textContent = message;
  $('#toast').className = `toast${error ? ' error' : ''}`;
  toastTimer = setTimeout(() => $('#toast').classList.add('hidden'), error ? 15000 : 6500);
}
async function api(path, data) {
  const response = await fetch(path, data === undefined ? {cache: 'no-store'} : {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-EgoProp-CSRF': csrf}, body: JSON.stringify(data)
  });
  if (response.status === 401) location.replace('/login' + location.search);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
  return result;
}
async function action(fn) {
  if (busy) return;
  busy = true; updateButtons();
  try { await fn(); } catch (error) { notify(error.message, true); }
  finally { busy = false; updateButtons(); }
}
function updateButtons() {
  const running = session?.run?.status === 'running';
  workspaceGuide.updateAvailability();
  $('#logout').disabled = busy || running || loadingFrame || boxDirty || !!frozenApply;
  const ready = !!session && !busy && !running;

  updatePlaybackControls();
  for (const id of ['reload', 'timeline']) $(`#${id}`).disabled = !ready || boxDirty;
  const enoughKeys = document.querySelectorAll('#keyframes input:checked').length >= 2;
  $('#generate').disabled = !!session?.pending_write || !ready || boxDirty || loadingFrame || !enoughKeys;
  $('#generate').title = enoughKeys ? 'Sinh box từ keyframe đã chọn' : 'Chọn ít nhất hai keyframe trong tab Track';
  $('#edit-step').disabled = !ready || loadingFrame || (!frame?.editable_points && !session?.keyframes.length);
  $('#apply').disabled = !ready || boxDirty || (!session?.saved_review && !session?.pending_write) || !status?.allow_write || (!!session?.applied && session.applied===session.revision);
  $('#open-cvat').disabled = !ready || boxDirty || !session?.saved_review || !status?.allow_write;
  $('#confirm-apply').disabled = busy;
  if (loadingFrame) { $('#open-cvat').disabled=true; $('#apply').disabled=true; }
  $('#apply').title = !session?.saved_review ? 'Lưu toàn bộ kết quả xét duyệt trước khi ghi' : !status?.allow_write ? 'Cần bật quyền ghi trên dịch vụ local' : boxDirty ? 'Lưu bản chỉnh trước khi áp dụng' : !session?.revision ? 'Sinh đề xuất hoặc lưu chỉnh sửa trước' : 'Xem lại phạm vi ghi';
  for (const button of document.querySelectorAll('#switch-job button,#scene-form button,#verify-form button')) button.disabled = busy || running || boxDirty;
  $('#import-form button').disabled = !status?.imports || !job || busy || running || boxDirty;
  const editing = !session?.pending_write && !loadingFrame && !!frame?.editable_points && !busy && !running;
  $('#input-edit').disabled = $('#edit-step').disabled;
  $('#corner-edit').disabled = !editing;
  $('#corner-edit').setAttribute('aria-pressed', String(editMode));
  $('#redo-box').disabled = !editing || !geometryRedo.length || boxDirty;
  for (const key of document.querySelectorAll('#keyframes input')) key.disabled = !ready || boxDirty || !!session?.pending_write;
  for (const input of document.querySelectorAll('.box-edit-fields input')) input.disabled = !editing || !editMode;
  $('#save-box').disabled = !editing || !boxDirty;
  $('#cancel-box').disabled = !editing || !boxDirty;
  document.body.dataset.scene = session ? 'open' : 'empty';
  refreshReview();
  if (session) {
    $('#settings-button').disabled = busy || running || boxDirty;
    $('#open-cvat').textContent = session.applied === session.revision && session.applied ? 'Mở frame trong CVAT' : 'Áp dụng & mở frame này';
  }
}
function nextWarningIndex() {
  if (!session) return -1;
  // Walk forward with wraparound, excluding the frame already on screen.
  const {mapping, confidence} = session;
  for (let offset = 1; offset < mapping.length; offset++) {
    const candidate = (index + offset) % mapping.length;
    if (['red', 'yellow'].includes(confidence[mapping[candidate].frame_id]?.level)) return candidate;
  }
  return -1;
}
function updatePlaybackControls() {
  const locked = !session || busy || boxDirty || session.run?.status === 'running';
  const atEnd = index >= (session?.mapping.length ?? 0) - 1;
  $('#previous').disabled = locked || index === 0;
  $('#next').disabled = locked || atEnd;
  $('#next-warning').disabled = locked || nextWarningIndex() < 0;
  const playButton = $('#play');
  playButton.disabled = locked || (!playing && atEnd);
  const label = playing ? 'Tạm dừng' : 'Phát';
  playButton.setAttribute('aria-label', label);
  playButton.dataset.playing = String(!!playing);
  $('#play-tip').textContent = label + ' · Space';
}
function stopPlay() {
  if (!playing) return;
  clearInterval(playing);
  playing = null;
  updatePlaybackControls();
}
function currentId() { return session?.mapping[index]?.frame_id; }
const timelineStrip = $('#timeline-strip');
const frameTooltip = $('#frame-tooltip');
function showFrameTooltip(button) {
  if (!button || button.parentElement !== timelineStrip) {
    frameTooltip.hidden = true;
    return;
  }
  const bounds = button.getBoundingClientRect();
  const strip = timelineStrip.getBoundingClientRect();
  if (!bounds.width || bounds.right <= strip.left || bounds.left >= strip.right) {
    frameTooltip.hidden = true;
    return;
  }
  frameTooltip.textContent = button.getAttribute('aria-label');
  frameTooltip.hidden = false;
  const left = bounds.left + (bounds.width - frameTooltip.offsetWidth) / 2;
  frameTooltip.style.left = Math.max(6, Math.min(left, innerWidth - frameTooltip.offsetWidth - 6)) + 'px';
  frameTooltip.style.top = Math.max(0, strip.top - frameTooltip.offsetHeight - 6) + 'px';
}
for (const event of ['pointerover', 'focusin']) {
  timelineStrip.addEventListener(event, e => showFrameTooltip(e.target));
}
for (const event of ['pointerleave', 'focusout', 'scroll']) {
  timelineStrip.addEventListener(event, () => showFrameTooltip(null));
}
timelineStrip.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !frameTooltip.hidden) {
    frameTooltip.hidden = true;
    e.stopPropagation();
  }
});
window.addEventListener('resize', () => showFrameTooltip(null));
function renderSession() {
  if (!session) return;
  $('#timeline').max = session.mapping.length - 1;
  $('#timeline-title').textContent = `${session.mapping.length} frame · ${session.keyframes.length} box thủ công`;
  $('#detail-read').textContent = session.read_at ? new Date(session.read_at).toLocaleString('vi-VN') : 'Chưa tải lại';
  $('#keyframes').replaceChildren();
  for (const fid of session.keyframes) {
    const mapping = session.mapping.find(m => m.frame_id === fid);
    const label = document.createElement('label'), checkbox = document.createElement('input');
    checkbox.type = 'checkbox'; checkbox.value = fid; checkbox.checked = session.selected.includes(fid);
    label.append(checkbox, document.createTextNode(`Frame ${mapping.cvat_frame}${session.protected.includes(fid) ? ' · đã sửa' : ''}`));
    $('#keyframes').append(label);
  }
  // Retain the cells during a save so focus and color transitions survive.
  if (timelineStrip.dataset.session !== session.id || timelineStrip.children.length !== session.mapping.length) {
    timelineStrip.dataset.session = session.id;
    timelineStrip.replaceChildren(...session.mapping.map((_, i) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.addEventListener('click', () => { if (!busy) { stopPlay(); showFrame(i).catch(e => notify(e.message, true)); } });
      return button;
    }));
  }
  $('#review-status').textContent = session.applied && session.applied === session.revision ?
    'Đã áp dụng và đọc lại xác minh từ CVAT.' : session.revision ?
    `Prediction ${session.revision.slice(0, 8)} · ${session.predictions} box · Chưa áp dụng` :
    'Xác nhận keyframe rồi sinh box. Thay đổi từ CVAT được bảo vệ; chọn thêm làm keyframe nếu muốn dùng cho lần sinh tiếp theo.';
  $('#generation-status').textContent = session.revision ? `${session.predictions} prediction · C / T15 v2` : 'PCHIP global XY + LiDAR template fit';
  updateButtons();
}
async function showFrame(nextIndex) {
  if (!session) return;
  if (boxDirty && !confirm('Bỏ chỉnh sửa box đang nhập để chuyển frame?')) return;
  boxDirty = false;
  index = Math.max(0, Math.min(session.mapping.length - 1, Number(nextIndex)));
  const requestedId = currentId(), request = ++frameRequest;
  loadingFrame = true; updateButtons();
  let result;
  try { result = await api(`/api/frame?session=${session.id}&frame_id=${encodeURIComponent(requestedId)}`);
  } catch (error) {
    if (request !== frameRequest) return;
    if (frame) index = session.mapping.findIndex(m => m.frame_id === frame.frame.frame_id);
    loadingFrame = false; stopPlay(); updateButtons(); throw error;
  }
  if (request !== frameRequest || currentId() !== requestedId) return;
  loadingFrame = false; frame = result;
  fillBoxEditor();
  session.frame_id = requestedId;
  $('#empty-view').hidden = true;
  $('#viewer-file').textContent = frame.frame.file;
  $('#timeline').value = index;
  $('#timeline').setAttribute('aria-valuetext', `Frame ${frame.frame.cvat_frame} · Sample ${frame.frame.sample}`);
  $('#detail-frame').textContent = `${frame.frame.cvat_frame} / ${frame.frame.sample}`;
  $('#detail-source').textContent = `${session.track} / ${frame.source === 'manual' ? 'Thủ công' : frame.source === 'prediction' ? 'Prediction C' : 'Chưa gán nhãn'}`;
  $('#detail-time').textContent = frame.frame.timestamp.toFixed(6) + ' s';
  $('#point-info').textContent = `${frame.point_count.toLocaleString('vi-VN')} điểm · không dùng GT`;
  const level = frame.source === 'manual' ? 'manual' : frame.confidence?.level || '';
  $('#confidence').className = `confidence-label ${level}`;
  $('#confidence').textContent = session.review_ids.includes(currentId()) && session.edited_ids.includes(currentId()) ? 'Đề xuất đã chỉnh · QC gốc: ' + ({green:'Ưu tiên thấp',yellow:'Cần xem',red:'Ưu tiên cao'}[frame.confidence?.level] || 'Chưa chấm') : {manual: 'Box thủ công', green: 'Ưu tiên thấp', yellow: 'Cần xem lại', red: 'Ưu tiên cao'}[level] || (frame.box ? 'Cần sinh lại confidence' : 'Chưa có box');
  $('#reasons').replaceChildren();
  if ((!session.generated && session.predictions) || (session.review_ids.includes(currentId()) && session.edited_ids.includes(currentId()))) {
    const note = document.createElement('li'); note.textContent = 'QC của lần sinh trước · chưa đánh giá lại sau chỉnh sửa.'; $('#reasons').append(note);
  }
  for (const reason of frame.confidence?.reasons || []) {
    const li = document.createElement('li'); li.textContent = reasons[reason] || reason; $('#reasons').append(li);
  }
  [...$('#timeline-strip').children].forEach((button, i) => {button.classList.toggle('active', i === index); button.setAttribute('aria-pressed', String(i === index));});
  if (!view.centered || $("#follow").checked) focusBox(!view.centered);
  refreshReview();
  draw();
}
let datasets = new Map();
function taskDatasetKey() {
  return JSON.stringify(['egoprop.dataset', status.cvat_origin, status.account_scope || status.scene_root, job.task]);
}
function sessionDatasetId(prior) {
  for (const [id, data] of datasets) {
    if (data.dataset_id && prior.manifest === 'imports/' + data.dataset_id + '/manifest.json') return id;
    if (data.manifest === prior.manifest && data.mapping === prior.mapping_path &&
        data.data_root === prior.data_root) return id;
  }
  return '';
}
function loadDatasets() {
  datasets = new Map(Object.entries(status.datasets));
  const select = $('#dataset');
  select.replaceChildren(new Option('Chọn bộ dữ liệu', ''));
  for (const name of datasets.keys()) select.add(new Option(name, name));
  for (const [id, item] of Object.entries(status.imports || {})) {
    datasets.set(id, {dataset_id: id});
    select.add(new Option(item.name + ' · ' + item.frames + ' scan', id));
  }
  for (const prior of status.sessions) {
    if (Number(prior.job) !== Number(job.job) || Number(prior.task) !== Number(job.task) || sessionDatasetId(prior)) continue;
    const id = 'session/' + prior.id;
    datasets.set(id, {manifest: prior.manifest, mapping: prior.mapping_path, data_root: prior.data_root});
    select.add(new Option(prior.name + ' · ' + prior.mapping_path, id));
  }
  select.value = localStorage.getItem(taskDatasetKey()) || '';
  if (!datasets.size) select.options[0].text = 'Chưa cấu hình bộ dữ liệu';
}
const importHelp = {
  csv: 'Đặt poses.csv ở gốc ZIP. Đường dẫn trong mỗi dòng phải trỏ đến scan binary PCD.',
  openscene: 'Đặt openscene.json ở gốc ZIP. Mỗi bản ghi cần token, timestamp, lidar_path, points_frame và ma trận ego2global hoặc lidar2global tương ứng.',
  nuscenes: 'Giữ đường dẫn samples/LIDAR_TOP và thư mục v1.0-mini với sample.json, sample_data.json, sensor.json, ego_pose.json, calibrated_sensor.json.'
};
function showImportHelp() {
  $('#import-help').textContent = importHelp[$('#import-mode').value];
}
showImportHelp();
$('#import-mode').addEventListener('change', showImportHelp);
$('#import-form').addEventListener('submit', event => {
  event.preventDefault();
  if (!status?.imports) return;
  action(async () => {
    const result = $('#import-result');
    result.textContent = '';
    const file = $('#import-file').files[0];
    if (!job || !file) throw new Error('Chọn job và tệp ZIP trước khi tải lên.');
    const query = new URLSearchParams({job: job.job, task: job.task, mode: $('#import-mode').value, name: file.name});
    result.textContent = 'Đang tải và kiểm tra scan, pose và frame CVAT…';
    try {
      const response = await fetch('/api/import-dataset?' + query, {
        method: 'POST', headers: {'Content-Type': 'application/zip', 'X-EgoProp-CSRF': csrf}, body: file
      });
      if (response.status === 401) location.replace('/login' + location.search);
      const item = await response.json();
      if (!response.ok) throw new Error(item.error || 'Không nhập được dataset');
      status.imports ||= {};
      status.imports[item.id] = item;
      loadDatasets();
      $('#dataset').value = item.id;
      $('#import-file').value = '';
      const preview = item.preview.map(row => row.cvat_frame + ' → ' + row.file).join(' · ');
      result.textContent = 'Đã ghép ' + item.matched + ' frame. ' + preview + '. Chọn track rồi mở dataset trên BEV.';
    } catch (error) {
      result.textContent = error.message;
      throw error;
    }
  });
});
function switchTarget() {
  const url = new URL($('#target-url').value);
  if (url.username || url.password || !['http:', 'https:'].includes(url.protocol)) throw new Error('Nhập link HTTP(S) CVAT hợp lệ.');
  if (url.origin !== status.cvat_origin &&
      (!status.can_switch_local || !['localhost','127.0.0.1','[::1]'].includes(url.hostname))) {
    throw new Error('Chọn job trên máy chủ hiện tại hoặc một máy chủ CVAT loopback trong chế độ local.');
  }
  return url;
}
$('#target-url').addEventListener('input', () => {
  let server = '';
  try { server = switchTarget().origin; } catch { /* URL may be incomplete. */ }
  const changed = server && server !== status.cvat_origin;
  $('#switch-account').hidden = !changed;
  $('#switch-password').value = '';
  $('#target-server').textContent = changed ? 'Đăng nhập vào ' + server : '';
  $('#switch-user').required = $('#switch-password').required = Boolean(changed);
});
$('#switch-job').addEventListener('submit', event => {
  event.preventDefault();
  action(async () => {
    const url = switchTarget();
    let next = '/task.html';
    let destination = {};
    const task = url.pathname.match(/^\/tasks\/(\d+)\/?$/);
    if (task) {
      destination = {task:task[1]};
      next += '?' + new URLSearchParams({origin:url.origin, task:task[1], choose:'1'});
    } else if (url.pathname !== '/') {
      const parsed = EgoPropLink.parseJob(url.href, url.origin);
      destination = {task:parsed.task, job:parsed.job};
      if (url.origin === status.cvat_origin) await api('/api/job', parsed);
      next = '/open?' + new URLSearchParams(parsed);
    }
    if (url.origin !== status.cvat_origin) {
      await api('/api/connect', {...destination, origin:url.origin, username:$('#switch-user').value, password:$('#switch-password').value});
      $('#switch-password').value = '';
    }
    location.assign(next);
  });
});
async function loadJob() {
  const parsed = EgoPropLink.parseJob($('#job-url').value, status.cvat_origin);
  job = await api('/api/job', parsed);
  $('#target-url').value = $('#job-url').value;
  loadDatasets();
  stopPlay(); clearTimeout(poll); session = null; frame = null; ++frameRequest;
  $('#empty-view').hidden = false; draw();
  $('#job-info').textContent = `${job.name} · ${job.tracks.length} track cuboid`;
  $('#track').replaceChildren();
  for (const track of job.tracks) {
    const option = document.createElement('option'); option.value = track.id;
    option.textContent = `#${track.id} · ${track.label} · frame ${track.first_frame}`; $('#track').append(option);
  }
  if (job.tracks.length > 1) $('#track').prepend(new Option('Chọn track cuboid', '', true, true));
  if ([...$('#track').options].some(option => option.value === savedTrack)) $('#track').value = savedTrack;
  if (!job.tracks.length) $('#track').add(new Option('Job chưa có track cuboid', ''));
  $('#track').disabled = !job.tracks.length;
  trackPreview(); updateButtons();
  if (!job.tracks.length) notify('Job chưa có track cuboid. Vẽ cùng một xe ở ít nhất hai frame rồi Save.', true);
}
function trackPreview() {
  const track = job?.tracks.find(t => t.id === Number($('#track').value));
  $('#track-preview').replaceChildren();
  if (!track) { $('#track-info').textContent = 'Trong CVAT, tạo Cuboid ở chế độ Track và lưu job.'; return; }
  $('#track-info').textContent = `#${track.id} · ${track.shapes} shape · box đầu tại frame ${track.first_frame}`;
  const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  const length = track.box[6], width = track.box[7], scale = Math.min(140 / Math.max(length, .1), 38 / Math.max(width, .1));
  for (const [k, v] of Object.entries({x: 125 - length * scale / 2, y: 30 - width * scale / 2, width: length * scale, height: width * scale, fill: '#b5f5d6', stroke: '#14734f', 'stroke-width': 2})) rect.setAttribute(k, v);
  $('#track-preview').append(rect);
}
async function resume(id) {
  stopPlay();
  const restored = await api(`/api/session?session=${id}`);
  if (!job || Number(job.job) !== Number(restored.job) || Number(job.task) !== Number(restored.task)) {
    $('#job-url').value = new URL('/tasks/' + restored.task + '/jobs/' + restored.job, restored.origin).href;
    await loadJob();
  }
  session = restored;
  index = Math.max(0, session.mapping.findIndex(m => m.frame_id === session.frame_id));
  if (params.has('frame')) {
    const incoming = session.mapping.findIndex(m => m.cvat_frame === Number(params.get('frame')));
    if (incoming >= 0) index = incoming;
    else notify('Frame trong URL không có trong mapping; giữ vị trí review đã nhớ.', true);
  }
  if (job?.tracks.some(t => String(t.id) === String(session.track)) && Number(job.job) === Number(session.job)) {
    $('#track').value = String(session.track);
    trackPreview();
  }
  const datasetId = sessionDatasetId(session);
  if (datasetId) {
    $('#dataset').value = datasetId;
    localStorage.setItem(taskDatasetKey(), datasetId);
  }
  rememberSettings();
  view.centered = false; renderSession(); await showFrame(index);
  selectTab($(session.generated ? '#tab-review' : '#tab-track'));
  if (session.run?.status === 'running') pollRun();
}
async function pollRun() {
  clearTimeout(poll);
  try {
    const id = session.id;
    const latest = await api(`/api/session?session=${id}`);
    if (session?.id !== id) return;
    session = latest;
    const run = session.run;
    $('#progress').hidden = !run || run.status !== 'running';
    if (run?.status === 'running') {
      $('#progress').max = run.total; $('#progress').value = run.done;
      $('#generation-status').textContent = `${run.done} / ${run.total} frame · C + T15 v2`;
      updateButtons(); poll = setTimeout(pollRun, 800);
    } else {
      renderSession(); await showFrame(index);
      if (run?.status === 'failed') notify(`Sinh box thất bại: ${run.error}. Phiên prediction trước được giữ lại.`, true);
      else {
        selectTab($('#tab-review'));
        $('#queue-mode').value = 'priority';
        const first = reviewQueue()[0];
        if (first !== undefined) await showFrame(first);
        notify(first === undefined ? 'Không có đề xuất cần duyệt trong phạm vi keyframe.' : 'Đã sinh box. Kiểm tra đề xuất đầu tiên.');
      }
    }
  } catch (error) { notify(error.message, true); }
}
function askApply(openFrame = false) {
  stopPlay();
  if (boxDirty) { notify('Lưu hoặc hủy chỉnh sửa đang nhập trước khi áp dụng.', true); return; }
  if (busy || loadingFrame || session?.run?.status === 'running') return notify('Đang xử lý dữ liệu. Vui lòng thử lại khi hoàn tất.');
  if (!session) return openSettings();
  if (!status.allow_write) return notify('Dịch vụ đang chỉ đọc. Cần bật --allow-write để xuất.');
  if (!session.generated && !session.pending_write) { showInspector('#tab-track'); return notify('Bấm Bắt đầu để sinh box trước khi xuất.'); }
  if (session.applied && session.applied === session.revision) return notify('Phiên này đã được ghi và xác minh trong CVAT.');
  openAfterApply = openFrame;
  frozenApply = {session: session.id, revision: session.revision, version: session.review_version, frame_id: currentId()};
  $('#apply-preview').textContent = `${session.origin}\nTask ${session.task} / Job ${session.job} / Track ${session.track}\n${session.keyframes.length} box thủ công · bản chỉnh BEV được ghi khi áp dụng\n${session.predictions} prediction\nPhiên ${session.revision.slice(0, 8)}`;
  const scope = session.mapping.filter(m => session.review_ids.includes(m.frame_id) || session.edited_ids.includes(m.frame_id));
  if (scope.length) $('#apply-preview').textContent += '\nPhạm vi: frame ' + scope[0].cvat_frame + '–' + scope.at(-1).cvat_frame;
  $('#apply-preview').textContent += '\nXuất toàn bộ ' + session.review_ids.length + ' đề xuất · ' + session.edited_ids.length + ' chỉnh sửa BEV';
  $('#apply-note').textContent = openFrame ? `Sau khi xác minh, mở frame ${session.mapping[index].cvat_frame} · ${session.mapping[index].file}` : 'Lần ghi này chỉ cập nhật track đang chọn.';
  $('#apply-dialog').showModal();
  updateButtons();
}
async function openCvat(fid) {
  // Open synchronously from the click handler where possible; fallback is a user link.
  const link = await api(`/api/frame-link?session=${session.id}&frame_id=${encodeURIComponent(fid)}`);
  const anchor = document.createElement('a'); anchor.href = link.url;
  anchor.target = '_blank'; anchor.rel = 'noopener noreferrer';
  anchor.className = 'button secondary'; anchor.textContent = `Mở CVAT · ${link.file}`;
  $('#review-status').replaceChildren(anchor);
  anchor.click();
}
$('#track').addEventListener('change', () => { savedTrack = $('#track').value; trackPreview(); });
async function linkConfiguredScene() {
  if (!job) throw new Error('Đọc job CVAT trước khi mở scene.');
  stopPlay();
  const dataset = datasets.get($('#dataset').value);
  if (!dataset) throw new Error('Chọn bộ dữ liệu cho task này.');
  const linked = await api('/api/link', {task: job.task, job: job.job, track: Number($('#track').value),
    ...dataset});
  await resume(linked.id);
}
$('#scene-form').addEventListener('submit', event => {event.preventDefault(); action(async () => {
  if (session && (session.track != $('#track').value || sessionDatasetId(session) !== $('#dataset').value) &&
      !confirm('Chuyển cấu hình dữ liệu? Phiên hiện tại được giữ để mở lại.')) return;
  await linkConfiguredScene();
  settings.close();
  canvas.focus();
});});
$('#generate').addEventListener('click', () => action(async () => {
  stopPlay(); const keyframes = [...document.querySelectorAll('#keyframes input:checked')].map(input => input.value);
  session.run = await api('/api/generate', {session: session.id, keyframes});
  editMode = false;
  showInspector('#tab-track');
  updateButtons(); pollRun();
}));
$('#reload').addEventListener('click', () => action(async () => {
  stopPlay(); const fid = currentId(); session = await api('/api/reload', {session: session.id, frame_id: fid});
  renderSession(); await showFrame(index);
  notify(session.changed.length ? `Nhận ${session.changed.length} frame thay đổi. Box đã sửa được bảo vệ; chọn làm keyframe nếu muốn nội suy lại.` : 'Không có thay đổi. Nếu vừa sửa, kiểm tra đã Save trong CVAT.');
}));
$('#apply').addEventListener('click', () => askApply());
$('#apply-dialog').addEventListener('close', () => { frozenApply = null; updateButtons(); });
$('#cancel-apply').addEventListener('click', () => $('#apply-dialog').close());
$('#confirm-apply').addEventListener('click', () => action(async () => {
  const frozen = frozenApply;
  try { session = await api('/api/finish-export', {session: frozen.session, revision: frozen.revision, version: frozen.version, confirmed: true}); }
  catch (error) {
    $('#apply-dialog').close();
    session = await api('/api/session?session=' + frozen.session);
    renderSession(); throw error;
  }
  $('#apply-dialog').close(); renderSession();
  notify('Đã áp dụng và đọc lại xác minh track CVAT.');
  if (openAfterApply) await openCvat(frozen.frame_id);
}));
$('#open-cvat').addEventListener('click', () => {
  stopPlay();
  if (session.applied === session.revision && session.applied) action(() => openCvat(currentId()));
  else askApply(true);
});
$('#verify-form').addEventListener('submit', event => {event.preventDefault(); action(async () => {
  if (!session) throw new Error('Mở scene trước khi xác minh link.');
  session = await api('/api/verify-link', {session: session.id, frame_id: currentId(), link: $('#frame-link').value});
  notify('Đã xác minh mẫu link frame.');
});});
$('#timeline').addEventListener('input', () => {stopPlay(); showFrame($('#timeline').value).catch(e => notify(e.message, true));});
$('#previous').addEventListener('click', () => {stopPlay(); showFrame(index - 1).catch(e => notify(e.message, true));});
$('#next').addEventListener('click', () => {stopPlay(); showFrame(index + 1).catch(e => notify(e.message, true));});
$('#next-warning').addEventListener('click', () => {
  stopPlay();
  const target = nextWarningIndex();
  if (target >= 0) showFrame(target).catch(e => notify(e.message, true));
});
$('#play').addEventListener('click', () => {
  if (playing) return stopPlay();
  let loading = false;
  playing = setInterval(async () => {
    if (loading) return;
    if (index >= session.mapping.length - 1) return stopPlay();
    loading = true;
    try { await showFrame(index + 1); } catch (e) { stopPlay(); notify(e.message, true); }
    finally { loading = false; }
  }, 350);
  updatePlaybackControls();
});
const boxInputs = [...document.querySelectorAll('.box-edit-fields input')];
function fillBoxEditor() {
  const context = session.id + '/' + currentId();
  if (context !== geometryContext) { geometryHistory = []; geometryRedo = []; geometryContext = context; }
  boxDraft = frame?.editable_points?.slice() || null;
  boxDirty = false;
  boxInputs.forEach((input, i) => {
    input.value = boxDraft ? (i >= 3 && i <= 5 ? boxDraft[i] * 180 / Math.PI : boxDraft[i]).toFixed(3) : '';
  });
  $('#box-edit-status').textContent = boxDraft ? 'Lưu vào phiên, sau đó bấm Áp dụng vào CVAT để ghi.' : 'Frame chưa có box. Sinh box trước khi chỉnh.';
  updateButtons();
}
function previewBox() {
  if (!boxDraft) return;
  const [x,y,z,rx,ry,rz,l,w] = boxDraft;
  frame.footprint = [[1,1],[-1,1],[-1,-1],[1,-1]].map(([a,b]) => {
    const u=a*l/2, v=b*w/2;
    const tx=Math.cos(ry)*Math.cos(rz)*u-Math.cos(ry)*Math.sin(rz)*v;
    const ty=(Math.cos(rx)*Math.sin(rz)+Math.sin(rx)*Math.sin(ry)*Math.cos(rz))*u+
      (Math.cos(rx)*Math.cos(rz)-Math.sin(rx)*Math.sin(ry)*Math.sin(rz))*v;
    return [x+tx,y+ty];
  });
  boxDirty = true; updateButtons(); draw();
}
boxInputs.forEach((input, i) => input.addEventListener('input', () => {
  if (!boxDraft) return;
  if (input.validity.valid && Number.isFinite(input.valueAsNumber)) {
    boxDraft[i] = i >= 3 && i <= 5 ? input.valueAsNumber * Math.PI / 180 : input.valueAsNumber;
  }
  if (boxInputs.some(n => !n.validity.valid || !Number.isFinite(n.valueAsNumber))) {
    boxDirty = true; updateButtons(); return;
  }
  previewBox();
}));
$('#cancel-box').addEventListener('click', () => {
  boxDirty = false; action(() => showFrame(index));
});
async function commitBox(points, operation = 'edit') {
  const previous = frame.editable_points.slice();
  session = await api('/api/edit-box', {session:session.id, frame_id:currentId(), points, revision:session.revision});
  if (operation === 'undo') { geometryHistory.pop(); geometryRedo.push(previous); }
  else if (operation === 'redo') { geometryRedo.pop(); geometryHistory.push(previous); }
  else { geometryHistory.push(previous); geometryRedo = []; }
  boxDirty = false; renderSession(); await showFrame(index);
  $('#box-edit-status').textContent = 'Đã lưu trong phiên · Chưa ghi CVAT';
}
function saveDraft() {
  if (!workspaceGuide.active && boxDirty && $('#box-edit-form').reportValidity()) return action(() => commitBox(boxDraft.slice()));
}
$('#box-edit-form').onsubmit = event => { event.preventDefault(); saveDraft(); };
// Opening a modal commits the input's native change event even if the draft stays unsaved.
// Resume normal autosave only when the user subsequently leaves that field in the workspace.
function saveResumedField(event) {
  if (workspaceGuide.active) return;
  event.target.removeEventListener('blur', saveResumedField);
  saveDraft();
}
$('#box-edit-form').addEventListener('change', event => {
  if (workspaceGuide.active) event.target.addEventListener('blur', saveResumedField);
  else saveDraft();
});
$('#redo-box').onclick = () => action(() => commitBox(geometryRedo.at(-1), 'redo'));
addEventListener('beforeunload', event => {if (boxDirty) {event.preventDefault(); event.returnValue='';}});
const canvas = $('#bev'), ctx = canvas.getContext('2d');
function draw() {
  const width = canvas.clientWidth, height = canvas.clientHeight, ratio = devicePixelRatio || 1;
  if (!width || !height) return;
  if (canvas.width !== Math.round(width * ratio)) canvas.width = Math.round(width * ratio);
  if (canvas.height !== Math.round(height * ratio)) canvas.height = Math.round(height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.fillStyle = '#10282e'; ctx.fillRect(0, 0, width, height);
  const project = p => [width / 2 + (p[0] - view.x) * view.scale, height / 2 - (p[1] - view.y) * view.scale];
  ctx.strokeStyle = '#203c43'; ctx.lineWidth = 1;
  const grid = 5;
  if ($('#grid-layer').checked) {
  for (let x = Math.floor(view.x - width / view.scale / 2); x <= view.x + width / view.scale / 2; x++) if (x % grid === 0) {
    const [px] = project([x, 0]); ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, height); ctx.stroke();
  }
  for (let y = Math.floor(view.y - height / view.scale / 2); y <= view.y + height / view.scale / 2; y++) if (y % grid === 0) {
    const [, py] = project([0, y]); ctx.beginPath(); ctx.moveTo(0, py); ctx.lineTo(width, py); ctx.stroke();
  }
  }
  if (frame && $('#show-points').checked) {
    ctx.fillStyle = '#8babb3';
    for (const point of frame.points) {
      const [x, y] = project(point);
      if (x >= 0 && y >= 0 && x <= width && y <= height) ctx.fillRect(x, y, 1.4, 1.4);
    }
  }
  if (frame?.footprint && $('#show-box').checked) {
    const color = frame.source === 'manual' ? '#7ac4ed' : {green: '#6ee4b4', yellow: '#ffd170', red: '#ff7d7d'}[frame.confidence?.level] || '#b5f5d6';
    ctx.beginPath(); frame.footprint.forEach((p, i) => {const [x, y] = project(p); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);});
    ctx.closePath(); ctx.fillStyle = color + '22'; ctx.fill(); ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.stroke();
    const center = frame.footprint.reduce((c, p) => [c[0] + p[0] / 4, c[1] + p[1] / 4], [0, 0]);
    const [x, y] = project(center); ctx.fillStyle = color; ctx.fillRect(x - 2, y - 2, 4, 4);
    if (editMode && frame.editable_points) ctx.strokeRect(x - 5, y - 5, 10, 10);
    ctx.font = '13px monospace'; ctx.fillText(`#${session.track}`, x + 10, y - 12);
  }
  ctx.fillStyle = '#90adb0'; ctx.font = '12px monospace'; ctx.fillText('+Y', 15, 23); ctx.fillText('+X', width - 35, height - 18);
  ctx.fillText('5 m', 16, height - 18); ctx.fillRect(16, height - 33, 5 * view.scale, 2);
}
function zoom(factor) {view.scale = Math.min(80, Math.max(1, view.scale * factor)); draw();}
$('#zoom-in').addEventListener('click', () => zoom(1.3)); $('#zoom-out').addEventListener('click', () => zoom(1 / 1.3));

$('#show-points').addEventListener('change', draw); $('#show-box').addEventListener('change', draw);
canvas.addEventListener('wheel', event => {event.preventDefault(); zoom(event.deltaY < 0 ? 1.12 : 1 / 1.12);}, {passive: false});
let drag = null;
canvas.addEventListener('pointerdown', event => {
  if (busy || loadingFrame || session?.pending_write || session?.run?.status === 'running') return;
  stopPlay();
  const rect = canvas.getBoundingClientRect();
  const x = view.x + (event.clientX - rect.left - canvas.clientWidth/2)/view.scale;
  const y = view.y - (event.clientY - rect.top - canvas.clientHeight/2)/view.scale;
  let inside = false;
  const points = frame?.footprint || [];
  for (let i=0,j=points.length-1;i<points.length;j=i++) {
    if ((points[i][1]>y)!==(points[j][1]>y) &&
        x<(points[j][0]-points[i][0])*(y-points[i][1])/(points[j][1]-points[i][1])+points[i][0]) inside=!inside;
  }
  drag = [event.clientX,event.clientY,editMode && boxDraft && inside];
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener('pointermove', event => {
  if (!drag) return;
  if (drag[2]) {
    boxDraft[0] += (event.clientX-drag[0])/view.scale;
    boxDraft[1] -= (event.clientY-drag[1])/view.scale;
    boxInputs[0].value = boxDraft[0].toFixed(3); boxInputs[1].value = boxDraft[1].toFixed(3);
    drag=[event.clientX,event.clientY,true]; previewBox(); return;
  }
  view.x -= (event.clientX - drag[0]) / view.scale; view.y += (event.clientY - drag[1]) / view.scale;
  drag = [event.clientX, event.clientY]; draw();
});
canvas.addEventListener('pointerup', () => { const moved = drag?.[2] && boxDirty; drag = null; if (moved) saveDraft(); });
function cancelDrag() { if (drag?.[2] && boxDirty) $('#cancel-box').click(); drag = null; }
canvas.addEventListener('pointercancel', cancelDrag);
let resizeTick;
new ResizeObserver(() => {
  cancelAnimationFrame(resizeTick);
  resizeTick = requestAnimationFrame(draw);
}).observe(canvas.parentElement);
async function init() {
  try {
    status = await api('/api/status'); csrf = status.csrf;
    if (!status.authenticated) {location.replace('/login' + location.search); return;}
    if (status.workspace_api !== 3 || !status.datasets) {
      const message = 'Dịch vụ EgoProp đang chạy phiên bản cũ. Khởi động lại dịch vụ local rồi tải lại trang.';
      $('#empty-view h2').textContent = 'Cần khởi động lại EgoProp';
      $('#empty-view p').textContent = message;
      $('#open-setup').hidden = true;
      $('#settings-button').disabled = true;
      $('#step-hint').textContent = message;
      $('#review-status').textContent = message;
      return;
    }
    if (!status.imports) {
      $('#import-file').disabled = true;
      $('#import-mode').disabled = true;
      $('#import-result').textContent = 'Dịch vụ EgoProp tại ' + location.origin +
        ' chưa hỗ trợ tải ZIP. Mở workspace trên dịch vụ đã cập nhật hoặc khởi động lại backend rồi tải lại trang.';
    }
    restoreSettings();
    const rememberedJobUrl = $('#job-url').value;
    $('#service-address').textContent = `v${status.version} · ${status.cvat_origin}`;
    if (status.authenticated) $('#connection-state').textContent = 'Đã kết nối tài khoản CVAT.';
    if (params.has('origin') && EgoPropLink.origin(params.get('origin')) !== status.cvat_origin) {
      throw new Error('CVAT trong link không khớp dịch vụ local. Kiểm tra --cvat khi khởi động.');
    }
    if (params.has('task') && params.has('job')) {
      const candidate = new URL(`/tasks/${params.get('task')}/jobs/${params.get('job')}`, status.cvat_origin);
      if (params.has('frame')) candidate.searchParams.set('frame', params.get('frame'));
      const parsed = EgoPropLink.parseJob(candidate.href, status.cvat_origin);
      $('#job-url').value = candidate.href;
      if (rememberedJobUrl) {
        try {
          const saved = EgoPropLink.parseJob(rememberedJobUrl, status.cvat_origin);
          if (saved.task !== parsed.task || saved.job !== parsed.job) {
            savedTrack='';
          }
        } catch { savedTrack=''; }
      }
      if (status.authenticated) await loadJob();
      status.sessions = status.sessions.filter(s => Number(s.task) === parsed.task && Number(s.job) === parsed.job);
    }
    if (!job && $('#job-url').value && status.authenticated) await loadJob();
    if (job) status.sessions = status.sessions.filter(s => Number(s.task) === Number(job.task) && Number(s.job) === Number(job.job));
    for (const prior of status.sessions) {
      const button = document.createElement('button');
      button.textContent = `Tiếp tục job ${prior.job} · track ${prior.track} · ${prior.name}`;
      button.addEventListener('click', () => action(async () => { await resume(prior.id); settings.close(); })); $('#resume-list').append(button);
    }
    const selectedDataset = $('#dataset').value;
    const candidates = status.sessions.filter(prior => !selectedDataset || sessionDatasetId(prior) === selectedDataset);
    const matching = candidates.filter(prior => String(prior.track) === savedTrack);
    if (matching.length === 1) await resume(matching[0].id);
    else if (candidates.length === 1) await resume(candidates[0].id);
    else if (!candidates.length && job && selectedDataset && $('#track').value) {
      await linkConfiguredScene();
    }
    if (!session) openSettings();
    updateButtons();
  } catch (error) { $('#review-status').textContent = error.message; if (job) openSettings(error.message); else notify(error.message, true); }
}


const settings = $('#settings');
const inspectorPanel = $('.inspector');
inspectorPanel.hidden = innerWidth <= 850;
function openDialog(dialog) { stopPlay(); dialog.showModal(); }
function openSettings(message) {
  if (!settings.open) openDialog(settings);
  const field = !$('#track').value ? $('#track') : $('#dataset');
  $('#setup-hint').textContent = typeof message === 'string' ? message : !session ? 'Chọn track và bộ dữ liệu để tải dữ liệu LiDAR.' : '';
  (field || $('#track')).focus();
}
$('#settings-button').onclick = $('#open-setup').onclick = () => openSettings();

document.querySelectorAll('.close-dialog').forEach(button => button.onclick = () => button.closest('dialog').close());
$('#grid-layer').onchange = draw;
function focusBox(rescale) {
  if (!frame?.footprint) return;
  const xy = frame.footprint;
  view.x = xy.reduce((v,p) => v+p[0]/4,0);
  view.y = xy.reduce((v,p) => v+p[1]/4,0);
  if (rescale) {
    const xs=xy.map(p=>p[0]), ys=xy.map(p=>p[1]);
    view.scale=Math.min(80,Math.max(1,Math.min(canvas.clientWidth/(Math.max(...xs)-Math.min(...xs)||1),canvas.clientHeight/(Math.max(...ys)-Math.min(...ys)||1))*.32));
  }
  view.centered=true; draw();
}
$('#focus-object').onclick = () => focusBox(true);
$('#follow').onchange = () => { if ($('#follow').checked) focusBox(false); };
$('#reset-camera').onclick = () => {view.x=0; view.y=0; view.scale=8; view.centered=true; draw();};

let reviewKey='', decisions={}, history=[];
function refreshReview() {
  const key=session ? 'egoprop.review.' + session.id + '.' + (session.revision || '') : '';
  if (key !== reviewKey) {
    reviewKey=key; history=[];

  }
  decisions = session?.decisions || {};
  const ready=session && !loadingFrame && frame?.frame.frame_id===currentId() && !boxDirty && !busy && session.run?.status!=='running';
  const proposal=ready && session.generated && session.review_ids.includes(currentId()) && !session.pending_write;
  const inlineEdit = boxEditor.parentElement === reviewEditor;
  $('#review-edit').setAttribute('aria-pressed', String(inlineEdit));
  $('#back-review').hidden = !session?.generated || inlineEdit;
  $('#back-review').disabled = busy || boxDirty;
  $('#skip-review').disabled = !proposal;
  $('#review-edit').disabled = !ready || !session.generated || session.pending_write || !frame?.editable_points;
  $('#review-edit').textContent = inlineEdit ? 'Đóng chỉnh sửa (E)' : 'Chỉnh sửa box (E)';
  $('#needs-fix').disabled=!proposal; $('#review-next').disabled=!proposal || decisions[currentId()]==='ok';
  $('#undo-review').disabled=!ready || !history.length;
  $('#queue-next').disabled=!ready || !reviewQueue().length;
  $('#anchor-toggle').disabled=!ready || !session.keyframes.includes(currentId());
  const count=Object.values(decisions).filter(v=>v==='ok').length;
  $('#decision-state').textContent=loadingFrame?'Đang tải frame…':session ? count+'/'+session.review_ids.length+' đề xuất đã duyệt · '+({ok:'Đã duyệt',fix:'Cần sửa'}[decisions[currentId()]] || (frame?.source==='prediction'?'Chưa duyệt':'Ngoài hàng đợi đề xuất')):'Chọn dữ liệu trong Cài đặt.';
  const complete = session?.generated && session.review_ids.every(fid => decisions[fid] === 'ok');
  $('#save-review').disabled = !ready || !complete || !!session.saved_review;
  $('#save-review').title = complete ? 'Hoàn tất xét duyệt và kiểm tra phạm vi xuất' : 'Duyệt toàn bộ đề xuất trước khi lưu';
  $('#review-next').hidden = !!complete;
  $('#save-review').classList.toggle('primary', !!complete && !session.saved_review);
  $('#apply-panel').hidden = workflowStep()!==4;
  $('#apply').textContent = session?.pending_write ? 'Xác minh lần ghi trước' : 'Xuất sang CVAT';
  $('#apply-summary').textContent = session?.saved_review ? 'Job ' + session.job + ' · Track ' + session.track + ' · Đã lưu ' + count + ' đề xuất đã duyệt.' : '';
  updateSteps(count);
  if (!session) return;
  const anchors=new Set([...document.querySelectorAll('#keyframes input:checked')].map(c=>c.value));
  const buttons=$('#timeline-strip').children;
  session.mapping.forEach((m,i)=>{
    const b=buttons[i]; if(!b)return;
    const anchor=anchors.has(m.frame_id);
    const fid = m.frame_id;
    const keyframe = session.keyframes.includes(fid);
    const edited = session.edited_ids.includes(fid);
    const decision = decisions[fid];
    const level = session.confidence[fid]?.level;
    const symbol = decision === 'ok' ? '✓' : decision === 'fix' ? '!' : anchor ? 'K' : keyframe ? 'M' :
      ['red','yellow'].includes(level) ? '!' : '·';
    const kind = symbol === 'K' ? 'keyframe' : symbol === 'M' ? 'manual' : level || '';
    b.className = [kind, i === index ? 'active' : ''].filter(Boolean).join(' ');
    b.setAttribute('aria-pressed', String(i === index));
    b.textContent = symbol;

    const source = edited ? 'Chỉnh sửa trên EgoProp' : keyframe ? 'Gán nhãn trên CVAT' :
      session.proposal_ids?.includes(fid) ? 'Đề xuất từ EgoProp' : 'Chưa có box';
    const type = anchor ? 'Keyframe' : keyframe ? 'Manual' : '';
    const lines = [`Frame ${m.cvat_frame} · ID ${fid}`, type ? type + ' · ' + source : source];
    if (edited) lines.push('Đã lưu trong phiên');
    if (level) {
      const qc = {green:'Ưu tiên thấp', yellow:'Cần xem lại', red:'Ưu tiên cao'}[level] || level;
      lines.push((edited ? 'QC trước khi sửa' : session.generated ? 'QC' : 'QC lần sinh trước') + ' · ' + qc);
    }
    if (decision) lines.push(decision === 'ok' ? 'Đã duyệt' : 'Cần sửa');
    lines.push(m.file);
    b.setAttribute('aria-label', lines.join('\n'));
  });
  if (!frameTooltip.hidden) showFrameTooltip(timelineStrip.querySelector('button:hover, button:focus-visible'));

}
function reviewQueue() {
  if (!session) return [];
  const mode=$('#queue-mode').value;
  const rank={red:0,yellow:1,green:2};
  const proposals=new Set(session.review_ids || []);
  const ids=session.mapping.map((m,i)=>i).filter(i=>{
    const fid=session.mapping[i].frame_id;
    return proposals.has(fid) && (mode==='fix'?decisions[fid]==='fix':mode==='approved'?decisions[fid]==='ok':decisions[fid]!=='ok');
  });
  if(mode==='priority') ids.sort((a,b)=>(rank[session.confidence[session.mapping[a].frame_id]?.level]??3)-(rank[session.confidence[session.mapping[b].frame_id]?.level]??3));
  return ids;
}
function advanceQueue() {
  stopPlay();const ids=reviewQueue();
  if (!ids.length) return notify('Đã hết frame trong hàng đợi này.');
  const next=$('#queue-mode').value==='priority'?ids[0]:ids.find(i=>i>index)??ids[0];
  showFrame(next).catch(e=>notify(e.message,true));
}
async function recordDecision(id, decision) {
  session = await api('/api/review-decision', {session:session.id, revision:session.revision,
    version:session.review_version, frame_id:id, decision});
  decisions = session.decisions;
}
function decide(value) {
  if ((value === 'ok' ? $('#review-next') : $('#needs-fix')).disabled) return;
  action(async () => {
    const id = currentId(), old = decisions[id];
    await recordDecision(id, value);
    history.push([id,old]); refreshReview();
    const queue = reviewQueue();
    const next = queue.find(i => i !== index);
    if ($('#auto-advance').checked && next !== undefined) await showFrame(next);
  });
}
$('#review-next').onclick=()=>decide('ok');
$('#needs-fix').onclick=()=>decide('fix');
$('#skip-review').onclick=()=>{
  const queue=reviewQueue();
  const position=queue.indexOf(index);
  if(queue.length) action(()=>showFrame(queue[(position+1)%queue.length]));
};
$('#undo-review').onclick=()=>action(async ()=>{
  const [id,old]=history.at(-1);
  await recordDecision(id,old || 'pending'); history.pop();
  await showFrame(session.mapping.findIndex(m=>m.frame_id===id));
});
$('#save-review').onclick = async () => {
  let completed = false;
  await action(async () => {
    session = await api('/api/save-review', {session:session.id,revision:session.revision,version:session.review_version});
    closeReviewEditor();
    completed = true;
  });
  if (completed && status.allow_write) askApply();
  else if (completed) notify('Đã hoàn tất xét duyệt. Dịch vụ đang ở chế độ chỉ đọc.');
};
$('#anchor-toggle').onclick=()=>{
  const box=[...document.querySelectorAll('#keyframes input')].find(c=>c.value===currentId());
  if(box)box.click();
};
$('#keyframes').onchange=() => action(async () => {
  const keyframes = [...document.querySelectorAll('#keyframes input:checked')].map(input => input.value);
  try { session = await api('/api/keyframes', {session:session.id, revision:session.revision, keyframes}); }
  finally { renderSession(); }
});
$('#queue-mode').onchange=refreshReview;
$('#queue-next').onclick=advanceQueue;
document.addEventListener('keydown',event=>{
  if(workspaceGuide.active || event.isComposing || event.repeat || document.querySelector('dialog[open]') || event.target.closest('input,textarea,select,[contenteditable=true]'))return;
  const key=event.key.toLowerCase();
  if(event.altKey || ((event.ctrlKey||event.metaKey)&&key!=='z'))return;
  if(event.target.closest('button,a') && ['enter',' '].includes(key))return;
  if (key==='escape') {
    if(drag) cancelDrag(); else if(boxDirty) $('#cancel-box').click();
    else inspectorPanel.hidden = true;
    return;
  }
  if (!session && key!=='?') return;
  if (event.shiftKey && ['arrowleft','arrowright'].includes(key) && !busy && !boxDirty) {
    event.preventDefault(); stopPlay(); showFrame(index + (key==='arrowleft'?-5:5)).catch(e=>notify(e.message,true));return;
  }
  if(key==='b' && !busy && !boxDirty){
    const previous=session.mapping.map((m,i)=>['red','yellow'].includes(session.confidence[m.frame_id]?.level)?i:-1).filter(i=>i>=0);
    if(previous.length){stopPlay();showFrame(previous.filter(i=>i<index).pop()??previous.at(-1)).catch(e=>notify(e.message,true));}
    return;
  }
  const id=(event.ctrlKey||event.metaKey)?((!$('#pane-box').hidden || boxEditor.parentElement === reviewEditor) ? (event.shiftKey?'redo-box':'undo-box') : null):{arrowleft:'previous',arrowright:'next',' ':'play',f:'focus-object',k:'anchor-toggle',w:'next-warning',n:'next-warning',e:'corner-edit',g:'grid-layer','?':'help-button'}[key];
  if (id === 'undo-box') {
    if (geometryHistory.length && !boxDirty && !loadingFrame && !busy && frame?.editable_points &&
        !session.pending_write && session.run?.status !== 'running') {
      event.preventDefault();
      action(() => commitBox(geometryHistory.at(-1), 'undo'));
    }
    return;
  }
  if(id && !$('#'+id).disabled){event.preventDefault();$('#'+id).click();}
});
const inspectorTabs=[...document.querySelectorAll('.inspector-tabs [role=tab]')];
const boxEditor = $('#pane-box > .panel');
const reviewEditor = $('#review-editor');
function closeReviewEditor() {
  if (boxEditor.parentElement !== reviewEditor) return;
  $('#pane-box').append(boxEditor);
  editMode = false;
}
function selectTab(active) {
  if (boxDirty && active !== $('#tab-box')) return;
  if (editMode && active !== $('#tab-box')) { editMode = false; $('#corner-edit').setAttribute('aria-pressed','false'); draw(); }
  if (active !== $('#tab-review') && boxEditor.parentElement === reviewEditor) {
    if (boxDirty) return;
    closeReviewEditor();
    updateButtons();
  }
  $('#pane-name').textContent = active.textContent;
  const menu = $('.inspector-menu');
  if (menu.open) {
    menu.open = false;
    menu.querySelector('summary').focus();
  }
  for(const tab of inspectorTabs) {
    const selected=tab===active;
    tab.setAttribute('aria-selected', String(selected));
    tab.tabIndex=selected ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden=!selected;
  }
}
inspectorTabs.forEach((tab,i)=>{
  tab.onclick=()=>selectTab(tab);
  tab.onkeydown=event=>{
    const direction={ArrowLeft:-1,ArrowRight:1}[event.key];
    if (!direction) return;
    event.preventDefault();event.stopPropagation();
    const next=inspectorTabs[(i+direction+inspectorTabs.length)%inspectorTabs.length];
    selectTab(next);next.focus();
  };
});
$('#change-track').onclick = openSettings;
$('#timeline-fold').onclick=event=>{
  const folded=document.querySelector('.timeline-panel').classList.toggle('folded');
  event.currentTarget.setAttribute('aria-expanded',String(!folded));
  event.currentTarget.setAttribute('aria-label',folded?'Mở timeline':'Thu gọn timeline');
  event.currentTarget.textContent=folded?'▸':'▾';
};
document.body.dataset.theme = localStorage.getItem('egoprop.workspaceTheme') === 'light' ? 'light' : 'dark';
const steps = [...document.querySelectorAll('[data-step]')];
function nextWorkflowAction() {
  if (!session || frozenApply || session.run?.status === 'running') return null;
  if (session.revision && session.applied === session.revision) return null;
  if (session.pending_write) return $('#apply-step');
  if (!session.generated) return $('#generate');
  return editMode ? $('#review-step') : $('#apply-step');
}
$('#workflow-next').onclick = () => nextWorkflowAction()?.click();

function updateSteps() {
  const applied = !!session?.revision && session.applied === session.revision;
  const running = session?.run?.status === 'running';
  const current = workflowStep();
  $('#generate').setAttribute('aria-busy', String(!!running));
  $('#review-step').disabled = !session?.generated || busy || boxDirty || running;
  $('#apply-step').disabled = busy || running || loadingFrame;
  const nextAction = nextWorkflowAction();
  const nextButton = $('#workflow-next');
  nextButton.disabled = busy || loadingFrame || boxDirty || !nextAction || nextAction.disabled;
  nextButton.title = nextAction?.getAttribute('aria-label') || '';

  $('.workflow ol').style.setProperty('--step-index', String(current - 1));
  steps.forEach((button,i) => {
    if (i+1 === current) button.setAttribute('aria-current','step');
    else button.removeAttribute('aria-current');
  });
  const hint = !session ? 'Thiết lập dữ liệu trong Cài đặt.' : boxDirty ? 'Lưu hoặc hủy bản chỉnh trước khi tiếp tục.' :
    session.pending_write ? (session.write_acknowledged ? 'Đã ghi, chưa xác minh.' : 'Chưa xác định kết quả ghi. Đối chiếu CVAT trong bước 4.') :
    running ? 'Đang sinh box…' : session.run?.status === 'failed' ? 'Sinh box thất bại. Kiểm tra dữ liệu và thử lại.' :
    applied ? 'Đã ghi và đọc lại xác minh từ CVAT.' : current===4 ? 'Đã lưu xét duyệt. Kiểm tra phạm vi trước khi ghi.' :
    current===3 ? 'Chọn frame trên thanh tin cậy để kiểm tra hoặc chỉnh box.' :
    'Có thể chỉnh box đầu vào trước khi bấm Bắt đầu.';
  if ($('#step-hint').textContent !== hint) $('#step-hint').textContent = hint;
}
for (const control of document.querySelectorAll('.camera-settings input[type=checkbox]')) {
  const key = 'egoprop.display.' + control.id;
  const saved = localStorage.getItem(key);
  if (saved !== null) control.checked = saved === 'true';
  control.addEventListener('change', () => localStorage.setItem(key, String(control.checked)));
}
$('#auto-advance').checked = localStorage.getItem('egoprop.autoAdvance') !== 'false';
$('#auto-advance').onchange = () => localStorage.setItem('egoprop.autoAdvance', String($('#auto-advance').checked));
function showInspector(tab) { inspectorPanel.hidden = false; selectTab($(tab)); }

$('#back-review').onclick = () => { editMode = false; showInspector('#tab-review'); updateButtons(); };
$('#review-step').onclick = () => { showInspector('#tab-review'); updateButtons(); };
$('#finish-export').onclick = $('#apply-step').onclick = () => askApply();
$('#review-edit').onclick = () => {
  stopPlay();
  if (boxEditor.parentElement === reviewEditor) closeReviewEditor();
  else { reviewEditor.append(boxEditor); editMode = true; canvas.focus(); }
  updateButtons();
};
let previousTab = '#tab-review', inspectorWasOpen = true;
$('#corner-edit').onclick = $('#input-edit').onclick = $('#edit-step').onclick = () => action(async () => {
  stopPlay();
  if (boxDirty) return notify('Lưu hoặc hủy bản chỉnh trước khi đổi chế độ.');
  if (editMode && !$('#pane-box').hidden) { editMode=false; showInspector(previousTab); inspectorPanel.hidden = !inspectorWasOpen; draw(); return; }
  inspectorWasOpen = !inspectorPanel.hidden;
  previousTab = '#' + document.querySelector('.inspector-tabs [aria-selected=true]').id;
  if (!frame?.editable_points) {
    const candidates = session.mapping.map((m,i) => session.keyframes.includes(m.frame_id) ? i : -1).filter(i => i >= 0);
    const nearest = candidates.reduce((a,b) => Math.abs(a-index) <= Math.abs(b-index) ? a : b);
    await showFrame(nearest);
  }
  showInspector('#tab-box');
  editMode = true;
  draw();
  canvas.focus();
});
$('#logout').onclick = () => action(async () => {
  stopPlay();
  await api('/api/logout', {});
  location.replace('/login');
});
let workspaceLoaded = false;
const workspaceGuide = createWorkspaceGuide({
  hasScene: () => Boolean(session),
  blocked: () => !workspaceLoaded || busy || loadingFrame || Boolean(drag || frozenApply) || session?.run?.status === 'running',
  pause: stopPlay,
  shortcuts: () => openDialog($('#shortcut-help'))
});
init().finally(() => { workspaceLoaded = true; workspaceGuide.updateAvailability(); });
