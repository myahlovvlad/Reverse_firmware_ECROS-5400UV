using System;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Uv5400
{
    public sealed class Keypad : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public Keypad(IGPIOReceiver gpioB, IGPIOReceiver gpioE)
        {
            this.gpioB = gpioB;
            this.gpioE = gpioE;
            pressedRow = pressedColumn = -1;
        }

        public long Size => 4;

        public void Press(int row, int column)
        {
            if(row < 0 || row > 3 || column < 0 || column > 7)
            {
                throw new ArgumentOutOfRangeException(nameof(row), "Expected Y0-Y3 and X0-X7.");
            }
            Release();
            pressedRow = row;
            pressedColumn = column;
            UpdatePressedColumn();
        }

        public void Release()
        {
            if(pressedColumn >= 0)
            {
                DriveColumn(pressedColumn, true);
            }
            pressedRow = pressedColumn = -1;
        }

        public void Reset()
        {
            pressedRow = pressedColumn = -1;
            highRows = 0xf;
            for(var column = 0; column < 8; column++)
            {
                DriveColumn(column, true);
            }
        }

        public void OnGPIO(int pin, bool value)
        {
            if(pin >= 0 && pin < 4)
            {
                if(value)
                {
                    highRows |= 1 << pin;
                }
                else
                {
                    highRows &= ~(1 << pin);
                }
                if(pin == pressedRow)
                {
                    UpdatePressedColumn();
                }
            }
        }

        public uint ReadDoubleWord(long offset) => 0;
        public void WriteDoubleWord(long offset, uint value) { }

        private void UpdatePressedColumn()
        {
            DriveColumn(pressedColumn, (highRows & (1 << pressedRow)) != 0);
        }

        private void DriveColumn(int column, bool high)
        {
            if(column < 4)
            {
                gpioE.OnGPIO(3 - column, high);
            }
            else
            {
                gpioB.OnGPIO(13 - column, high);
            }
        }

        private readonly IGPIOReceiver gpioB;
        private readonly IGPIOReceiver gpioE;
        private int highRows;
        private int pressedRow;
        private int pressedColumn;
    }
}
