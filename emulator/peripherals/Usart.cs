using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.V5300
{
    // USART1 register subset used by the V5300 HAL, backed by an IUART byte endpoint.
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public sealed class Usart : IUART, IDoubleWordPeripheral, IKnownSize
    {
        public Usart(IMachine machine, ReceiveDma dma)
        {
            this.machine = machine;
            this.dma = dma;
            IRQ = new GPIO();
            Reset();
        }

        public event Action<byte> CharReceived;
        public GPIO IRQ { get; private set; }
        public long Size { get { return 0x400; } }
        public uint BaudRate { get { return 48000000 / Math.Max(1u, baudDivisor); } }
        public Bits StopBits { get { return Bits.One; } }
        public Parity ParityBit { get { return Parity.None; } }
        public ulong IdleEvents { get; private set; }

        public void Reset()
        {
            lock(input)
            {
                generation++;
                input.Clear();
                rxScheduled = false;
            }
            control1 = control2 = control3 = baudDivisor = 0;
            flags = TxEmpty | TxComplete;
            rxData = 0;
            IdleEvents = 0;
            IRQ.Unset();
        }

        public void WriteChar(byte value)
        {
            lock(input)
            {
                input.Enqueue(value);
                if(rxScheduled) return;
                rxScheduled = true;
                ScheduleReceive(generation);
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0: return control1;
                case 4: return control2;
                case 8: return control3;
                case 0x0c: return baudDivisor;
                case 0x1c:
                    return flags | (TxEnabled ? 1u << 21 : 0) | (RxEnabled ? 1u << 22 : 0);
                case 0x24:
                    flags &= ~RxNotEmpty;
                    UpdateIrq();
                    return rxData;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0: control1 = value; break;
                case 4: control2 = value; break;
                case 8: control3 = value; break;
                case 0x0c: baudDivisor = value & 0xffff; break;
                case 0x18:
                    if((value & (1 << 3)) != 0) flags &= ~RxNotEmpty;
                    break;
                case 0x20: flags &= ~(value & (Overrun | Idle | TxComplete)); break;
                case 0x28:
                    if(!TxEnabled) break;
                    flags |= TxEmpty | TxComplete;
                    var sink = CharReceived;
                    if(sink != null) sink((byte)value);
                    break;
            }
            UpdateIrq();
        }

        private void ScheduleReceive(uint epoch)
        {
            // 8N1 frames, rounded up to one microsecond; silence for one frame sets IDLE.
            var rate = Math.Max(1u, BaudRate);
            var frame = TimeInterval.FromMicroseconds((10000000ul + rate - 1) / rate);
            machine.ScheduleAction(frame, _ => ReceiveOrIdle(epoch));
        }

        private void ReceiveOrIdle(uint epoch)
        {
            byte value;
            lock(input)
            {
                if(epoch != generation) return;
                if(input.Count == 0)
                {
                    rxScheduled = false;
                    if(RxEnabled)
                    {
                        flags |= Idle;
                        IdleEvents++;
                        UpdateIrq();
                    }
                    return;
                }
                value = input.Dequeue();
                ScheduleReceive(epoch);
            }

            if(!RxEnabled) return;
            if((flags & RxNotEmpty) != 0)
            {
                flags |= Overrun;
            }
            else
            {
                rxData = value;
                flags |= RxNotEmpty;
                if((control3 & (1 << 6)) != 0 && dma.Receive(0x40013824, value))
                {
                    flags &= ~RxNotEmpty;
                }
            }
            UpdateIrq();
        }

        private void UpdateIrq()
        {
            var pending = (flags & control1 & (Idle | RxNotEmpty | TxComplete | TxEmpty)) != 0
                || ((flags & Overrun) != 0 && ((control3 & 1) != 0 || (control1 & RxNotEmpty) != 0));
            IRQ.Set((control1 & 1) != 0 && pending);
        }

        private bool RxEnabled { get { return (control1 & 5) == 5; } }
        private bool TxEnabled { get { return (control1 & 9) == 9; } }
        private const uint Overrun = 1 << 3, Idle = 1 << 4, RxNotEmpty = 1 << 5;
        private const uint TxComplete = 1 << 6, TxEmpty = 1 << 7;
        private readonly IMachine machine;
        private readonly ReceiveDma dma;
        private readonly Queue<byte> input = new Queue<byte>();
        private uint control1, control2, control3, baudDivisor, flags, generation;
        private byte rxData;
        private bool rxScheduled;
    }
}
