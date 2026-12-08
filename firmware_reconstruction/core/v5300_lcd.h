#ifndef V5300_LCD_H
#define V5300_LCD_H

#include <stdint.h>

enum {
    V5300_LCD_WIDTH = 128,
    V5300_LCD_HEIGHT = 64,
    V5300_LCD_BYTES = V5300_LCD_WIDTH * V5300_LCD_HEIGHT / 8
};

typedef void (*V5300LcdWrite)(void *context, int is_data, uint8_t value);

void v5300_lcd_flush(const uint8_t frame[V5300_LCD_BYTES], V5300LcdWrite write_byte, void *context);

#endif
