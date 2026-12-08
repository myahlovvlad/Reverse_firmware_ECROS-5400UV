#ifndef UV5400_WAVELENGTH_INPUT_H
#define UV5400_WAVELENGTH_INPUT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

static inline bool uv5400_parse_wavelength(const char *text, size_t length,
                                          uint16_t minimum, uint16_t maximum,
                                          uint16_t *wavelength)
{
    if (!text || !wavelength || length == 0 || length > 6) {
        return false;
    }
    uint32_t integer = 0;
    uint32_t fraction = 0;
    bool decimal = false;
    bool have_digit = false;
    bool have_fraction = false;
    for (size_t i = 0; i < length; ++i) {
        const char character = text[i];
        if ((character == '.' || character == ',') && !decimal) {
            decimal = true;
        } else if (character < '0' || character > '9') {
            return false;
        } else {
            const uint32_t digit = (uint32_t)(character - '0');
            have_digit = true;
            if (!decimal) {
                integer = integer * 10u + digit;
            } else if (!have_fraction) {
                fraction = digit;
                have_fraction = true;
            } else {
                return false;
            }
        }
    }
    const uint32_t result = integer * 10u + fraction;
    if (!have_digit || result < minimum || result > maximum) {
        return false;
    }
    *wavelength = (uint16_t)result;
    return true;
}

#endif
