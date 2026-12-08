#include "v5300_display.h"

#include <math.h>
#include <stddef.h>
#include <string.h>

#include "v5300_font_data.h"

enum {
    SMALL_ADVANCE = 6,
    SMALL_ROW_HEIGHT = 13,
    GLYPH_BLANK = 0,
    GLYPH_DECIMAL = 11,
    GLYPH_MINUS = 13,
    GLYPH_PROFILE = 16,
};

static void set_pixel(uint8_t *pixels, unsigned x, unsigned y)
{
    if (x < V5300_LCD_WIDTH && y < V5300_LCD_HEIGHT) {
        pixels[x + y / 8 * V5300_LCD_WIDTH] |= (uint8_t)(1U << (y % 8));
    }
}

static void row_font(uint8_t *pixels, unsigned x, unsigned y, const uint8_t *glyph,
                     unsigned width, unsigned height)
{
    unsigned stride = (width + 7) / 8;
    for (unsigned row = 0; row < height; ++row) {
        for (unsigned col = 0; col < width; ++col) {
            if (glyph[row * stride + col / 8] & (0x80U >> (col % 8))) {
                set_pixel(pixels, x + col, y + row);
            }
        }
    }
}

static void small_row(uint8_t *pixels, unsigned row, const uint8_t glyphs[21])
{
    for (unsigned i = 0; i < 21; ++i) {
        if (glyphs[i]) {
            row_font(pixels, 1 + SMALL_ADVANCE * i, SMALL_ROW_HEIGHT * row,
                     font_small[glyphs[i]], 6, 11);
        }
    }
}

static void horizontal_line(uint8_t *pixels, unsigned start, unsigned y)
{
    for (unsigned x = start; x < V5300_LCD_WIDTH; ++x) {
        set_pixel(pixels, x, y);
    }
}

static void vertical_line(uint8_t *pixels, unsigned x, unsigned start, unsigned end)
{
    for (unsigned y = start; y <= end; ++y) {
        set_pixel(pixels, x, y);
    }
}

static uint32_t rounded_magnitude(double value, uint32_t scale, uint32_t limit)
{
    double magnitude = fabs(value) * scale;
    if (!isfinite(magnitude)) {
        return 0;
    }
    return magnitude >= limit ? limit : (uint32_t)(magnitude + 0.5);
}

static void digits(uint8_t *glyphs, unsigned count, uint32_t value)
{
    for (unsigned i = count; i > 0; --i) {
        glyphs[i - 1] = (uint8_t)(1 + value % 10);
        value /= 10;
    }
}

static void number(uint8_t *glyphs, unsigned integers, unsigned decimals,
                   double value, uint32_t scale, uint32_t limit)
{
    uint32_t q = rounded_magnitude(value, scale, limit);
    digits(glyphs, integers, q / scale);
    if (decimals) {
        glyphs[integers] = GLYPH_DECIMAL;
        digits(glyphs + integers + 1, decimals, q % scale);
    }
}

static void number_display(uint8_t *glyphs, unsigned integers, unsigned decimals,
                           double value, uint32_t scale, uint32_t limit, uint8_t minus)
{
    number(glyphs, integers, decimals, value, scale, limit);
    for (unsigned i = 0; i + 1 < integers && glyphs[i] == 1; ++i) {
        glyphs[i] = GLYPH_BLANK;
    }
    if (value < 0 && rounded_magnitude(value, scale, limit)) {
        unsigned i = integers - 1;
        while (i > 0 && glyphs[i - 1] != GLYPH_BLANK) {
            --i;
        }
        glyphs[(int)i - 1] = minus; /* The caller reserves a leading sign cell. */
    }
}

static void profile_number(uint8_t glyphs[21], uint8_t profile)
{
    glyphs[0] = GLYPH_PROFILE;
    if (profile < 10) {
        glyphs[1] = (uint8_t)(1 + profile);
    } else {
        digits(glyphs + 1, 2, profile);
    }
}

static void wavelength(uint8_t glyphs[21], uint16_t wave)
{
    glyphs[12] = 23; /* lambda */
    glyphs[13] = 15; /* '=' */
    digits(glyphs + 14, 4, wave);
    glyphs[19] = 45; /* 'н' */
    glyphs[20] = 46; /* 'м' */
}

