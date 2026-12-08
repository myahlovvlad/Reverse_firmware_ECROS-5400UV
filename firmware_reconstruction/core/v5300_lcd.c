#include "v5300_lcd.h"

/* Byte order observed at V5300 address 0x08004A94. The caller implements the bus. */
void v5300_lcd_flush(const uint8_t frame[V5300_LCD_BYTES], V5300LcdWrite write_byte, void *context)
{
    for (unsigned page = 0; page < V5300_LCD_HEIGHT / 8; page++) {
        write_byte(context, 0, (uint8_t)(0xB0 + page));
        write_byte(context, 0, 0x10);
        write_byte(context, 0, 0x00);
        for (unsigned column = 0; column < V5300_LCD_WIDTH; column++) {
            write_byte(context, 1, frame[page * V5300_LCD_WIDTH + column]);
        }
    }
}
