#include "wavelength_input.h"

/* ABI of the numeric field passed to the original LCD state 14 handler. */
bool uv5400_confirm_photometry(const uint8_t *field, uint8_t index)
{
    volatile uint8_t *const settings = (void *)0x20000278;
    volatile uint8_t *const ui = (void *)0x2000aa78;
    void (*const reject)(void) = (void *)0x08009cd5;
    void (*const save)(void) = (void *)0x080021c1;
    uint16_t wavelength;
    const uint16_t minimum = settings[0] == 1 ? 3250u : 1900u;
    if (index >= 4 || !uv5400_parse_wavelength((const char *)&field[1], field[13],
                                               minimum, 11500u, &wavelength)) {
        reject();
        return false;
    }
    const unsigned slot = 0x59u + 2u * index;
    settings[slot] = (uint8_t)wavelength;
    settings[slot + 1u] = (uint8_t)(wavelength >> 8);
    save();
    ui[0] = 13;
    ui[8] = index;
    return true;
}
