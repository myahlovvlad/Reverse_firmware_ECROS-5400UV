using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Uv5400
{
    // The two channels share SCLK and DOUT and select separately.
    public sealed class SerialAdc : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public SerialAdc(IGPIOReceiver gpioE)
        {
            this.gpioE = gpioE;
            SetSamples(16000, 16000);
            Reset();
        }

        public long Size => 4;

        public void SetSamples(int main, int reference)
        {
            if(main < 0 || main > ushort.MaxValue || reference < 0 || reference > ushort.MaxValue)
            {
                throw new ArgumentOutOfRangeException(nameof(main), "ADC samples must fit in 16 bits.");
            }
            samples[0] = main;
            samples[1] = reference;
        }

        public void Reset()
        {
            selected[0] = selected[1] = false;
            clock = false;
            bits = 0;
            transfers = 0;
        }

        public void OnGPIO(int pin, bool value)
        {
            if(pin == 0)
            {
                if(!clock && value)
                {
                    var channel = selected[0] ? 0 : selected[1] ? 1 : -1;
                    if(channel >= 0 && bits < 16)
                    {
                        gpioE.OnGPIO(8, (samples[channel] & (0x8000 >> bits)) != 0);
                        if(++bits == 16)
                        {
                            transfers++;
                        }
                    }
                }
                clock = value;
            }
            else if(pin == 1 || pin == 2)
            {
                selected[pin - 1] = !value;
                bits = 0;
            }
        }

        public uint ReadDoubleWord(long offset) => transfers;
        public void WriteDoubleWord(long offset, uint value) { }

        private readonly IGPIOReceiver gpioE;
        private readonly bool[] selected = new bool[2];
        private readonly int[] samples = new int[2];
        private uint transfers;
        private int bits;
        private bool clock;
    }
}
