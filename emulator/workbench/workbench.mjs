import { createFrameBuffer, paintLcd, unpackBytesToFrameBuffer } from './vendor/lcd-bitmap-ide.mjs';
import { glyphs } from './vendor/lcd-glyphs.mjs';
import { request } from './api.mjs';

const byId = (id) => document.getElementById(id);
const display = byId('lcd');
const form = byId('workbench');
const format = (number, places) => number.toLocaleString('ru-RU', { maximumFractionDigits: places, useGrouping: false });
let original, measurement, active = 'original';
let displayMode = 'T';
let revision = 0;

function setStatus(id, value, error = false) {
  const status = byId(id);
  status.textContent = value;
  status.classList.toggle('error', error);
}

const extraGlyphs = {
  '#': ['.#.#.', '.#.#.', '#####', '.#.#.', '#####', '.#.#.', '.#.#.'],
  '(': ['..#', '.#.', '#..', '#..', '#..', '.#.', '..#'],
  ')': ['#..', '.#.', '..#', '..#', '..#', '.#.', '#..'],
  '*': ['.....', '#.#.#', '.###.', '#####', '.###.', '#.#.#', '.....'],
  '^': ['..#..', '.#.#.', '#...#', '.....', '.....', '.....', '.....'],
};

function lcdText(frame, text, x, y, preferred = 1, end = 128) {
  const characters = [...text].map((character) => glyphs[character] ?? extraGlyphs[character] ?? glyphs[' ']);
  const width = characters.reduce((total, bitmap) => total + bitmap[0].length + 1, 0);
  const scale = width * preferred > end - x ? 1 : preferred;
  for (const bitmap of characters) {
    if (x + bitmap[0].length * scale > end) break;
    for (const [row, pixels] of bitmap.entries()) {
      for (const [column, pixel] of [...pixels].entries()) {
        if (pixel !== '#') continue;
        for (let dy = 0; dy < scale; dy += 1) {
          frame[y + row * scale + dy]?.fill(true, x + column * scale, x + column * scale + scale);
        }
      }
    }
    x += (bitmap[0].length + 1) * scale;
  }
}

function measurementFrame(result, mode) {
  const frame = createFrameBuffer();
  const value = (number, places = 3) => Number.isFinite(number) ? format(number, places) : '-';
  const wave = result?.wavelength_nm ?? byId('wavelength').valueAsNumber;
  lcdText(frame, mode, 3, 3);
  if (Number.isFinite(wave)) lcdText(frame, `l=${value(wave, 1)} nm`, 68, 3);
  frame[12].fill(true);
  if (mode === 'F') {
    const law = { factor: 'C=m*A*F', linear: 'C=(m*A+k)*F', quadratic: 'C=(Q*A^2+m*A+k)*F' };
    lcdText(frame, law[byId('mode').value], 3, 16);
    frame[25].fill(true);
    lcdText(frame, `m=${value(byId('k').valueAsNumber, 4)}`, 3, 30, 1, 68);
    lcdText(frame, `k=${value(byId('b').valueAsNumber, 4)}`, 3, 42, 1, 68);
    if (byId('mode').value === 'quadratic') lcdText(frame, `Q=${value(byId('q').valueAsNumber)}`, 3, 54, 1, 68);
    lcdText(frame, `L=${value(byId('path-length').valueAsNumber, 1)} mm`, 70, 30);
    lcdText(frame, `F=${value(byId('multiplier').valueAsNumber, 4)}`, 70, 42);
    lcdText(frame, `n=${value(byId('replicates').valueAsNumber, 0)}`, 70, 54);
  } else if (mode === 'C') {
    const n = byId('replicates').valueAsNumber || result?.sample_count;
    if (Number.isFinite(n)) lcdText(frame, `n=${value(n, 0)}`, 25, 3);
    lcdText(frame, 'A', 28, 16);
    lcdText(frame, 'C', 58, 16);
    lcdText(frame, 'CAver', 93, 16);
    frame[25].fill(true);
    for (let y = 13; y < 64; y += 1) frame[y][87] = true;
    for (const [index, row] of (result?.series ?? []).entries()) {
      const y = 29 + index * 10;
      lcdText(frame, String(index + 1), 2, y, 1, 13);
      lcdText(frame, value(row.absorbance), 14, y, 1, 51);
      lcdText(frame, value(row.concentration), 52, y, 1, 86);
    }
    lcdText(frame, value(result?.concentration_average), 90, 29);
  } else {
    const reading = mode === 'T' ? `${value(result?.transmittance_pct, 2)} %` : value(result?.absorbance, 4);
    lcdText(frame, reading, 8, 29, 3);
  }
  return frame;
}

