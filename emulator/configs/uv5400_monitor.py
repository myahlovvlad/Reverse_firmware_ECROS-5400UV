import base64
import hashlib
import json
from System.IO import File


# MENU currently uses the same proven return contact as ESC. The independent
# hardware MENU contact is not identified in the supplied wiring material.
KEY_CODES = {"enter": 1, "esc": 2, "menu": 2, "down": 14, "up": 20}
SPI_FLASH_BASE = 0x61000000
SPI_FLASH_SIZE = 0x800000


def mc_uv5400_load_flash(path):
    data = File.ReadAllBytes(path)
    if len(data) != SPI_FLASH_SIZE:
        raise ValueError("Unexpected SPI flash size.")
    monitor.Machine["sysbus"].WriteBytes(data, SPI_FLASH_BASE, True)
    print("UV5400_SPI_FLASH_LOADED")


def mc_uv5400_dump_flash(path):
    data = monitor.Machine["sysbus"].ReadBytes(SPI_FLASH_BASE, SPI_FLASH_SIZE, True)
    File.WriteAllBytes(path, data)
    print("UV5400_SPI_FLASH_DUMPED")


def mc_uv5400_key(key):
    if key not in KEY_CODES:
        raise ValueError("Expected one of: " + ", ".join(sorted(KEY_CODES)))
    mc_uv5400_key_code(KEY_CODES[key])


def mc_uv5400_key_code(code):
    code = int(code)
    if not 0 <= code < 24 or code == 8:
        raise ValueError("Expected a populated key position in the original 4x6 matrix.")
    keypad = monitor.Machine["sysbus.keypad"]
    row, column = divmod(code, 6)
    keypad.Press(row, column)
    try:
        monitor.Parse('emulation RunFor "0.3"')
    finally:
        keypad.Release()
    monitor.Parse('emulation RunFor "0.8"')


def mc_uv5400_finish_wavelengths():
    bus = monitor.Machine["sysbus"]
    if bus.ReadByte(0x2000AA78) != 13:
        raise ValueError("Close the wavelength field before confirming the list.")
    mc_uv5400_key("esc")
    mc_uv5400_key("esc")


def mc_uv5400_frame(label="live"):
    lcd = monitor.Machine["sysbus.lcd"]
    bus = monitor.Machine["sysbus"]
    ui = bus.ReadBytes(0x2000AA78, 13)
    raw = "".join(chr(value) for value in lcd.GetFrame())
    print("UV5400_FRAME " + json.dumps({
        "label": label,
        "width": 128,
        "height": 64,
        "packing": "vertical-pages-lsb",
        "display_enabled": bool(lcd.DisplayEnabled),
        "bus_data_bytes": int(lcd.DataBytes),
        "pixels_on": sum(bin(ord(byte)).count("1") for byte in raw),
        "frame_sha256": hashlib.sha256(raw).hexdigest(),
        "data_base64": base64.b64encode(raw),
        "screen": int(ui[0]),
        "selection": int(ui[8]),
        "diagnostic_step": int(ui[11]),
        "adc_transfers": int(bus.ReadDoubleWord(0x60000010)),
        "firmware_tick_ms": int(bus.ReadDoubleWord(0x2000AA74)),
        "warmup_started_ms": int(bus.ReadDoubleWord(0x2000AC8C)),
    }, sort_keys=True))
