"use strict";
const $ = selector => document.querySelector(selector);
let status, job, session, frame, index = 0, frameRequest = 0, playing = null, busy = false, poll = null;
let boxDirty = false, boxDraft = null;
let csrf = '', openAfterApply = false, frozenApply = null, toastTimer;
const params = new URLSearchParams(location.search);
const rememberedFields = ['job-url', 'manifest', 'mapping', 'data-root', 'track'];
let savedTrack = '';
function settingsCookieName() {
  return 'egoprop_paths_' + encodeURIComponent(status.cvat_origin);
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
  clearTimeout(toastTimer); $('#toast').textContent = message;
  $('#toast').className = `toast${error ? ' error' : ''}`;
  toastTimer = setTimeout(() => $('#toast').classList.add('hidden'), error ? 15000 : 6500);
}
async function api(path, data) {
  const response = await fetch(path, data === undefined ? {cache: 'no-store'} : {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-EgoProp-CSRF': csrf}, body: JSON.stringify(data)
  });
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
  const ready = !!session && !busy && !running;
  for (const id of ['reload', 'previous', 'next', 'play', 'next-warning', 'timeline']) $(`#${id}`).disabled = !ready || boxDirty;
  $('#generate').disabled = !ready || boxDirty;
  $('#apply').disabled = !ready || boxDirty || !session?.revision || !status?.allow_write;
  $('#open-cvat').disabled = !ready || boxDirty || !session?.revision || !status?.allow_write;
  $('#confirm-apply').disabled = busy;
  for (const button of document.querySelectorAll('#connect-form button,#job-form button,#scene-form button,#verify-form button')) button.disabled = busy || running || boxDirty;
  const editing = !!frame?.editable_points && !busy && !running;
  $('#edit-mode').disabled = !editing;
  for (const input of document.querySelectorAll('.box-edit-fields input')) input.disabled = !editing || !$('#edit-mode').checked;
  $('#save-box').disabled = !editing || !boxDirty;
  $('#cancel-box').disabled = !editing || !boxDirty;
  if (session) {
    $('#open-cvat').textContent = session.applied === session.revision && session.applied ? 'Mở frame trong CVAT' : 'Áp dụng & mở frame này';
  }
}
function stopPlay() { clearInterval(playing); playing = null; $('#play').textContent = 'Phát'; }
function currentId() { return session?.mapping[index]?.frame_id; }
function renderSession() {
  if (!session) return;
  $('#context-title').textContent = `${session.origin} · Task ${session.task} / Job ${session.job} · Track ${session.track} · ${session.name}`;
  $('#timeline').max = session.mapping.length - 1;
  $('#first-frame').textContent = `Frame ${session.mapping[0].cvat_frame}`;
  $('#last-frame').textContent = `Frame ${session.mapping.at(-1).cvat_frame}`;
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
  $('#timeline-strip').replaceChildren();
  for (const [i, mapping] of session.mapping.entries()) {
    const button = document.createElement('button');
    button.className = session.keyframes.includes(mapping.frame_id) ? 'manual' : session.confidence[mapping.frame_id]?.level || '';
    button.title = `Frame ${mapping.cvat_frame} · ${mapping.file}`;
    button.setAttribute('aria-label', button.title);
    button.addEventListener('click', () => { if (!busy) { stopPlay(); showFrame(i).catch(e => notify(e.message, true)); } });
    $('#timeline-strip').append(button);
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
  const result = await api(`/api/frame?session=${session.id}&frame_id=${encodeURIComponent(requestedId)}`);
  if (request !== frameRequest || currentId() !== requestedId) return;
  frame = result;
  fillBoxEditor();
  session.frame_id = requestedId;
  $('#empty-view').hidden = true;
  $('#viewer-file').textContent = frame.frame.file;
  $('#timeline').value = index;
  $('#frame-label').textContent = `Frame ${frame.frame.cvat_frame} · Sample ${frame.frame.sample}`;
  $('#detail-frame').textContent = `${frame.frame.cvat_frame} / ${frame.frame.sample}`;
  $('#detail-source').textContent = `${session.track} / ${frame.source === 'manual' ? 'Thủ công' : frame.source === 'prediction' ? 'Prediction C' : 'Chưa gán nhãn'}`;
  $('#detail-time').textContent = frame.frame.timestamp.toFixed(6) + ' s';
  $('#point-info').textContent = `${frame.point_count.toLocaleString('vi-VN')} điểm · không dùng GT`;
  const level = frame.source === 'manual' ? 'manual' : frame.confidence?.level || '';
  $('#confidence').className = `confidence-label ${level}`;
  $('#confidence').textContent = {manual: 'Box thủ công', green: 'Ưu tiên thấp', yellow: 'Cần xem lại', red: 'Ưu tiên cao'}[level] || (frame.box ? 'Cần sinh lại confidence' : 'Chưa có box');
  $('#reasons').replaceChildren();
  for (const reason of frame.confidence?.reasons || []) {
    const li = document.createElement('li'); li.textContent = reasons[reason] || reason; $('#reasons').append(li);
  }
  [...$('#timeline-strip').children].forEach((button, i) => {button.classList.toggle('active', i === index); button.setAttribute('aria-pressed', String(i === index));});
  if (!view.centered) fitView();
  draw();
}
async function loadJob() {
  const parsed = EgoPropLink.parseJob($('#job-url').value, status.cvat_origin);
  job = await api('/api/job', parsed);
  stopPlay(); clearTimeout(poll); session = null; frame = null; ++frameRequest;
  $('#empty-view').hidden = false; draw();
  $('#job-info').textContent = `${job.name} · ${job.tracks.length} track cuboid`;
  $('#track').replaceChildren();
  for (const track of job.tracks) {
    const option = document.createElement('option'); option.value = track.id;
    option.textContent = `#${track.id} · ${track.label} · frame ${track.first_frame}`; $('#track').append(option);
  }
  if ([...$('#track').options].some(option => option.value === savedTrack)) $('#track').value = savedTrack;
  trackPreview(); updateButtons();
  if (!job.tracks.length) notify('Job chưa có track cuboid. Vẽ cùng một xe ở ít nhất hai frame rồi Save.', true);
}
function trackPreview() {
  const track = job?.tracks.find(t => t.id === Number($('#track').value));
  $('#track-preview').replaceChildren();
  if (!track) return;
  $('#track-info').textContent = `#${track.id} · ${track.shapes} shape · box đầu tại frame ${track.first_frame}`;
  const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  const length = track.box[6], width = track.box[7], scale = Math.min(140 / Math.max(length, .1), 38 / Math.max(width, .1));
  for (const [k, v] of Object.entries({x: 125 - length * scale / 2, y: 30 - width * scale / 2, width: length * scale, height: width * scale, fill: '#b5f5d6', stroke: '#14734f', 'stroke-width': 2})) rect.setAttribute(k, v);
  $('#track-preview').append(rect);
}
async function resume(id) {
  stopPlay();
  session = await api(`/api/session?session=${id}`);
  index = Math.max(0, session.mapping.findIndex(m => m.frame_id === session.frame_id));
  if (params.has('frame')) {
    const incoming = session.mapping.findIndex(m => m.cvat_frame === Number(params.get('frame')));
    if (incoming >= 0) index = incoming;
    else notify('Frame trong URL không có trong mapping; giữ vị trí review đã nhớ.', true);
  }
  if (job && Number(job.job) === Number(session.job)) $('#track').value = String(session.track);
  $('#manifest').value = session.manifest;
  $('#mapping').value = session.mapping_path;
  $('#data-root').value = session.data_root;
  rememberSettings();
  view.centered = false; renderSession(); await showFrame(index);
  if (session.run?.status === 'running') pollRun();
}
async function pollRun() {
  clearTimeout(poll);
  try {
    session = await api(`/api/session?session=${session.id}`);
    const run = session.run;
    $('#progress').hidden = !run || run.status !== 'running';
    if (run?.status === 'running') {
      $('#progress').max = run.total; $('#progress').value = run.done;
      $('#generation-status').textContent = `${run.done} / ${run.total} frame · C + T15 v2`;
      updateButtons(); poll = setTimeout(pollRun, 800);
    } else {
      renderSession(); await showFrame(index);
      if (run?.status === 'failed') notify(`Sinh box thất bại: ${run.error}. Phiên prediction trước được giữ lại.`, true);
      else notify('Đã sinh box và tính confidence T15 v2.');
    }
  } catch (error) { notify(error.message, true); }
}
function askApply(openFrame = false) {
  stopPlay();
  if (boxDirty) { notify('Lưu hoặc hủy chỉnh sửa đang nhập trước khi áp dụng.', true); return; }
  if (!session?.revision) return;
  openAfterApply = openFrame;
  frozenApply = {session: session.id, revision: session.revision, frame_id: currentId()};
  $('#apply-preview').textContent = `${session.origin}\nTask ${session.task} / Job ${session.job} / Track ${session.track}\n${session.keyframes.length} box thủ công · bản chỉnh BEV được ghi khi áp dụng\n${session.predictions} prediction\nPhiên ${session.revision.slice(0, 8)}`;
  $('#apply-note').textContent = openFrame ? `Sau khi xác minh, mở frame ${session.mapping[index].cvat_frame} · ${session.mapping[index].file}` : 'Lần ghi này chỉ cập nhật track đang chọn.';
  $('#apply-dialog').showModal();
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
$('#connect-form').addEventListener('submit', event => {event.preventDefault(); action(async () => {
  const connected = await api('/api/connect', {token: $('#token').value, auth_scheme: $('#auth-scheme').value}); $('#token').value = '';
  $('#connection-state').textContent = `Đã kết nối: ${connected.username}`;
  if ($('#job-url').value) await loadJob();
});});
$('#job-form').addEventListener('submit', event => {event.preventDefault(); action(loadJob);});
$('#track').addEventListener('change', () => { savedTrack = $('#track').value; trackPreview(); });
$('#scene-form').addEventListener('submit', event => {event.preventDefault(); action(async () => {
  if (!job) throw new Error('Đọc job CVAT trước khi mở scene.');
  stopPlay();
  const linked = await api('/api/link', {task: job.task, job: job.job, track: Number($('#track').value),
    manifest: $('#manifest').value, mapping: $('#mapping').value, data_root: $('#data-root').value});
  await resume(linked.id);
  notify('Đã đối chiếu scene và CVAT. Xác nhận keyframe trước khi sinh box.');
});});
$('#generate').addEventListener('click', () => action(async () => {
  stopPlay(); const keyframes = [...document.querySelectorAll('#keyframes input:checked')].map(input => input.value);
  session.run = await api('/api/generate', {session: session.id, keyframes});
  updateButtons(); pollRun();
}));
$('#reload').addEventListener('click', () => action(async () => {
  stopPlay(); const fid = currentId(); session = await api('/api/reload', {session: session.id, frame_id: fid});
  renderSession(); await showFrame(index);
  notify(session.changed.length ? `Nhận ${session.changed.length} frame thay đổi. Box đã sửa được bảo vệ; chọn làm keyframe nếu muốn nội suy lại.` : 'Không có thay đổi. Nếu vừa sửa, kiểm tra đã Save trong CVAT.');
}));
$('#apply').addEventListener('click', () => askApply());
$('#cancel-apply').addEventListener('click', () => $('#apply-dialog').close());
$('#confirm-apply').addEventListener('click', () => action(async () => {
  const frozen = frozenApply;
  session = await api('/api/apply', {session: frozen.session, revision: frozen.revision, confirmed: true});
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
  stopPlay(); const warnings = session.mapping.map((m, i) => ['red', 'yellow'].includes(session.confidence[m.frame_id]?.level) ? i : -1).filter(i => i >= 0);
  if (!warnings.length) return notify('Không có cảnh báo trong phiên prediction hiện tại.');
  showFrame(warnings.find(i => i > index) ?? warnings[0]).catch(e => notify(e.message, true));
});
$('#play').addEventListener('click', () => {
  if (playing) return stopPlay();
  $('#play').textContent = 'Dừng';
  let loading = false;
  playing = setInterval(async () => {
    if (loading) return;
    if (index >= session.mapping.length - 1) return stopPlay();
    loading = true;
    try { await showFrame(index + 1); } catch (e) { stopPlay(); notify(e.message, true); }
    finally { loading = false; }
  }, 350);
});
const boxInputs = [...document.querySelectorAll('.box-edit-fields input')];
function fillBoxEditor() {
  boxDraft = frame?.editable_points?.slice() || null;
  boxDirty = false;
  boxInputs.forEach((input, i) => {
    input.value = boxDraft ? String(i >= 3 && i <= 5 ? boxDraft[i] * 180 / Math.PI : boxDraft[i]) : '';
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
  if (!boxDraft || boxInputs.some(n => !n.validity.valid || !Number.isFinite(n.valueAsNumber))) return;
  boxDraft = boxInputs.map((n,j) => j >= 3 && j <= 5 ? n.valueAsNumber*Math.PI/180 : n.valueAsNumber);
  previewBox();
}));
$('#edit-mode').addEventListener('change', updateButtons);
$('#cancel-box').addEventListener('click', () => {
  boxDirty = false; action(() => showFrame(index));
});
$('#box-edit-form').addEventListener('submit', event => {
  event.preventDefault();
  action(async () => {
    session = await api('/api/edit-box', {session:session.id,frame_id:currentId(),points:boxDraft,revision:session.revision});
    boxDirty = false; renderSession(); await showFrame(index);
    notify('Đã lưu box vào phiên. Bấm Áp dụng vào CVAT để ghi.');
  });
});
addEventListener('beforeunload', event => {if (boxDirty) {event.preventDefault(); event.returnValue='';}});
const canvas = $('#bev'), ctx = canvas.getContext('2d');
function fitView() {
  if (frame?.footprint) {
    view.x = frame.footprint.reduce((sum, p) => sum + p[0], 0) / 4;
    view.y = frame.footprint.reduce((sum, p) => sum + p[1], 0) / 4;
  } else { view.x = 0; view.y = 0; }
  view.scale = 8; view.centered = true; draw();
}
function draw() {
  const width = canvas.clientWidth, height = canvas.clientHeight, ratio = devicePixelRatio || 1;
  canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.fillStyle = '#10282e'; ctx.fillRect(0, 0, width, height);
  const project = p => [width / 2 + (p[0] - view.x) * view.scale, height / 2 - (p[1] - view.y) * view.scale];
  ctx.strokeStyle = '#203c43'; ctx.lineWidth = 1;
  const grid = 5;
  for (let x = Math.floor(view.x - width / view.scale / 2); x <= view.x + width / view.scale / 2; x++) if (x % grid === 0) {
    const [px] = project([x, 0]); ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, height); ctx.stroke();
  }
  for (let y = Math.floor(view.y - height / view.scale / 2); y <= view.y + height / view.scale / 2; y++) if (y % grid === 0) {
    const [, py] = project([0, y]); ctx.beginPath(); ctx.moveTo(0, py); ctx.lineTo(width, py); ctx.stroke();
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
    ctx.font = '13px monospace'; ctx.fillText(`#${session.track}`, x + 10, y - 12);
  }
  ctx.fillStyle = '#90adb0'; ctx.font = '12px monospace'; ctx.fillText('+Y', 15, 23); ctx.fillText('+X', width - 35, height - 18);
  ctx.fillText('5 m', 16, height - 18); ctx.fillRect(16, height - 33, 5 * view.scale, 2);
}
function zoom(factor) {view.scale = Math.min(80, Math.max(1, view.scale * factor)); draw();}
$('#zoom-in').addEventListener('click', () => zoom(1.3)); $('#zoom-out').addEventListener('click', () => zoom(1 / 1.3));
$('#fit').addEventListener('click', fitView);
$('#show-points').addEventListener('change', draw); $('#show-box').addEventListener('change', draw);
canvas.addEventListener('wheel', event => {event.preventDefault(); zoom(event.deltaY < 0 ? 1.12 : 1 / 1.12);}, {passive: false});
let drag = null;
canvas.addEventListener('pointerdown', event => {
  if (busy || session?.run?.status === 'running') return;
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
  drag = [event.clientX,event.clientY,$('#edit-mode').checked && boxDraft && inside];
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener('pointermove', event => {
  if (!drag) return;
  if (drag[2]) {
    boxDraft[0] += (event.clientX-drag[0])/view.scale;
    boxDraft[1] -= (event.clientY-drag[1])/view.scale;
    boxInputs[0].value=boxDraft[0]; boxInputs[1].value=boxDraft[1];
    drag=[event.clientX,event.clientY,true]; previewBox(); return;
  }
  view.x -= (event.clientX - drag[0]) / view.scale; view.y += (event.clientY - drag[1]) / view.scale;
  drag = [event.clientX, event.clientY]; draw();
});
canvas.addEventListener('pointerup', () => {drag = null;}); canvas.addEventListener('pointercancel', () => {drag = null;});
new ResizeObserver(draw).observe(canvas.parentElement);
async function init() {
  try {
    status = await api('/api/status'); csrf = status.csrf;
    restoreSettings();
    $('#auth-scheme').value = status.auth_scheme;
    $('#service-address').textContent = `v${status.version} · ${status.cvat_origin}`;
    $('#write-mode').textContent = status.allow_write ? 'Cho phép ghi có xác nhận' : 'Chỉ đọc';
    $('#scene-root').textContent = `Scene-root: ${status.scene_root}`;
    if (status.authenticated) $('#connection-state').textContent = 'Đã cấu hình token trên dịch vụ local.';
    if (params.has('origin') && EgoPropLink.origin(params.get('origin')) !== status.cvat_origin) {
      throw new Error('CVAT trong link không khớp dịch vụ local. Kiểm tra --cvat khi khởi động.');
    }
    if (params.has('task') && params.has('job')) {
      const candidate = new URL(`/tasks/${params.get('task')}/jobs/${params.get('job')}`, status.cvat_origin);
      if (params.has('frame')) candidate.searchParams.set('frame', params.get('frame'));
      const parsed = EgoPropLink.parseJob(candidate.href, status.cvat_origin);
      $('#job-url').value = candidate.href;
      if (status.authenticated) await loadJob();
      status.sessions = status.sessions.filter(s => Number(s.task) === parsed.task && Number(s.job) === parsed.job);
    }
    if (!job && $('#job-url').value && status.authenticated) await loadJob();
    if (job) status.sessions = status.sessions.filter(s => Number(s.task) === Number(job.task) && Number(s.job) === Number(job.job));
    for (const prior of status.sessions) {
      const button = document.createElement('button');
      button.textContent = `Tiếp tục job ${prior.job} · track ${prior.track} · ${prior.name}`;
      button.addEventListener('click', () => action(() => resume(prior.id))); $('#resume-list').append(button);
    }
    if (status.sessions.length === 1 && status.authenticated) await resume(status.sessions[0].id);
    updateButtons();
  } catch (error) { notify(error.message, true); $('#review-status').textContent = error.message; }
}
init();
