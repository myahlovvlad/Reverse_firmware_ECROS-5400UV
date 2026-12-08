#ifndef V5300_PATCH_CURVE_H
#define V5300_PATCH_CURVE_H

#include <stdbool.h>
#include <stdint.h>

uint32_t suspend_interrupts(void);
void restore_interrupts(uint32_t state);
bool try_curve_command(void);
void clear_pending_curve(void);

#endif
