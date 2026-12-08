using System;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.V5300
{
    // The configuration page is virtual, and survives a reset of this machine.
    public sealed class ConfigPage : IBytePeripheral, IWordPeripheral, IDoubleWordPeripheral, IKnownSize
    {
        public ConfigPage()
        {
            Erase();
        }

        public long Size { get { return Length; } }
        public ConfigFlash Controller { private get; set; }

        public void Reset() { }

        public byte ReadByte(long offset) { return bytes[offset]; }
        public ushort ReadWord(long offset) { return (ushort)(bytes[offset] | (bytes[offset + 1] << 8)); }
        public uint ReadDoubleWord(long offset)
        {
            return (uint)ReadWord(offset) | ((uint)ReadWord(offset + 2) << 16);
        }

        public void WriteByte(long offset, byte value) { }
        public void WriteDoubleWord(long offset, uint value) { }

        public void WriteWord(long offset, ushort value)
        {
            var old = ReadWord(offset);
            if(Controller == null || !Controller.Program((offset & 1) == 0 && (old & value) == value)) return;
            bytes[offset] = (byte)value;
            bytes[offset + 1] = (byte)(value >> 8);
        }

        internal void Erase()
        {
            for(var index = 0; index < Length; index++) bytes[index] = 0xff;
        }

        private const int Length = 1024;
        private readonly byte[] bytes = new byte[Length];
    }

    // RM0360 FLASH register subset used for initialization and the last page.
    public sealed class ConfigFlash : IDoubleWordPeripheral, IKnownSize
    {
        public ConfigFlash(ConfigPage page)
        {
            this.page = page;
            page.Controller = this;
            Reset();
        }

        public long Size { get { return 0x400; } }
        public ulong ProgrammedWords { get; private set; }
        public ulong PageErases { get; private set; }

        public void Reset()
        {
            acr = status = address = 0;
            control = Lock;
            firstKey = false;
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return acr | ((acr & 0x10) << 1);
                case 0x0c: return status;
                case 0x10: return control;
                case 0x14: return address;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x00: acr = value & 0x11; break;
                case 0x04:
                    if((control & Lock) != 0 && firstKey && value == 0xcdef89ab) control &= ~Lock;
                    firstKey = value == 0x45670123;
                    break;
                case 0x0c: status &= ~(value & (Complete | ProgramError | ProtectionError)); break;
                case 0x10:
                    if((control & Lock) != 0) break;
                    control = value & ~Start;
                    if((value & (Start | PageErase | Lock)) == (Start | PageErase))
                    {
                        if(address >= 0x0800fc00 && address < 0x08010000)
                        {
                            page.Erase();
                            PageErases++;
                            status |= Complete;
                        }
                        else status |= ProtectionError;
                    }
                    break;
                case 0x14:
                    if((control & Lock) == 0) address = value;
                    break;
            }
        }

        internal bool Program(bool valid)
        {
            if((control & (Lock | ProgramEnable)) != ProgramEnable)
            {
                status |= ProtectionError;
                return false;
            }
            if(!valid)
            {
                status |= ProgramError;
                return false;
            }
            ProgrammedWords++;
            status |= Complete;
            return true;
        }

        private const uint ProgramEnable = 1, PageErase = 2, Start = 0x40, Lock = 0x80;
        private const uint ProgramError = 4, ProtectionError = 0x10, Complete = 0x20;
        private readonly ConfigPage page;
        private uint acr, status, control, address;
        private bool firstKey;
    }
}
