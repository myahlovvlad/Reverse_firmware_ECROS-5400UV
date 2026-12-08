/* Extension linked into unused space of the verified V5300 v1.0.16 image. */
#include "curve.h"

static volatile uint8_t *const serial = (volatile uint8_t *)0x20000164;
static void (*const original_loop)(void) = (void (*)(void))0x08004199;

#if SESSION_TIMEOUT_MS
static volatile uint8_t *const queued_line_length = (volatile uint8_t *)0x200001ba;
static volatile uint16_t *const partial_line_length = (volatile uint16_t *)0x2000046c;
static volatile uint32_t *const last_activity = (volatile uint32_t *)0x20000ba8;

static uint32_t (*const get_tick)(void) = (uint32_t (*)(void))0x0800529d;
static void (*const restore_local_mode)(void) = (void (*)(void))0x08002c15;

static bool complete_line_waiting(void)
{
    /* RX DMA callback sets serial[1] and includes the terminating NUL in length. */
    return serial[1] != 0 && *queued_line_length > 1;
}
#endif

uint32_t suspend_interrupts(void)
{
    uint32_t previous;
    __asm__ volatile ("mrs %0, primask\n\tcpsid i" : "=r"(previous) : : "memory");
    return previous;
}

void restore_interrupts(uint32_t state)
{
    __asm__ volatile ("msr primask, %0" : : "r"(state) : "memory");
}

void session_step(void)
{
    const bool was_remote = serial[2] == 1;
#if SESSION_TIMEOUT_MS
    const bool received = complete_line_waiting();
#endif
    original_loop();
    if (serial[2] != 1) {
        if (was_remote)
            clear_pending_curve();
        return;
    }

#if SESSION_TIMEOUT_MS
    const uint32_t now = get_tick();
    if (!was_remote || received) {
        *last_activity = now;
        return;
    }

    if (now - *last_activity < SESSION_TIMEOUT_MS)
        return;

    const uint32_t saved_mask = suspend_interrupts();
    /* A completed line can arrive in the IRQ between polling and expiry. */
    const bool expired = !complete_line_waiting();
    if (expired) {
        serial[2] = 0;
        *partial_line_length = 0;
    }
    restore_interrupts(saved_mask);

    if (expired) {
        clear_pending_curve();
        restore_local_mode();
    }
#endif
}