function showDisplay(mode = active) {
  active = mode;
  byId('original-mode').setAttribute('aria-pressed', mode === 'original');
  byId('calculated-mode').setAttribute('aria-pressed', mode === 'calculated');
  for (const button of document.querySelectorAll('[data-lcd-mode]')) {
    button.setAttribute('aria-pressed', mode === 'calculated' && displayMode === button.dataset.lcdMode);
  }
  if (mode === 'calculated') {
    paintLcd(display, measurementFrame(measurement, displayMode));
    const status = measurement ? `Режим ${displayMode} · ${measurement.source}` : 'Введите отсчёты и выполните расчёт.';
    setStatus('lcd-status', displayMode === 'F' ? 'F · параметры расчёта концентрации C' : status);
  } else {
    const bytes = original?.bytes;
    paintLcd(display, bytes ? unpackBytesToFrameBuffer(bytes) : createFrameBuffer());
    setStatus('lcd-status', original?.label ?? 'Загрузка кадра Renode…');
  }
}

function fillCapture(capture) {
  for (const id of ['source', 'gain', 'dark', 'reference', 'sample']) byId(id).value = capture[id];
  byId('wavelength').value = capture.wavelength_nm ?? '';
  invalidate();
}

function numberField(id) {
  const value = byId(id).valueAsNumber;
  if (!Number.isFinite(value)) throw new Error(`Укажите числовое значение в поле ${id.toUpperCase()}.`);
  return value;
}

function readCurve() {
  const mode = byId('mode').value;
  const unit = byId('unit').value.trim();
  if (!unit) throw new Error('Укажите единицу концентрации.');
  return { mode, k: numberField('k'), b: mode === 'factor' ? 0 : numberField('b'),
    q: mode === 'quadratic' ? numberField('q') : 0, unit,
    multiplier: numberField('multiplier'), path_length_mm: optionalNumber('path-length'), replicates: optionalNumber('replicates'),
    wavelength_nm: byId('curve-wave').value ? numberField('curve-wave') : null };
}

function updateMode() {
  const mode = byId('mode').value;
  byId('b-field').hidden = byId('b').disabled = mode === 'factor';
  byId('q-field').hidden = byId('q').disabled = mode !== 'quadratic';
}

function fillCurve(curve) {
  if (!['factor', 'linear', 'quadratic'].includes(curve.mode)
      || !['k', 'b', 'q'].every((key) => Number.isFinite(curve[key]))
      || (curve.wavelength_nm != null && (!Number.isFinite(curve.wavelength_nm) || curve.wavelength_nm <= 0))
      || typeof curve.unit !== 'string' || !curve.unit.trim() || curve.unit.length > 24) {
    throw new Error('Файл должен содержать mode, k, b, q и unit.');
  }
  for (const id of ['mode', 'k', 'b', 'q', 'unit']) byId(id).value = curve[id];
  byId('curve-wave').value = curve.wavelength_nm ?? '';
  byId('multiplier').value = curve.multiplier ?? 1;
  byId('path-length').value = curve.path_length_mm ?? '';
  byId('replicates').value = curve.replicates ?? '';
  updateMode();
  invalidate();
}

function invalidate() {
  revision += 1;
  if (active === 'calculated' && displayMode === 'F') showDisplay();
  if (!measurement) return;
  measurement = undefined;
  byId('transmission').textContent = '—';
  byId('absorbance').textContent = '—';
  byId('concentration').textContent = '—';
  setStatus('form-status', 'Параметры изменились. Выполните расчёт заново.');
  if (active === 'calculated') showDisplay();
}

function optionalNumber(id) {
  return byId(id).value ? numberField(id) : null;
}

function readings(id) {
  const tokens = byId(id).value.trim().split(/[\s,;]+/);
  if (tokens.some((token) => !/^\d+$/.test(token))) throw new Error('Отсчёты должны быть целыми числами.');
  return tokens.map(Number);
}

