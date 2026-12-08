# Renode Monitor uses IronPython 2.7. These commands operate on the emulated board.
from Antmicro import Renode


def _v5300_bus():
    bus = monitor.Machine['sysbus']
    if bus.ReadDoubleWord(0x08000004) != 0x080051C9:
        raise ValueError('The selected machine does not have the expected V5300 reset vector.')
    return bus


def mc_v5300_cli(command):
    if not 1 <= len(command) <= 31 or any(ord(char) < 32 or ord(char) > 126 for char in command):
        raise ValueError('Use one command of 1 to 31 printable ASCII characters.')

    monitor.Parse('pause')
    bus = _v5300_bus()
    uart = clr.Convert(monitor.Machine['sysbus.usart1'], Renode.Peripherals.UART.IUART)
    reply = []

    def collect(value):
        reply.append(chr(value))

    uart.CharReceived += collect
    try:
        line = command + '\x00'
        # Stage a completed receive line after the USART/DMA stage. The original code handles it.
        for offset, char in enumerate(line):
            bus.WriteByte(0x2000019A + offset, ord(char))
        bus.WriteByte(0x200001BA, len(line))
        bus.WriteWord(0x20000164, 0x0101)
        monitor.Parse('emulation RunFor "0.25"')
    finally:
        uart.CharReceived -= collect

    print('V5300 USART1 [%s]: %r' % (command, ''.join(reply)))


def mc_v5300_lcd(filename=None):
    monitor.Parse('pause')
    frame = _v5300_bus().ReadBytes(0x2000048F, 1024)
    pixels = sum(bin(value).count('1') for value in frame)
    print('V5300 LCD: 128x64, %d active pixels' % pixels)
    if filename is not None:
        stream = System.IO.FileStream(filename, System.IO.FileMode.CreateNew, System.IO.FileAccess.Write)
        try:
            stream.Write(frame, 0, len(frame))
        finally:
            stream.Close()
