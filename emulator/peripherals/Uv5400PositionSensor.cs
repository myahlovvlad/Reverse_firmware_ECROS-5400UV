using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Uv5400
{
    // Startup fixture. Drive the optocoupler from commanded position in steps.
    public sealed class PositionSensor : IGPIOReceiver, IDoubleWordPeripheral, IKnownSize
    {
        public PositionSensor(IGPIOReceiver inputPort, int inputPin, bool highAtHome,
            int initialPosition = 24)
        {
            this.inputPort = inputPort;
            this.inputPin = inputPin;
            this.highAtHome = highAtHome;
            this.initialPosition = initialPosition;
        }

        public long Size => 4;
        public int Position { get; private set; }

        public void Reset()
        {
            Position = initialPosition;
            directionAway = clock = false;
            UpdateOptocoupler();
        }

        public void OnGPIO(int pin, bool value)
        {
            if(pin == 1)
            {
                directionAway = value;
            }
            else if(pin == 0)
            {
                if(clock && !value)
                {
                    Position += directionAway ? 1 : -1;
                    UpdateOptocoupler();
                }
                clock = value;
            }
        }

        public uint ReadDoubleWord(long offset) => unchecked((uint)Position);
        public void WriteDoubleWord(long offset, uint value) { }

        private void UpdateOptocoupler()
        {
            inputPort.OnGPIO(inputPin, (Position <= 0) == highAtHome);
        }

        private readonly IGPIOReceiver inputPort;
        private readonly int inputPin;
        private readonly bool highAtHome;
        private readonly int initialPosition;
        private bool directionAway;
        private bool clock;
    }
}
