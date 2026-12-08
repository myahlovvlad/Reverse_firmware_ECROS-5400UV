import { paintLcd, unpackBytesToFrameBuffer } from './vendor/lcd-bitmap-ide.mjs';

const canvas = document.querySelector('#board-lcd');
const status = document.querySelector('#board-status');
const terminal = document.querySelector('#board-tx');
const clock = document.querySelector('#advance-board');
const buttons = document.querySelectorAll('button');
const modes = { 1: 'A', 2: 'T', 3: 'C', 4: 'F', 5: 'Связь с ПК' };
let busy = false;
let ready = false;

async function act(action, value) {
  if (busy) return;
  busy = true;
  for (const button of buttons) button.disabled = true;
  if (action === 'reset') status.textContent = 'Перезапуск V5300…';
  try {
    const response = await fetch('/api/board', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, value }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);

    const frame = data.frame;
    const bytes = Uint8Array.from(atob(frame.data_base64), char => char.charCodeAt(0));
    paintLcd(canvas, unpackBytesToFrameBuffer(bytes, frame.width, frame.height));
    canvas.dataset.frame = frame.frame_sha256;
    status.textContent = `${modes[frame.mode_id] ?? `Код ${frame.mode_id}`} · LCD ${frame.bus_data_bytes} байт · АЦП ${frame.adc_last_sample}`;
    status.classList.remove('error');
    for (const exchange of data.exchanges) {
      if (exchange.tx || exchange.rx_hex) {
        terminal.textContent = (terminal.textContent + (exchange.tx || '[Без ответа]\n')).slice(-16000);
        terminal.scrollTop = terminal.scrollHeight;
      }
    }
    if (action === 'reset') terminal.textContent = '';
    ready = true;
  } catch (error) {
    ready = false;
    status.textContent = error.message;
    status.classList.add('error');
  } finally {
    busy = false;
    for (const button of buttons) button.disabled = false;
  }
}

for (const button of document.querySelectorAll('[data-key]')) {
  button.addEventListener('click', () => act('key', button.dataset.key));
}
document.querySelector('#restart-board').addEventListener('click', () => act('reset'));
document.querySelector('#board-cli').addEventListener('submit', event => {
  event.preventDefault();
  act('cli', document.querySelector('#board-command').value);
});
document.querySelector('#board-adc').addEventListener('submit', event => {
  event.preventDefault();
  act('adc', document.querySelector('#board-sample').valueAsNumber);
});
setInterval(() => {
  if (ready && clock.checked && !document.hidden) act('tick');
}, 1200);
act('frame');
