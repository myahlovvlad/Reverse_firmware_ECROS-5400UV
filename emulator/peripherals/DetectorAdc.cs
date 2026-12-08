using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.V5300
{
    // AD7705 digital interface for clock/setup writes and channel data reads.
    public sealed class DetectorAdc : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public DetectorAdc(IMachine machine, IGPIOReceiver gpioPortA, IGPIOReceiver gpioPortB)
        {
            this.machine = machine;
            this.gpioPortA = gpioPortA;
            this.gpioPortB = gpioPortB;
        }

        public ulong ConversionsRead { get; private set; }
        public int LastSample { get; private set; }
        public long Size { get { return 8; } }

        public uint ReadDoubleWord(long offset)
        {
            return offset == 0 ? (uint)ConversionsRead : (uint)LastSample;
        }

        public void WriteDoubleWord(long offset, uint value) { }

        public void SetSample(int value)
        {
            if(value < 0 || value > 65535) throw new ArgumentOutOfRangeException("value");
            sample = value;
        }

        public void Reset()
        {
            resetReleased = chipSelect = true;
            ResetInterface();
            sample = 16000;
            ConversionsRead = 0;
            LastSample = 0;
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
                case 2: chipSelect = value; break;
                case 3:
                    resetReleased = value;
                    if(value) NextConversion();
                    else ResetInterface();
                    break;
            }
        }

        private void ResetInterface()
        {
            generation++;
            bits = shift = clockRegister = 0;
            pendingRegister = -1;
            DriveReady(false);
            gpioPortB.OnGPIO(0, false);
        }

        private void ClockBit()
        {
            if(pendingRegister == DataRegister)
            {
                gpioPortB.OnGPIO(0, (latched & (0x8000 >> bits)) != 0);
                if(++bits == 16)
                {
                    LastSample = latched;
                    ConversionsRead++;
                    ResetTransaction();
                    NextConversion();
                }
                return;
            }

            shift = (shift << 1) | (data ? 1 : 0);
            if(++bits != 8) return;
            var value = shift;
            bits = shift = 0;
            if(pendingRegister >= 0)
            {
                if(pendingRegister == 2) clockRegister = value;
                if(pendingRegister == 1) NextConversion();
                ResetTransaction();
            }
            else if((value & 0x80) == 0)
            {
                var register = (value >> 4) & 7;
                if((value & 8) != 0 && register == DataRegister)
                {
                    pendingRegister = DataRegister;
                    latched = sample;
                }
                else if((value & 8) == 0 && (register == 1 || register == 2))
                {
                    pendingRegister = register;
                }
            }
        }

        private void ResetTransaction()
        {
            pendingRegister = -1;
            bits = shift = 0;
        }

        private void NextConversion()
        {
            var epoch = ++generation;
            var rate = (clockRegister & 4) != 0 ? 50u : 20u;
            DriveReady(false);
            machine.ScheduleAction(TimeInterval.FromMicroseconds(1000000 / rate), _ =>
            {
                if(epoch == generation && resetReleased) DriveReady(true);
            });
        }

        private void DriveReady(bool ready)
        {
            gpioPortA.OnGPIO(7, !ready);
        }

        private const int DataRegister = 3;
        private readonly IMachine machine;
        private readonly IGPIOReceiver gpioPortA, gpioPortB;
        private bool data, clock, chipSelect, resetReleased;
        private int sample = 16000, latched, pendingRegister = -1, bits, shift, clockRegister;
        private uint generation;
    }
}
