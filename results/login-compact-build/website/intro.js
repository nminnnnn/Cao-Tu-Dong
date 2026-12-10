const toggle = document.querySelector('#theme');
toggle.addEventListener('click', () => {
  const dark = document.body.classList.toggle('night');
  toggle.setAttribute('aria-pressed', String(dark));
  toggle.textContent = dark ? '\u2600' : '\u263e';
});
const calculator = document.querySelector('#time');
const fields = [...calculator.querySelectorAll('.impact-field')];
const numbers = fields.map(field => field.querySelector('[type=number]'));
const sliders = fields.map(field => field.querySelector('[type=range]'));
const scenario = calculator.querySelector('#scenario');
const presets = {default: numbers.map(input => Number(input.defaultValue)), fast: [15,3,3,10,15], complex: [60,8,12,30,30]};
const frames = document.querySelectorAll('.prop-strip i').length;
const keys = document.querySelectorAll('.prop-strip .anchor-cell').length;
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const format = new Intl.NumberFormat('vi-VN', {maximumFractionDigits: 2});
const percent = new Intl.NumberFormat('vi-VN', {maximumFractionDigits: 1});
const direction = calculator.querySelector('#direction');
const duration = calculator.querySelector('#duration');
const note = calculator.querySelector('#time-breakdown');
let displayed;
let animation;
let announcement;
function showDuration(saved) {
  cancelAnimationFrame(animation);
  const start = displayed ?? saved;
  const since = performance.now();
  function paint(now) {
    const t = reduced.matches || start === saved ? 1 : Math.min(1, (now - since) / 260);
    displayed = start + (saved - start) * t;
    direction.textContent = displayed > 0 ? 'Tiết kiệm' : displayed < 0 ? 'Tăng thêm' : 'Thời gian tương đương';
    duration.textContent = displayed ? format.format(Math.abs(displayed) / 60) + ' phút' : '';
    if (t < 1) animation = requestAnimationFrame(paint);
  }
  paint(since);
}
function render() {
  const [draw, review, count, extra, wait] = numbers.map(input => input.valueAsNumber);
  const parts = [keys * draw, (frames - keys) * review, count * extra, wait];
  const manual = frames * draw;
  const assisted = parts.reduce((sum, value) => sum + value, 0);
  const saved = manual - assisted;
  const scale = Math.max(manual, assisted);
  showDuration(saved);
  note.textContent = manual === 0 ? '— (thời gian thủ công bằng 0)' : saved === 0 ? 'Chênh lệch 0%' :
    (saved > 0 ? 'Giảm ' : 'Tăng ') + percent.format(Math.abs(saved) * 100 / manual) + '% thời gian';
  calculator.querySelectorAll('.time-track i').forEach((bar, i) => {
    bar.style.width = (scale ? [manual, ...parts][i] * 100 / scale : 0) + '%';
  });
  calculator.querySelectorAll('.bar-heading span').forEach((label, i) => {
    label.textContent = format.format([manual, assisted][i] / 60) + ' phút';
  });
  calculator.querySelectorAll('.impact-legend dd').forEach((label, i) => {
    label.textContent = format.format(parts[i]) + ' giây';
  });
  clearTimeout(announcement);
  announcement = setTimeout(() => {
    calculator.querySelector('#impact-status').textContent = direction.textContent + ' ' + duration.textContent + '. ' + note.textContent;
  }, 380);
}
function sync(i) {
  const n = numbers[i];
  const slider = sliders[i];
  slider.max = Math.max(Number(slider.dataset.limit), n.valueAsNumber);
  slider.value = n.value;
  slider.setAttribute('aria-valuetext', n.value + ' ' + fields[i].querySelector('span').textContent);
}
function clearError(i) {
  fields[i].querySelector('small').textContent = '';
  numbers[i].removeAttribute('aria-invalid');
}
function changeField(i) {
  scenario.value = 'custom';
  if (!numbers[i].validity.valid) return;
  clearError(i);
  sync(i);
  if (numbers.every(n => n.validity.valid)) render();
}
fields.forEach((field, i) => {
  const n = numbers[i];
  sync(i);
  n.addEventListener('input', () => changeField(i));
  n.addEventListener('blur', () => {
    if (n.validity.valid) { n.value = String(n.valueAsNumber); return; }
    n.setAttribute('aria-invalid', 'true');
    field.querySelector('small').textContent = 'Nhập số nguyên từ ' + n.min + ' đến ' + n.max + '. Kết quả giữ theo lần nhập hợp lệ.';
  });
  sliders[i].addEventListener('input', () => {
    n.value = sliders[i].value;
    changeField(i);
  });
});
function applyPreset(name) {
  scenario.value = name;
  numbers.forEach((n, i) => {
    n.value = presets[name][i];
    clearError(i);
    sync(i);
  });
  render();
}
scenario.addEventListener('change', () => applyPreset(scenario.value));
calculator.querySelector('#reset-impact').addEventListener('click', () => applyPreset('default'));
render();
// Geometry and frame order come from the synthetic UI fixture, track 19.
function setupPropagation() {
  const figure = document.querySelector('.propagation');
  const cells = [...figure.querySelectorAll('.prop-strip i')];
  const markers = [...figure.querySelectorAll('.prop-frame')];
  const path = figure.querySelector('#prop-path');
  const centers = path.getAttribute('points').split(' ');
  const controls = figure.querySelector('.prop-controls');
  const buttons = [...controls.querySelectorAll('button')];
  const proposals = cells.map((cell, i) => cell.matches('.proposal-cell') ? i : -1).filter(i => i >= 0);
  const descriptions = [
    'Người gán nhãn vẽ box tại các frame 0, 8, 16, 24, 32 và 40.',
    'EgoProp sinh box giữa các keyframe. Viền xe cho biết vị trí và hướng tại frame đang xem.',
    'Duyệt đề xuất và chỉnh box khi cần trước khi hoàn tất track.'
  ];
  let previous = -1;
  function show(count) {
    if (count === previous) return;
    previous = count;
    const stage = count === 0 ? 0 : count === proposals.length ? 2 : 1;
    const current = stage === 2 ? frames - 1 : proposals[count - 1] ?? 0;
    cells.forEach((cell, i) => {
      const pending = i > current && cell.matches('.proposal-cell');
      cell.classList.toggle('pending', pending);
      markers[i].setAttribute('visibility', pending ? 'hidden' : 'visible');
      markers[i].querySelector('.footprint').setAttribute('visibility', i === current ? 'visible' : 'hidden');
    });
    path.setAttribute('points', centers.slice(0,current + 1).join(' '));
    figure.querySelector('#prop-frame-id').textContent = 'FRAME ' + current;
    figure.querySelector('#prop-phase').textContent = buttons[stage].textContent;
    figure.querySelector('#prop-description').textContent = descriptions[stage];
    figure.querySelector('#prop-count').textContent = count + '/' + proposals.length + ' đề xuất · ' + (keys + count) + '/' + frames + ' frame có box';
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === stage)));
  }
  controls.hidden = false;
  let manual = false;
  let scheduled = false;
  function onScroll() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => {
      scheduled = false;
      const bounds = figure.getBoundingClientRect();
      if (bounds.bottom <= 0 || bounds.top >= innerHeight) manual = false;
      if (manual) return;
      const progress = (innerHeight * .68 - bounds.top) / Math.min(innerHeight * .55, bounds.height * .82);
      show(reduced.matches ? proposals.length : Math.round(Math.min(1, Math.max(0, progress)) * proposals.length));
    });
  }
  buttons.forEach((button, i) => button.addEventListener('click', () => {
    manual = true;
    show([0, Math.ceil(proposals.length / 2), proposals.length][i]);
  }));
  addEventListener('scroll', onScroll, {passive:true});
  addEventListener('resize', onScroll);
  addEventListener('pageshow', onScroll);
  reduced.addEventListener('change', () => { manual = false; onScroll(); });
  onScroll();
}
setupPropagation();
