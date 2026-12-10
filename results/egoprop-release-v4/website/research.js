const timeline = [...document.querySelectorAll('.pipeline li')];
const tiles = [...document.querySelectorAll('.tiles button')];
const dialog = document.querySelector('#step-dialog');
let opener;
tiles.forEach(button => button.addEventListener('click', () => {
  opener = button;
  dialog.querySelector('div').replaceChildren(button.querySelector('img').cloneNode(), button.querySelector('template').content.cloneNode(true));
  dialog.showModal();
}));
dialog.addEventListener('close', () => opener?.focus());
function highlightStep() {
  let active = 0;
  timeline.forEach((step, i) => { if (step.getBoundingClientRect().top < innerHeight * .55) active = i; });
  timeline.forEach((step, i) => {
    step.classList.toggle('current', i === active);
    step.classList.toggle('complete', i < active);
    tiles[i].classList.toggle('current', i === active);
  });
}
addEventListener('scroll', highlightStep, {passive: true});
highlightStep();
const compare = document.querySelector('.reveal');
compare.querySelector('input').addEventListener('input', event => {
  compare.style.setProperty('--split', event.target.value + '%');
});

// The accessible HTML table contains the published CSV values rounded for display.
// Reuse its cells for the cards and chart so all three views agree.
const rows = [...document.querySelectorAll('#benchmark tbody tr')].map(row =>
  [...row.cells].map(cell => cell.textContent.trim()));
const definitions = [
  {label:'Sai số tâm', hint:'Càng thấp càng tốt', domain:15, axis:'15 m', digits:2},
  {label:'IoU 3D', hint:'Càng cao càng tốt', domain:1, axis:'1', digits:3},
  {label:'Strict', hint:'Số frame đạt ngưỡng trên 35 frame nội suy', domain:35, axis:'35', digits:0}
];
const numeric = value => parseFloat(value.replace(',', '.'));
const metrics = document.querySelector('#metrics');
const fieldset = document.querySelector('#metric-choice');
const bars = document.querySelector('#bars');
function node(tag, text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}
definitions.forEach((def, i) => {
  const final = rows.at(-1)[i + 1];
  const card = node('div');
  const number = node('strong', final);
  number.setAttribute('aria-hidden', 'true');
  const accessible = node('span', final);
  accessible.className = 'sr-metric';
  card.append(node('span', ['Sai số tâm trung bình','IoU 3D trung bình','Đạt ngưỡng strict'][i]), number, accessible, node('small', def.hint));
  metrics.append(card);
  const label = node('label');
  const radio = node('input');
  radio.type = 'radio'; radio.name = 'metric'; radio.checked = i === 1;
  radio.addEventListener('change', () => drawChart(i));
  label.append(radio, def.label); fieldset.append(label);
});
const charts = rows.map(row => {
  const line = node('div'), track = node('div'), bar = node('i'), value = node('strong');
  track.className = 'bar-track'; track.append(bar);
  line.append(node('span', row[0]), track, value); bars.append(line);
  return {bar,value};
});
function drawChart(i) {
  const def = definitions[i];
  document.querySelector('#scale').textContent = def.label + ' · 0 – ' + def.axis + ' · ' + def.hint;
  charts.forEach(({bar,value}, n) => {
    const text = rows[n][i + 1];
    value.textContent = text;
    bar.style.transform = 'scaleX(' + numeric(text) / def.domain + ')';
  });
}
drawChart(1);
const motion = matchMedia('(prefers-reduced-motion: reduce)');
if (!motion.matches) {
  const observer = new IntersectionObserver(entries => {
    if (!entries.some(entry => entry.isIntersecting)) return;
    observer.disconnect();
    const start = performance.now();
    function tick(now) {
      const t = motion.matches ? 1 : Math.min(1, (now - start) / 950);
      metrics.querySelectorAll('strong').forEach((el,i) => {
        const final = rows.at(-1)[i+1];
        const digits = definitions[i].digits;
        el.textContent = t === 1 ? final : (numeric(final) * t).toLocaleString('vi-VN',{minimumFractionDigits:digits,maximumFractionDigits:digits}) + [' m','','/35'][i];
      });
      if(t < 1) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  });
  observer.observe(metrics);
}
