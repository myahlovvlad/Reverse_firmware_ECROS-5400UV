import { request } from './api.mjs';

const byId = (id) => document.getElementById(id);
const dialog = byId('serial-dialog');
const portSelect = byId('serial-port');
const status = byId('serial-status');
const fields = ['baudrate', 'bytesize', 'parity', 'stopbits', 'flow'];
let connected = null;

function showStatus(text, error = false) {
  status.textContent = text;
  status.classList.toggle('error', error);
}

function updateControls(pending = false) {
  const established = Boolean(connected);
  portSelect.disabled = pending || established;
  for (const id of fields) byId(id).disabled = pending || established;
  byId('serial-detect').disabled = pending || established;
  byId('serial-open').hidden = established;
  byId('serial-open').disabled = pending;
  byId('serial-close').hidden = !established;
  byId('serial-close').disabled = pending;
  byId('device').textContent = established ? `${connected.port} · подключён` : 'Подключение к прибору';
  if (established) showStatus([connected.port, connected.model, connected.version].filter(Boolean).join(' · '));
}

async function refreshPorts() {
  const snapshot = await request('/api/serial');
  const selected = snapshot.connected?.port ?? portSelect.value;
  const placeholder = new Option('Выберите порт', '');
  placeholder.disabled = true;
  portSelect.replaceChildren(placeholder, ...snapshot.ports.map(({ port, label }) => new Option(`${port} · ${label}`, port)));
  portSelect.value = snapshot.ports.some(({ port }) => port === selected) ? selected : '';
  connected = snapshot.connected;
  return snapshot;
}

byId('device').addEventListener('click', async () => {
  dialog.showModal();
  showStatus('Получение списка портов…');
  updateControls(true);
  try {
    const snapshot = await refreshPorts();
    if (!connected) showStatus(snapshot.ports.length ? 'Выберите порт прибора или запустите автоопределение.' : 'Последовательные порты не найдены.');
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    updateControls();
  }
});

byId('serial-dismiss').addEventListener('click', () => dialog.close());

byId('serial-detect').addEventListener('click', async () => {
  updateControls(true);
  showStatus('Поиск USB-последовательного порта…');
  try {
    await refreshPorts();
    const detected = await request('/api/serial/detect', {});
    portSelect.value = detected.port;
    for (const id of fields) byId(id).value = detected[id];
    showStatus(`${detected.port} · 115200, 8N1. Нажмите «Подключить» для проверки ответа прибора.`);
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    updateControls();
  }
});

byId('serial-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const settings = { port: portSelect.value, baudrate: Number(byId('baudrate').value),
    bytesize: Number(byId('bytesize').value), parity: byId('parity').value,
    stopbits: Number(byId('stopbits').value), flow: byId('flow').value };
  updateControls(true);
  showStatus(`Проверка обмена через ${settings.port}…`);
  try {
    connected = await request('/api/serial/open', settings);
  } catch (error) {
    showStatus(error.message, true);
  } finally {
    updateControls();
  }
});

byId('serial-close').addEventListener('click', async () => {
  updateControls(true);
  try {
    await request('/api/serial/close', {});
    connected = null;
    showStatus('Прибор отключён.');
  } catch (error) {
    connected = (await request('/api/serial')).connected;
    showStatus(error.message, true);
  } finally {
    updateControls();
  }
});
