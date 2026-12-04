using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Uv5400
{
    public sealed class Rtc : IDoubleWordPeripheral, IKnownSize
    {
        public Rtc(IMachine machine)
        {
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, 32768, this, "RTC seconds",
                limit: 32768, eventEnabled: true);
            timer.LimitReached += AdvanceSecond;
            Reset();
        }

        public long Size => 0x400;
        public GPIO IRQ { get; private set; }

        public void Reset()
        {
            timer.Reset();
            timer.Limit = 32768;
            timer.Enabled = true;
            prescaler = 32767;
            alarm = uint.MaxValue;
            control = flags = counter = 0;
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return control;
                case 0x04: return flags | 0x28;
                case 0x08: return prescaler >> 16;
                case 0x0c: return prescaler & 0xffff;
                case 0x10: return (uint)timer.Value >> 16;
                case 0x14: return (uint)timer.Value & 0xffff;
                case 0x18: return counter >> 16;
                case 0x1c: return counter & 0xffff;
                case 0x20: return alarm >> 16;
                case 0x24: return alarm & 0xffff;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x00: control = value & 7; break;
                case 0x04:
                    flags = (flags & value & 7) | (value & 0x10);
                    timer.Enabled = (flags & 0x10) == 0;
                    break;
                case 0x08: prescaler = (prescaler & 0xffff) | ((value & 0xf) << 16); break;
                case 0x0c:
                    prescaler = SetLow(prescaler, value);
                    timer.Limit = prescaler + 1;
                    break;
                case 0x18: counter = SetHigh(counter, value); break;
                case 0x1c: counter = SetLow(counter, value); break;
                case 0x20: alarm = SetHigh(alarm, value); break;
                case 0x24: alarm = SetLow(alarm, value); break;
            }
            UpdateIrq();
        }

        private void AdvanceSecond()
        {
            counter++;
            flags |= 1;
            if(counter == alarm) flags |= 2;
            if(counter == 0) flags |= 4;
            UpdateIrq();
        }

        private void UpdateIrq()
        {
            IRQ.Set((flags & control & 7) != 0);
        }

        private static uint SetHigh(uint previous, uint value)
        {
            return (previous & 0xffff) | (value << 16);
        }

        private static uint SetLow(uint previous, uint value)
        {
            return (previous & 0xffff0000) | (value & 0xffff);
        }

        private readonly LimitTimer timer;
        private uint counter;
        private uint prescaler;
        private uint alarm;
        private uint control;
        private uint flags;
    }
}