static void render_profile(uint8_t *pixels, const v5300_screen_state *state)
{
    static const uint8_t formula_simple[21] = {36, 15, 31, 14, 35};
    static const uint8_t formula_normal[21] = {36, 15, 18, 31, 14, 35, 12, 29, 19, 14, 38};
    uint8_t glyphs[21] = {0};
    profile_number(glyphs, state->profile);
    glyphs[4] = 52;
    glyphs[5] = 53;
    glyphs[6] = 44;
    glyphs[7] = 21;
    digits(glyphs + 8, 2, state->code);
    if (state->profile) {
        wavelength(glyphs, state->wavelength);
    }
    small_row(pixels, 0, glyphs);
    horizontal_line(pixels, 0, 11);
    small_row(pixels, 1, state->profile ? formula_normal : formula_simple);
    horizontal_line(pixels, 0, 24);

    memset(glyphs, 0, sizeof(glyphs));
    glyphs[0] = 31; /* m */
    glyphs[1] = 15;
    glyphs[2] = state->slope < 0 ? GLYPH_MINUS : GLYPH_BLANK;
    number(glyphs + 3, 3, 4, state->slope, 10000, 9999999);
    if (state->profile) {
        glyphs[13] = 37; /* L */
        glyphs[14] = 15;
        digits(glyphs + 15, 3, state->path_length);
        glyphs[19] = 46;
        glyphs[20] = 46;
    }
    small_row(pixels, 2, glyphs);
    if (state->profile) {
        memset(glyphs, 0, sizeof(glyphs));
        glyphs[0] = 29; /* k */
        glyphs[1] = 15;
        glyphs[2] = state->intercept < 0 ? GLYPH_MINUS : GLYPH_BLANK;
        number(glyphs + 3, 3, 4, state->intercept, 10000, 9999999);
        glyphs[13] = 38; /* P */
        glyphs[14] = 15;
        digits(glyphs + 15, 3, rounded_magnitude(state->multiplier, 1, 999));
        small_row(pixels, 3, glyphs);

        memset(glyphs, 0, sizeof(glyphs));
        glyphs[0] = 35; /* Amax */
        glyphs[1] = 31;
        glyphs[2] = 24;
        glyphs[3] = 34;
        glyphs[4] = 15;
        number(glyphs + 6, 1, 3, state->max_absorbance, 1000, 9999);
        glyphs[13] = 32; /* n */
        glyphs[14] = 15;
        if (state->replicates < 10) {
            glyphs[15] = (uint8_t)(1 + state->replicates);
        } else {
            digits(glyphs + 15, 2, state->replicates);
        }
        small_row(pixels, 4, glyphs);
    }

    if (state->cursor_visible && state->cursor_row < 5 && state->cursor_column < 21) {
        unsigned x0 = 1 + state->cursor_column * SMALL_ADVANCE;
        unsigned y0 = state->cursor_row * SMALL_ROW_HEIGHT;
        for (unsigned y = y0; y < y0 + 11; ++y) {
            for (unsigned x = x0; x < x0 + 7 && x < V5300_LCD_WIDTH; ++x) {
                pixels[x + y / 8 * V5300_LCD_WIDTH] ^= (uint8_t)(1U << (y % 8));
            }
        }
    }
}

static void tiny_digit(uint8_t *pixels, unsigned x, unsigned y, uint8_t glyph)
{
    unsigned index = glyph;
    if (glyph == GLYPH_DECIMAL) index = 12;
    if (glyph == GLYPH_MINUS) index = 15;
    for (unsigned col = 0; col < 5; ++col) {
        for (unsigned row = 0; row < 7; ++row) {
            if (font_tiny[index][col] & (1U << row)) {
                set_pixel(pixels, x + col, y + row);
            }
        }
    }
}

static void tiny_measurement(uint8_t *pixels, unsigned row, uint8_t index, double a, double c)
{
    unsigned y = 26 + 10 * row;
    tiny_digit(pixels, 2, y, (uint8_t)(1 + index % 10));
    uint8_t glyphs[8] = {0};
    number_display(glyphs + 1, 1, 3, a, 1000, 9999, GLYPH_MINUS);
    for (unsigned i = 0; i < 5; ++i) {
        tiny_digit(pixels, 10 + i * SMALL_ADVANCE, y, glyphs[i + 1]);
    }
    number_display(glyphs + 1, 3, 3, c, 1000, 999999, GLYPH_MINUS);
    for (unsigned i = 0; i < 7; ++i) {
        tiny_digit(pixels, 42 + i * SMALL_ADVANCE, y, glyphs[i + 1]);
    }
}

