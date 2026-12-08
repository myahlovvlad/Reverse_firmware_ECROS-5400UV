using System;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.UART;
using Antmicro.Renode.Peripherals.V5300;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Uv5400
{
    // STM32F1 USART3 with SR/DR-driven idle detection and byte RX DMA.
    [AllowedTranslations(AllowedTranslation.ByteToDoubleWord | AllowedTranslation.WordToDoubleWord)]
    public sealed class Uart : IUART, IDoubleWordPeripheral, IKnownSize
    {
        public Uart(IMachine machine, ReceiveDma dma)
        {
            this.machine = machine;
            this.dma = dma;
            IRQ = new GPIO();
            Reset();
        }

        public event Action<byte> CharReceived;
        public GPIO IRQ { get; }
        public long Size => 0x100;
        public uint BaudRate => 36000000 / Math.Max(1u, divisor);
        public Bits StopBits => Bits.One;
        public Parity ParityBit => Parity.None;

        public void Reset()
        {
            lock(input)
            {
                generation++;
                input.Clear();
                receiving = false;
                statusRead = false;
                sr = TxEmpty | TxComplete;
                dr = divisor = cr1 = cr2 = cr3 = 0;
                IRQ.Unset();
            }
        }

        public void WriteChar(byte value)
        {
            lock(input)
            {
                input.Enqueue(value);
                if(receiving) return;
                receiving = true;
                ScheduleReceive(generation);
            }
        }

        public uint ReadDoubleWord(long offset)
        {
            switch(offset)
            {
                case 0:
                    statusRead = true;
                    return sr;
                case 4:
                    sr &= ~(RxNotEmpty | (statusRead ? Idle | Overrun : 0));
                    statusRead = false;
                    UpdateIrq();
                    return dr;
                case 8: return divisor;
                case 12: return cr1;
                case 16: return cr2;
                case 20: return cr3;
                default: return 0;
            }
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch(offset)
            {
                case 0: sr &= value | ~(TxComplete | RxNotEmpty); break;
                case 4:
                    if((cr1 & (Enabled | Transmit)) == (Enabled | Transmit))
                    {
                        sr |= TxComplete | TxEmpty;
                        CharReceived?.Invoke((byte)value);
                    }
                    break;
                case 8: divisor = value & 0xffff; break;
                case 12: cr1 = value; break;
                case 16: cr2 = value; break;
                case 20: cr3 = value; break;
            }
            UpdateIrq();
        }

        private void ScheduleReceive(uint epoch)
        {
            var rate = Math.Max(1u, BaudRate);
            var frame = TimeInterval.FromMicroseconds((10000000ul + rate - 1) / rate);
            machine.ScheduleAction(frame, _ => ReceiveOrIdle(epoch));
        }

        private void ReceiveOrIdle(uint epoch)
        {
            lock(input)
            {
                if(epoch != generation) return;
                var enabled = (cr1 & (Enabled | Receive)) == (Enabled | Receive);
                if(input.Count == 0)
                {
                    receiving = false;
                    if(enabled) sr |= Idle;
                }
                else
                {
                    var value = input.Dequeue();
                    ScheduleReceive(epoch);
                    if(!enabled) return;
                    if((sr & RxNotEmpty) != 0) sr |= Overrun;
                    else
                    {
                        dr = value;
                        sr |= RxNotEmpty;
                        if((cr3 & (1u << 6)) != 0 && dma.Receive(0x40004804, value))
                        {
                            sr &= ~RxNotEmpty;
                        }
                    }
                }
                UpdateIrq();
            }
        }

        private void UpdateIrq()
        {
            var pending = (sr & cr1 & (Idle | RxNotEmpty | TxComplete | TxEmpty)) != 0
                || ((sr & Overrun) != 0 && ((cr3 & 1) != 0 || (cr1 & RxNotEmpty) != 0));
            IRQ.Set((cr1 & Enabled) != 0 && pending);
        }

        private const uint Enabled = 1 << 13, Transmit = 1 << 3, Receive = 1 << 2;
        private const uint Overrun = 1 << 3, Idle = 1 << 4, RxNotEmpty = 1 << 5;
        private const uint TxComplete = 1 << 6, TxEmpty = 1 << 7;
        private readonly IMachine machine;
        private readonly ReceiveDma dma;
        private readonly Queue<byte> input = new Queue<byte>();
        private uint sr, dr, divisor, cr1, cr2, cr3, generation;
        private bool receiving, statusRead;
    }
}
