using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.V5300
{
    // Digital conversion fixture for the 16-bit ADC interface in multiplexor.c.
    public sealed class F103Adc : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public F103Adc(IGPIOReceiver gpio)
        {
            this.gpio = gpio;
        }

        public long Size { get { return 8; } }
        public uint Sample
        {
            get { return sample; }
            set
            {
                if(value > 65535) throw new ArgumentOutOfRangeException("value");
                sample = value;
            }
        }

        public void Reset()
        {
            conversions = 0;
            selected = clock = converting = false;
        }

        public void OnGPIO(int pin, bool value)
        {
            if(pin == 0)
            {
                selected = !value;
                if(selected)
                {
                    remaining = 16;
                    latched = Sample;
                }
            }
            else if(pin == 1)
            {
                converting = value;
            }
            else
            {
                if(!clock && value && selected && converting && remaining != 0)
                {
                    remaining--;
                    gpio.OnGPIO(11, (latched & (1u << remaining)) != 0);
                    if(remaining == 0) conversions++;
                }
                clock = value;
            }
        }

        public uint ReadDoubleWord(long offset) { return offset == 0 ? Sample : conversions; }
        public void WriteDoubleWord(long offset, uint value) { }

        private readonly IGPIOReceiver gpio;
        private bool selected, clock, converting;
        private uint sample = 16000, latched, conversions;
        private int remaining;
    }

    // 25AA1024 read/write transactions used by eeprom.c, with 256-byte write pages.
    public sealed class F103Eeprom : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public F103Eeprom(IGPIOReceiver gpio)
        {
            this.gpio = gpio;
            for(var i = 0; i < bytes.Length; i++) bytes[i] = 0xff;
        }

        public long Size { get { return 8; } }

        public void Reset()
        {
            selected = clock = enabled = false;
            Begin();
        }

        public void OnGPIO(int pin, bool value)
        {
            if(pin == 0)
            {
                if(value && selected)
                {
                    if(command == 6) enabled = true;
                    else if(command == 4 || command == 2) enabled = false;
                }
                selected = !value;
                if(selected) Begin();
                return;
            }
            if(pin == 2)
            {
                input = value;
                return;
            }
            if(!clock && value && selected) ClockBit();
            clock = value;
        }

        public uint ReadDoubleWord(long offset) { return offset == 0 ? writes : reads; }
        public void WriteDoubleWord(long offset, uint value) { }

        private void Begin()
        {
            bit = shift = stage = command = address = 0;
        }

        private void ClockBit()
        {
            if(stage != 0 && (command == 5 || (command == 3 && stage == 4)))
            {
                var output = command == 5 ? (enabled ? 2 : 0) : bytes[address];
                gpio.OnGPIO(5, (output & (0x80 >> bit)) != 0);
                if(++bit == 8)
                {
                    bit = 0;
                    if(command == 3)
                    {
                        reads++;
                        address = (address + 1) & Mask;
                    }
                }
                return;
            }

            shift = (shift << 1) | (input ? 1 : 0);
            if(++bit != 8) return;
            if(stage == 0)
            {
                command = shift;
                stage = 1;
            }
            else if((command == 2 || command == 3) && stage < 4)
            {
                address = ((address << 8) | shift) & Mask;
                stage++;
            }
            else if(command == 2 && enabled)
            {
                bytes[address] = (byte)shift;
                writes++;
                address = (address & ~0xff) | ((address + 1) & 0xff);
            }
            bit = shift = 0;
        }

        private const int Mask = 0x1ffff;
        private readonly IGPIOReceiver gpio;
        private readonly byte[] bytes = new byte[Mask + 1];
        private bool selected, clock, input, enabled;
        private int bit, shift, stage, command, address;
        private uint writes, reads;
    }

    // Renode fixture at the CDC byte-stream and link-event boundary.
    public sealed class F103CdcPeer : IDoubleWordPeripheral, IKnownSize
    {
        public event Action<byte> CharReceived;
        public long Size { get { return 16; } }

        public void Reset()
        {
            incoming.Clear();
            linkLost = false;
            attached = true;
        }

        public void Attach() { attached = true; }

        public void Detach()
        {
            incoming.Clear();
            attached = false;
            linkLost = true;
        }

        public void WriteChar(byte value)
        {
            if(attached) incoming.Enqueue(value);
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == 0) return (uint)incoming.Count;
            if(offset == 4 && incoming.Count != 0) return incoming.Dequeue();
            if(offset == 12 && linkLost)
            {
                linkLost = false;
                return 1;
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset != 8 || !attached) return;
            var receive = CharReceived;
            if(receive != null) receive((byte)value);
        }

        private readonly Queue<byte> incoming = new Queue<byte>();
        private bool attached = true, linkLost;
    }
}
