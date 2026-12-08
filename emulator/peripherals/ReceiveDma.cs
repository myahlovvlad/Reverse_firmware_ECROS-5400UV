using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.V5300
{
    // STM32 DMA1 channel 3. Byte peripheral-to-memory requests only.
    public sealed class ReceiveDma : IDoubleWordPeripheral, IKnownSize
    {
        public ReceiveDma(IMachine machine)
        {
            bus = machine.SystemBus;
            IRQ = new GPIO();
        }

        public GPIO IRQ { get; private set; }
        public long Size { get { return 0x400; } }
        public ulong TransferredBytes { get; private set; }
        public ulong HalfTransfers { get; private set; }

        public void Reset()
        {
            control = remaining = initialCount = peripheralAddress = memoryAddress = flags = 0;
            TransferredBytes = HalfTransfers = 0;
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return flags == 0 ? 0u : flags | Global;
                case 0x30: return control;
                case 0x34: return remaining;
                case 0x38: return peripheralAddress;
                case 0x3c: return memoryAddress;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x04:
                    flags = (value & Global) != 0 ? 0 : flags & ~value;
                    break;
                case 0x30:
                    if((control & Enable) == 0 && (value & Enable) != 0)
                    {
                        initialCount = remaining;
                    }
                    control = value & 0x7fff;
                    break;
                case 0x34:
                    if((control & Enable) == 0) remaining = value & 0xffff;
                    break;
                case 0x38:
                    if((control & Enable) == 0) peripheralAddress = value;
                    break;
                case 0x3c:
                    if((control & Enable) == 0) memoryAddress = value;
                    break;
            }
            UpdateIrq();
        }

        public bool Receive(uint source, byte value)
        {
            if((control & Enable) == 0 || peripheralAddress != source || remaining == 0)
            {
                return false;
            }
            if((control & Unsupported) != 0)
            {
                flags |= Error;
                control &= ~Enable;
                UpdateIrq();
                return false;
            }

            var destination = (ulong)memoryAddress;
            if((control & MemoryIncrement) != 0) destination += initialCount - remaining;
            bus.WriteByte(destination, value);
            TransferredBytes++;
            remaining--;
            if(remaining != 0 && remaining == initialCount / 2)
            {
                flags |= Half;
                HalfTransfers++;
            }
            if(remaining == 0)
            {
                flags |= Complete;
                if((control & Circular) != 0) remaining = initialCount;
            }
            UpdateIrq();
            return true;
        }

        private void UpdateIrq()
        {
            IRQ.Set((flags & (control << 8)) != 0);
        }

        private const uint Enable = 1, Circular = 1 << 5, MemoryIncrement = 1 << 7;
        private const uint Unsupported = (1 << 4) | (1 << 6) | (15 << 8) | (1 << 14);
        private const uint Global = 1 << 8, Complete = 1 << 9, Half = 1 << 10, Error = 1 << 11;
        private readonly IBusController bus;
        private uint control, remaining, initialCount, peripheralAddress, memoryAddress, flags;
    }
}
