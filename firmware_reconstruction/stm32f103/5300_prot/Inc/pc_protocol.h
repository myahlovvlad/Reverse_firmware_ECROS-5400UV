#ifndef PC_PROTOCOL_H
#define PC_PROTOCOL_H

#include <stdbool.h>

void pc_protocol_init(void);
void pc_protocol_poll(void);
bool pc_protocol_connected(void);
void pc_protocol_print_measurement(bool concentration_mode);
void pc_protocol_reset_dark(void);
void pc_protocol_rezero(void);

#endif
