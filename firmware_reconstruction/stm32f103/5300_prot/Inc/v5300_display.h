#ifndef V5300_DISPLAY_H
#define V5300_DISPLAY_H

#include <stdbool.h>
#include <stdint.h>

enum {
    V5300_LCD_WIDTH = 128,
    V5300_LCD_HEIGHT = 64,
    V5300_LCD_BYTES = V5300_LCD_WIDTH * V5300_LCD_HEIGHT / 8,
    V5300_VISIBLE_RESULTS = 4,
};

typedef enum {
    V5300_SCREEN_A,
    V5300_SCREEN_T,
    V5300_SCREEN_C,
    V5300_SCREEN_F,
    V5300_SCREEN_PC,
} v5300_screen;

typedef struct {
    v5300_screen screen;
    uint8_t profile;
    uint8_t code;
    uint8_t cursor_row;
    uint8_t cursor_column;
    bool cursor_visible;
    uint16_t wavelength;
    uint16_t path_length;
    uint8_t replicates;
    uint8_t result_count;
    double absorbance;
    double transmittance;
    double concentration;
    double slope;
    double intercept;
    double multiplier;
    double max_absorbance;
    double measured_absorbance[V5300_VISIBLE_RESULTS];
    double measured_concentration[V5300_VISIBLE_RESULTS];
    double mean_concentration;
    double relative_stddev;
} v5300_screen_state;

void v5300_render(uint8_t pixels[V5300_LCD_BYTES], const v5300_screen_state *state);

#endif
