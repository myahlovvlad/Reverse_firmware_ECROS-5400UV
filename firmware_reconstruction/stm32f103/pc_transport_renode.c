#include "pc_transport.h"

// Simulator build only. These registers are the byte stream and link events
// at the CDC transport boundary, not a model of the STM32 USB controller.
#define PEER ((volatile uint32_t *)0x60003000u)

void pc_transport_init(void) {}
void pc_transport_flush(void) {}
bool pc_transport_take_overrun(void) { return false; }
bool pc_transport_take_link_loss(void) { return PEER[3] != 0; }

bool pc_transport_read(uint8_t *byte)
{
    if (!PEER[0]) return false;
    *byte = (uint8_t)PEER[1];
    return true;
}

void pc_transport_write(const char *bytes, size_t count)
{
    for (size_t i = 0; i < count; ++i) PEER[2] = (uint8_t)bytes[i];
}
