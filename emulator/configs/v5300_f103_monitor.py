import base64
import hashlib
import json


_f103_keys = {'mode': 9, 'up': 8, 'down': 7, 'enter': 6}


def _f103_bus(name):
    return monitor.Machine['sysbus.' + name]


def _f103_run(seconds):
    duration = float(seconds)
    if not 0 < duration <= 120:
        raise ValueError('Expected 0 < duration <= 120.')
    monitor.Parse('emulation RunFor "%s"' % duration)


def mc_v5300_f103_release():
    for pin in _f103_keys.values():
        _f103_bus('gpioPortB').OnGPIO(pin, True)


def _f103_exchange(metadata, activity):
    received = []
    uart = _f103_bus('serialPeer')

    def collect(value):
        received.append(int(value))

    uart.CharReceived += collect
    try:
        activity()
    finally:
        uart.CharReceived -= collect
    metadata.update({
        'tx': ''.join(chr(value) if value < 128 else '\\x%02x' % value for value in received),
        'tx_hex': ''.join('%02x' % value for value in received),
    })
    print('V5300 F103 EXCHANGE ' + json.dumps(metadata, sort_keys=True))


def mc_v5300_f103_key(key, hold='0.06', settle='0.55'):
    gpio = _f103_bus('gpioPortB')
    pin = _f103_keys[key]

    def navigate():
        gpio.OnGPIO(pin, False)
        try:
            _f103_run(hold)
        finally:
            gpio.OnGPIO(pin, True)
        _f103_run(settle)

    _f103_exchange({'key': key}, navigate)


def mc_v5300_f103_cli(command, duration='0.4'):
    if not 1 <= len(command) <= 120 or any(not 32 <= ord(byte) <= 126 for byte in command):
        raise ValueError('Expected one printable ASCII command.')

    def send():
        uart = _f103_bus('serialPeer')
        for byte in command + '\r':
            uart.WriteChar(ord(byte))
        _f103_run(duration)

    _f103_exchange({'command': command}, send)


def mc_v5300_f103_sample(value):
    _f103_bus('adcWire').Sample = int(value)


def mc_v5300_f103_link(state):
    peer = _f103_bus('serialPeer')
    if state == 'detached':
        peer.Detach()
    elif state == 'attached':
        peer.Attach()
    else:
        raise ValueError('Expected attached or detached.')
    _f103_run('0.15')


def mc_v5300_f103_state(label='live'):
    lcd = _f103_bus('lcdWire')
    raw = ''.join(chr(value) for value in lcd.GetFrame())
    print('V5300 F103 LCD ' + json.dumps({
        'label': label, 'width': 128, 'height': 64, 'packing': 'vertical-pages-lsb',
        'data_base64': base64.b64encode(raw), 'frame_sha256': hashlib.sha256(raw).hexdigest(),
        'pixels_on': sum(bin(ord(value)).count('1') for value in raw),
        'display_enabled': bool(lcd.DisplayEnabled), 'bus_data_bytes': int(lcd.DataBytes),
        'adc_samples_read': int(_f103_bus('adcWire').ReadDoubleWord(4)),
    }, sort_keys=True))
