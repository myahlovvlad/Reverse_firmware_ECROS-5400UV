using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.Timers;

namespace Antmicro.Renode.Peripherals.V5300
{
    // RM0360 upcounter/update-event subset used by V5300 TIM3 and TIM6.
    public sealed class UpdateTimer : IDoubleWordPeripheral, IKnownSize
    {
        public UpdateTimer(IMachine machine, long frequency)
        {
            IRQ = new GPIO();
            timer = new LimitTimer(machine.ClockSource, frequency, this, "upcounter",
                limit: 65536, eventEnabled: true);
            timer.LimitReached += () => Update(false);
            Reset();
        }

        public GPIO IRQ { get; private set; }
        public long Size { get { return 0x400; } }

        public void Reset()
        {
            timer.Reset();
            control = interruptEnable = status = prescaler = 0;
            reload = 0xffff;
            System.Array.Clear(other, 0, other.Length);
            IRQ.Unset();
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0x00: return control;
                case 0x0c: return interruptEnable;
                case 0x10: return status;
                case 0x14: return 0;
                case 0x24: return (uint)timer.Value & 0xffff;
                case 0x28: return prescaler;
                case 0x2c: return reload;
                default: return offset < 0x50 ? other[offset / 4] : 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0x00:
                    control = value;
                    if((control & Preload) == 0) timer.Limit = reload + 1;
                    timer.Enabled = (control & Enable) != 0;
                    break;
                case 0x0c: interruptEnable = value; break;
                case 0x10: status &= value; break;
                case 0x14:
                    if((value & UpdateBit) != 0)
                    {
                        Update(true);
                        timer.Value = 0;
                    }
                    break;
                case 0x24: timer.Value = value & 0xffff; break;
                case 0x28: prescaler = value & 0xffff; break;
                case 0x2c:
                    reload = value & 0xffff;
                    if((control & Preload) == 0) timer.Limit = reload + 1;
                    break;
                default:
                    if(offset < 0x50) other[offset / 4] = value;
                    break;
            }
            UpdateIrq();
        }

        private void Update(bool forced)
        {
            if((control & DisableUpdate) != 0) return;
            timer.Divider = (int)prescaler + 1;
            timer.Limit = reload + 1;
            if(!forced || (control & OnlyOverflow) == 0) status |= UpdateBit;
            UpdateIrq();
        }

        private void UpdateIrq()
        {
            IRQ.Set((status & interruptEnable & UpdateBit) != 0);
        }

        private const uint Enable = 1, DisableUpdate = 2, OnlyOverflow = 4, Preload = 0x80;
        private const uint UpdateBit = 1;
        private readonly LimitTimer timer;
        private readonly uint[] other = new uint[0x50 / 4];
        private uint control, interruptEnable, status, prescaler, reload;
    }
}
