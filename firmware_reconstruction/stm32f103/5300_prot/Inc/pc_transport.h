#ifndef PC_TRANSPORT_H
#define PC_TRANSPORT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

void pc_transport_init(void);
void pc_transport_write(const char *bytes, size_t count);
void pc_transport_flush(void);
bool pc_transport_read(uint8_t *byte);
bool pc_transport_take_overrun(void);
bool pc_transport_take_link_loss(void);

/* Called from USB interrupt context. */
void pc_transport_receive(const uint8_t *data, size_t length);
void pc_transport_link_lost(void);

#endif
