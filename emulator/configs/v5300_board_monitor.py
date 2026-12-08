# For Renode Monitor (IronPython). All stimuli enter through peripherals.
import base64
import binascii
import hashlib
import json


_keys = {
    'mode': ('gpioPortF', 7),
    'up': ('gpioPortA', 15),
    'down': ('gpioPortB', 3),
    'enter': ('gpioPortB', 4),
}


def _peripheral(name):
    return monitor.Machine['sysbus.' + name]


def mc_v5300_release_keys():
    for port, pin in _keys.values():
        _peripheral(port).OnGPIO(pin, True)


def _run_for(duration):
    if not 0 < float(duration) <= 120:
        raise ValueError('Virtual duration must be in (0, 120] seconds.')
    monitor.Parse('emulation RunFor "%s"' % float(duration))


def mc_v5300_key(key, hold='0.1', settle='0.5'):
    port, pin = _keys[key]
    gpio = _peripheral(port)
    uart = _peripheral('usartWire')
    reply = []

    def collect(value):
        reply.append(chr(value))

    uart.CharReceived += collect
    try:
        gpio.OnGPIO(pin, False)
        try:
            _run_for(hold)
        finally:
            gpio.OnGPIO(pin, True)
        _run_for(settle)
    finally:
        uart.CharReceived -= collect
    print('V5300 KEY ' + json.dumps({'key': key, 'tx': ''.join(reply)}, sort_keys=True))


def mc_v5300_cli(command, duration='0.4'):
    if not 1 <= len(command) <= 31 or any(ord(char) < 32 or ord(char) > 126 for char in command):
        raise ValueError('Use one command of 1 to 31 printable ASCII characters.')
    _uart_exchange(command + '\r', duration, {'command': command})


def mc_v5300_wire(hex_bytes, duration='0.4'):
    # One burst through the UART. Inter-burst silence is provided by RunFor.
    data = binascii.unhexlify(hex_bytes)
    if not 1 <= len(data) <= 32:
        raise ValueError('Use 1 to 32 bytes per burst.')
    _uart_exchange(data, duration, {'rx_hex': hex_bytes.lower()})


def _uart_exchange(data, duration, metadata):
    uart = _peripheral('usartWire')
    dma = _peripheral('dmaWire')
    reply = []

    def collect(value):
        reply.append(chr(value))

    before_bytes = dma.TransferredBytes
    before_half = dma.HalfTransfers
    before_idle = uart.IdleEvents
    uart.CharReceived += collect
    try:
        for char in data:
            uart.WriteChar(ord(char))
        _run_for(duration)
    finally:
        uart.CharReceived -= collect
    metadata.update({
        'tx': ''.join(reply),
        'dma_bytes': int(dma.TransferredBytes) - int(before_bytes),
        'dma_half_events': int(dma.HalfTransfers) - int(before_half),
        'idle_events': int(uart.IdleEvents) - int(before_idle),
    })
    print('V5300 CLI ' + json.dumps(metadata, sort_keys=True))


def mc_v5300_adc(sample):
    _peripheral('adcWire').SetSample(int(sample))


def mc_v5300_lcd(filename=None):
    monitor.Parse('pause')
    frame = _peripheral('lcdWire').GetFrame()
    pixels = sum(bin(value).count('1') for value in frame)
    if filename is not None:
        if not System.IO.Path.IsPathRooted(filename):
            image = 'source_firmware/V5300.v1.0.16.hex'
            root = next((path for path in monitor.CurrentPathPrefixes
                         if System.IO.File.Exists(System.IO.Path.Combine(path, image))), None)
            if root is None:
                raise ValueError('Use an absolute LCD export path.')
            filename = System.IO.Path.Combine(root, filename)
        stream = System.IO.FileStream(filename, System.IO.FileMode.CreateNew, System.IO.FileAccess.Write)
        try:
            stream.Write(frame, 0, len(frame))
        finally:
            stream.Close()
    print('V5300 LCD: 128x64, %d active pixels' % pixels)


def mc_v5300_state(label='live'):
    lcd = _peripheral('lcdWire')
    adc = _peripheral('adcWire')
    flash = _peripheral('configFlash')
    bus = monitor.Machine['sysbus']
    raw = ''.join(chr(value) for value in lcd.GetFrame())
    ram = ''.join(chr(value) for value in bus.ReadBytes(0x2000048F, 1024))
    ui = bus.ReadBytes(0x200002AC, 8)
    print('V5300 LCD ' + json.dumps({
        'label': label, 'width': 128, 'height': 64, 'packing': 'vertical-pages-lsb',
        'frame_sha256': hashlib.sha256(raw).hexdigest(),
        'pixels_on': sum(bin(ord(byte)).count('1') for byte in raw),
        'matches_firmware_buffer': raw == ram,
        'bus_data_bytes': int(lcd.DataBytes), 'display_enabled': bool(lcd.DisplayEnabled),
        'adc_conversions_read': int(adc.ConversionsRead), 'adc_last_sample': int(adc.LastSample),
        'mode_id': int(ui[0]), 'ui_phase': int(ui[1]),
        'cursor_row': int(ui[4]), 'cursor_column': int(ui[5]),
        'profile_slot': int(bus.ReadByte(0x200000BF)),
        'config_flash_erases': int(flash.PageErases),
        'config_flash_words': int(flash.ProgrammedWords),
        'remote': bool(bus.ReadByte(0x20000166)),
        'data_base64': base64.b64encode(raw),
    }, sort_keys=True))
