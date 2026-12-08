#include "pc_transport.h"

void __wrap_pc_protocol_init(void)
{
    pc_transport_init();
}

void __wrap_loop(void)
{
    for (;;) {
        pc_transport_take_link_loss();
        pc_transport_take_overrun();
        uint8_t byte;
        if (pc_transport_read(&byte)) pc_transport_write((const char *)&byte, 1);
        pc_transport_flush();
    }
}