form.addEventListener('input', (event) => {
  if (event.target.type !== 'file') invalidate();
});
byId('mode').addEventListener('change', updateMode);
updateMode();
byId('original-mode').addEventListener('click', () => showDisplay('original'));
byId('calculated-mode').addEventListener('click', () => showDisplay('calculated'));
for (const button of document.querySelectorAll('[data-lcd-mode]')) {
  button.addEventListener('click', () => {
    displayMode = button.dataset.lcdMode;
    showDisplay('calculated');
    if (displayMode === 'F') byId('calibration-editor').scrollIntoView({ block: 'nearest' });
  });
}
byId('apply-to-c').addEventListener('click', () => {
  displayMode = 'C';
  showDisplay('calculated');
  form.requestSubmit();
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const started = ++revision;
  try {
    const capture = { source: byId('source').value.trim(), wavelength_nm: optionalNumber('wavelength'),
      gain: Number(byId('gain').value), dark: readings('dark'), reference: readings('reference'), sample: readings('sample') };
    const result = await request('/api/measure', { capture, curve: readCurve() });
    if (started !== revision) return;
    measurement = { ...result, source: capture.source, wavelength_nm: capture.wavelength_nm, sample_count: capture.sample.length };
    byId('transmission').textContent = `${format(result.transmittance_pct, 3)} %`;
    byId('absorbance').textContent = format(result.absorbance, 5);
    byId('concentration').textContent = `${format(result.concentration, 4)} ${result.unit}`;
    const wavelength = capture.wavelength_nm === null ? 'Длина волны не указана' : `${capture.wavelength_nm} нм`;
    setStatus('form-status', `${wavelength} · усиление ${capture.gain} · ${capture.sample.length} отсч.`);
    if (displayMode === 'F') displayMode = 'C';
    showDisplay('calculated');
  } catch (error) {
    if (started === revision) setStatus('form-status', error.message, true);
  }
});

byId('demo').addEventListener('click', () => {
  fillCapture({ source: 'Синтетический пример', wavelength_nm: 546, gain: 3,
    dark: [98, 102], reference: [10090, 10110], sample: [5090, 5110] });
  fillCurve({ mode: 'linear', k: 10, b: 2, q: 0, unit: 'мг/л', wavelength_nm: 546 });
  form.requestSubmit();
});

byId('capture-file').addEventListener('change', async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const started = ++revision;
  try {
    const text = await file.text();
    const isLog = /^\uFEFF?\d{4}-\d{2}-\d{2}T/m.test(text);
    const capture = isLog ? await request('/api/log', { log: text }) :
      await request('/api/capture', { csv: text, source: file.name });
    if (started !== revision) return;
    fillCapture({ ...capture, source: capture.source ?? `${file.name} · ${capture.reported_type ?? 'тип неизвестен'}` });
    const status = isLog ? `Извлечено ${capture.sample.length} отсчётов. Тип из журнала: ${capture.reported_type ?? 'не указан'}.` : `Загружен ${file.name}.`;
    setStatus('form-status', status);
  } catch (error) {
    if (started === revision) setStatus('form-status', error.message, true);
  } finally {
    event.target.value = '';
  }
});

byId('fit').addEventListener('click', async () => {
  const started = ++revision;
  try {
    const rows = byId('standards').value.trim().split(/\r?\n/);
    const points = rows.filter((row) => row.trim()).map((row, index) => {
      const fields = row.split(';').map((field) => field.trim().replace(',', '.'));
      if (fields.length !== 2 || !fields.every((field) => field && Number.isFinite(Number(field)))) {
        throw new Error(`Строка ${index + 1}: нужны два числа через точку с запятой.`);
      }
      return fields.map(Number);
    });
    const result = await request('/api/fit', { points, mode: byId('mode').value, unit: byId('unit').value.trim(),
      wavelength_nm: byId('curve-wave').value ? numberField('curve-wave') : null });
    if (started !== revision) return;
    fillCurve({ ...result.curve, path_length_mm: optionalNumber('path-length'), replicates: optionalNumber('replicates') });
    setStatus('fit-result', result.r2 === null ? 'Коэффициенты рассчитаны.' : `R² = ${format(result.r2, 5)}`);
  } catch (error) {
    if (started === revision) setStatus('fit-result', error.message, true);
  }
});

byId('curve-file').addEventListener('change', async (event) => {
  try {
    const file = event.target.files[0];
    if (file) {
      fillCurve(JSON.parse(await file.text()));
      setStatus('form-status', `Градуировка загружена из ${file.name}.`);
    }
  } catch (error) {
    setStatus('form-status', error.message, true);
  } finally {
    event.target.value = '';
  }
});

byId('save').addEventListener('click', () => {
  try {
    const blob = new Blob([JSON.stringify(readCurve(), null, 2) + '\n'], { type: 'application/json' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'v5300-calibration.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 0);
  } catch (error) {
    setStatus('form-status', error.message, true);
  }
});

try {
  const frame = await request('/api/lcd');
  const bytes = Uint8Array.from(atob(frame.data_base64), (char) => char.charCodeAt(0));
  if (frame.width !== 128 || frame.height !== 64 || frame.packing !== 'vertical-pages-lsb' || bytes.length !== 1024) {
    throw new Error('Ожидался кадр 128 × 64 в формате вертикальных страниц.');
  }
  original = { bytes, label: `Буфер оригинального V5300 · Renode · ${frame.address}` };
} catch (error) {
  original = { label: error.message };
}
showDisplay();
