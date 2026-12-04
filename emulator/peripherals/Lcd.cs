using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.V5300
{
    // Monochrome page-addressed controller as driven by the original V5300 LCD code.
    public sealed class Lcd : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public bool DisplayEnabled { get; private set; }
        public ulong DataBytes { get; private set; }
        public long Size { get { return 8; } }

        public uint ReadDoubleWord(long offset)
        {
            return offset == 0 ? (uint)DataBytes : (DisplayEnabled ? 1u : 0u);
        }

        public void WriteDoubleWord(long offset, uint value) { }

        public void Reset()
        {
            Array.Clear(ram, 0, ram.Length);
            DataBytes = 0;
            ResetController();
        }

        public void OnGPIO(int pin, bool value)
        {
            switch(pin)
            {
                case 0: data = value; break;
                case 1:
                    if(!clock && value && !chipSelect && resetReleased) ClockBit();
                    clock = value;
                    break;
                case 2: dataMode = value; break;
                case 3:
                    resetReleased = value;
                    if(!value) ResetController();
                    break;
                case 4:
                    chipSelect = value;
                    if(value) bitCount = shift = 0;
                    break;
            }
        }

        public byte[] GetFrame()
        {
            var frame = new byte[128 * 8];
            if(!DisplayEnabled) return frame;
            for(var p = 0; p < 8; p++)
            {
                for(var x = 0; x < 128; x++)
                {
                    var value = allPixels ? 0xff : ram[p * Columns + x];
                    frame[p * 128 + x] = (byte)(inverted ? value ^ 0xff : value);
                }
            }
            return frame;
        }

        private void ResetController()
        {
            page = column = bitCount = shift = 0;
            DisplayEnabled = inverted = allPixels = argument = false;
        }

        private void ClockBit()
        {
            shift = (shift << 1) | (data ? 1 : 0);
            if(++bitCount != 8) return;
            if(dataMode)
            {
                if(page < 8 && column < Columns) ram[page * Columns + column] = (byte)shift;
                if(column < Columns) column++;
                DataBytes++;
            }
            else
            {
                Command(shift);
            }
            bitCount = shift = 0;
        }

        private void Command(int value)
        {
            if(argument)
            {
                argument = false;
                return;
            }
            if((value & 0xf0) == 0x00) column = (column & 0xf0) | (value & 0xf);
            else if((value & 0xf0) == 0x10) column = (column & 0xf) | ((value & 0xf) << 4);
            else if((value & 0xf0) == 0xb0) page = value & 0xf;
            else if(value == 0xae || value == 0xaf) DisplayEnabled = (value & 1) != 0;
            else if(value == 0xa6 || value == 0xa7) inverted = (value & 1) != 0;
            else if(value == 0xa4 || value == 0xa5) allPixels = (value & 1) != 0;
            else if(value == 0x81 || value == 0xf8) argument = true;
            else if(value == 0xe2) ResetController();
        }

        private const int Columns = 132;
        private readonly byte[] ram = new byte[Columns * 8];
        private bool data, clock, dataMode, resetReleased, chipSelect, inverted, allPixels, argument;
        private int page, column, bitCount, shift;
    }
}