static void render_concentration_table(uint8_t *pixels, const v5300_screen_state *state)
{
    uint8_t glyphs[21] = {0};
    profile_number(glyphs, state->profile);
    wavelength(glyphs, state->wavelength);
    glyphs[6] = 32; /* n */
    glyphs[7] = 15;
    glyphs[8] = (uint8_t)(1 + state->replicates % 10);
    small_row(pixels, 0, glyphs);
    horizontal_line(pixels, 0, 11);

    memset(glyphs, 0, sizeof(glyphs));
    glyphs[0] = 28;
    glyphs[3] = 35;
    glyphs[10] = 36;
    glyphs[14] = 35;
    glyphs[15] = 15;
    number(glyphs + 16, 1, 3, state->absorbance, 1000, 9999);
    small_row(pixels, 1, glyphs);
    horizontal_line(pixels, 0, 24);
    static const uint8_t average[21] = {[14] = 36, 26, 42, 43, 44, 21};
    small_row(pixels, 2, average);
    horizontal_line(pixels, 84, 50);

    unsigned first = state->result_count > V5300_VISIBLE_RESULTS
        ? state->result_count - V5300_VISIBLE_RESULTS : 0;
    for (unsigned i = first; i < state->result_count; ++i) {
        unsigned slot = i % V5300_VISIBLE_RESULTS;
        tiny_measurement(pixels, i - first, (uint8_t)(i + 1),
                         state->measured_absorbance[slot], state->measured_concentration[slot]);
    }
    if (state->result_count && state->result_count >= state->replicates) {
        memset(glyphs, 0, sizeof(glyphs));
        number(glyphs + 16, 1, 3, state->mean_concentration, 1000, 9999);
        small_row(pixels, 3, glyphs);
        memset(glyphs, 0, sizeof(glyphs));
        glyphs[15] = 33;
        glyphs[16] = 15;
        number(glyphs + 17, 1, 1, state->relative_stddev, 10, 99);
        glyphs[20] = 20;
        small_row(pixels, 4, glyphs);
    }

    vertical_line(pixels, 8, 12, 63);
    vertical_line(pixels, 40, 12, 63);
    vertical_line(pixels, 84, 12, 63);
}

void v5300_render(uint8_t pixels[V5300_LCD_BYTES], const v5300_screen_state *state)
{
    memset(pixels, 0, V5300_LCD_BYTES);
    if (state->screen == V5300_SCREEN_PC) {
        /* Index 59 is «ь». The original string used out-of-range index 61. */
        static const uint8_t caption[] = {39, 45, 60, 47, 59, 0, 56, 0, 41, 40, 11, 11, 11};
        for (unsigned i = 0; i < sizeof(caption); ++i) {
            row_font(pixels, 2 + i * 8, 24, font_medium[caption[i]], 8, 14);
        }
    } else if (state->screen == V5300_SCREEN_F) {
        render_profile(pixels, state);
    } else if (state->screen == V5300_SCREEN_C && state->profile) {
        render_concentration_table(pixels, state);
    } else {
        if (state->screen != V5300_SCREEN_T) {
            uint8_t header[21] = {0};
            profile_number(header, state->profile);
            if (state->profile) {
                wavelength(header, state->wavelength);
            }
            small_row(pixels, 0, header);
        }
        if (state->screen == V5300_SCREEN_C) {
            uint8_t glyphs[15] = {0, 0, 0, 18, 13};
            number_display(glyphs + 7, 1, 3, state->concentration, 1000, 9999, 12);
            for (unsigned i = 0; i < sizeof(glyphs); ++i) {
                row_font(pixels, 2 + i * 8, 24, font_medium[glyphs[i]], 8, 14);
            }
        } else {
            uint8_t glyphs[9] = {0};
            if (state->screen == V5300_SCREEN_T) {
                number_display(glyphs + 1, 3, 1, state->transmittance, 10, 9999, 12);
            } else {
                number_display(glyphs + 2, 1, 3, state->absorbance, 1000, 9999, 12);
            }
            for (unsigned i = 0; i < sizeof(glyphs); ++i) {
                row_font(pixels, 3 + i * 14, 22, font_large[glyphs[i]], 14, 20);
            }
            if (state->screen == V5300_SCREEN_A && state->profile) {
                uint8_t footer[21] = {[11] = 47, 35, 15};
                footer[14] = 48;
                double uncertainty = state->transmittance > 0 ? 0.217 / state->transmittance : 0;
                number(footer + 15, 1, 3, uncertainty, 1000, 9999);
                small_row(pixels, 4, footer);
            }
        }
    }
}
