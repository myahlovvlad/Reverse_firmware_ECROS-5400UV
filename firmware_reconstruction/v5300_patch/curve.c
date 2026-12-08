/* Access the original slot arrays through the same units used by the F editor. */
#include "curve.h"

typedef struct {
    int32_t m, k;
    uint16_t wl, amax;
    uint8_t p, l, n;
} Curve;

/* Original main clears BSS up to the patched end, 0x20000BC8. */
static volatile Curve *const staged = (volatile Curve *)0x20000bb0;
static volatile uint8_t *const staged_slot = (volatile uint8_t *)0x20000bc0;
_Static_assert(sizeof(Curve) == 16, "Staging record must fit before staged_slot.");

static volatile uint8_t *const serial = (volatile uint8_t *)0x20000164;
static volatile uint8_t *const command_size = (volatile uint8_t *)0x200001ba;
static const volatile char *const command = (const volatile char *)0x2000019a;
static const volatile char *const dma_bytes = (const volatile char *)0x2000017a;
static const volatile uint16_t *const rx_partial_size = (const volatile uint16_t *)0x2000046c;
static const volatile char *const rx_partial = (const volatile char *)0x2000046e;
static void (*const send_text)(const char *) = (void (*)(const char *))0x08003699;
static void (*const save_original_config)(void) = (void (*)(void))0x08004739;
static void (*const original_receive)(void *, uint32_t) = (void (*)(void *, uint32_t))0x080041bd;

static volatile int32_t *const values_m = (volatile int32_t *)0x20000324;
static volatile int32_t *const values_k = (volatile int32_t *)0x20000388;
static volatile uint16_t *const values_wl = (volatile uint16_t *)0x200002f0;
static volatile uint16_t *const values_amax = (volatile uint16_t *)0x2000041e;
static volatile uint8_t *const values_p = (volatile uint8_t *)0x20000405;
static volatile uint8_t *const values_l = (volatile uint8_t *)0x200003ec;
static volatile uint8_t *const values_n = (volatile uint8_t *)0x20000450;

static const char curve_prefix[] = "curve-";
enum { PREFIX_SIZE = sizeof(curve_prefix) - 1, MAX_LINE = 32, MAX_PROFILES = 24 };

static bool matching_prefix(const volatile char *line)
{
    for (unsigned index = 0; index < PREFIX_SIZE; ++index) {
        if (line[index] != curve_prefix[index])
            return false;
    }
    return true;
}

void curve_half_receive(void *uart, uint32_t size)
{
    const unsigned partial = *rx_partial_size;
    /*
     * The HAL later reports the whole DMA prefix on IDLE. For the new commands,
     * do not consume that prefix twice. Original CLI retains its wire behavior.
     */
    if (partial + size >= PREFIX_SIZE) {
        unsigned index = 0;
        while (index < PREFIX_SIZE &&
               (index < partial ? rx_partial[index] : dma_bytes[index - partial]) == curve_prefix[index])
            ++index;
        if (index == PREFIX_SIZE)
            return;
    }
    original_receive(uart, size);
}

static bool same(const char *left, const char *right)
{
    if (left == 0)
        return false;
    while (*left && *left == *right) {
        ++left;
        ++right;
    }
    return *left == *right;
}

static char *next_token(char **scan)
{
    while (**scan == ' ')
        ++*scan;
    if (**scan == 0)
        return 0;
    char *start = *scan;
    while (**scan && **scan != ' ')
        ++*scan;
    if (**scan)
        *(*scan)++ = 0;
    return start;
}

static bool parse_fixed(const char *text, unsigned decimals, int32_t *value)
{
    if (text == 0)
        return false;
    const bool negative = *text == '-';
    if (negative || *text == '+')
        ++text;

    uint32_t magnitude = 0;
    unsigned fraction = 0;
    bool dot = false;
    bool digit = false;
    for (; *text; ++text) {
        if (*text == '.' && !dot && decimals != 0) {
            dot = true;
            continue;
        }
        if (*text < '0' || *text > '9' || (dot && fraction == decimals) || magnitude > 100000000)
            return false;
        digit = true;
        magnitude = magnitude * 10 + (unsigned)(*text - '0');
        if (dot)
            ++fraction;
    }
    if (!digit || (dot && fraction == 0))
        return false;
    while (fraction++ < decimals) {
        if (magnitude > 100000000)
            return false;
        magnitude *= 10;
    }
    *value = negative ? -(int32_t)magnitude : (int32_t)magnitude;
    return true;
}

static bool bounded(const char *text, unsigned decimals, int32_t minimum, int32_t maximum, int32_t *value)
{
    return parse_fixed(text, decimals, value) && *value >= minimum && *value <= maximum;
}

static void get_curve(unsigned slot, Curve *result)
{
    result->m = values_m[slot];
    result->k = values_k[slot];
    result->wl = values_wl[slot];
    result->amax = values_amax[slot];
    result->p = values_p[slot];
    result->l = values_l[slot];
    result->n = values_n[slot];
}

static void update_curve(unsigned slot, const Curve *record)
{
    values_m[slot] = record->m;
    values_k[slot] = record->k;
    values_wl[slot] = record->wl;
    values_amax[slot] = record->amax;
    values_p[slot] = record->p;
    values_l[slot] = record->l;
    values_n[slot] = record->n;
}

static void copy_curve(volatile Curve *target, const volatile Curve *source)
{
    target->m = source->m;
    target->k = source->k;
    target->wl = source->wl;
    target->amax = source->amax;
    target->p = source->p;
    target->l = source->l;
    target->n = source->n;
}

void clear_pending_curve(void)
{
    *staged_slot = 0;
}

static bool change_field(Curve *record, const char *key, const char *text)
{
    int32_t value;
    if (same(key, "m") && bounded(text, 4, -9999999, 9999999, &value))
        record->m = value;
    else if (same(key, "k") && bounded(text, 4, -9999999, 9999999, &value))
        record->k = value;
    else if (same(key, "wl") && bounded(text, 0, 320, 1100, &value))
        record->wl = (uint16_t)value;
    else if (same(key, "l") && bounded(text, 0, 1, 255, &value))
        record->l = (uint8_t)value;
    else if (same(key, "p") && bounded(text, 4, 10000, 2550000, &value) && value % 10000 == 0)
        record->p = (uint8_t)(value / 10000);
    else if (same(key, "amax") && bounded(text, 3, 0, 3000, &value))
        record->amax = (uint16_t)value;
    else if (same(key, "n") && bounded(text, 0, 1, 9, &value))
        record->n = (uint8_t)value;
    else
        return false;
    return true;
}

static char *append(char *destination, const char *text)
{
    while (*text)
        *destination++ = *text++;
    return destination;
}

static char *format_value(char *cursor, int32_t value, unsigned decimals)
{
    char digits[12];
    unsigned length = 0;
    uint32_t magnitude = (uint32_t)value;
    if (value < 0) {
        *cursor++ = '-';
        magnitude = 0u - magnitude;
    }
    do {
        digits[length++] = (char)('0' + magnitude % 10);
        magnitude /= 10;
    } while (magnitude || length <= decimals);
    while (length) {
        if (decimals && length == decimals)
            *cursor++ = '.';
        *cursor++ = digits[--length];
    }
    return cursor;
}

static void print_curve(unsigned slot, const Curve *record)
{
    char buffer[96];
    char *cursor = format_value(append(buffer, "curve="), (int32_t)slot, 0);
    cursor = format_value(append(cursor, "\twl="), record->wl, 0);
    cursor = format_value(append(cursor, "\tm="), record->m, 4);
    cursor = format_value(append(cursor, "\tk="), record->k, 4);
    cursor = format_value(append(cursor, "\tP="), (int32_t)record->p * 10000, 4);
    cursor = format_value(append(cursor, "\tL="), record->l, 0);
    cursor = format_value(append(cursor, "\tAmax="), record->amax, 3);
    cursor = format_value(append(cursor, "\tn="), record->n, 0);
    *append(cursor, "\r\n>") = 0;
    send_text(buffer);
}

static bool config_matches_flash(void)
{
    const volatile uint16_t *const config = (const volatile uint16_t *)0x200002b4;
    const volatile uint16_t *const flash = (const volatile uint16_t *)0x0800fc00;
    for (unsigned index = 0; index < 220; ++index) {
        if (config[index] != flash[index])
            return false;
    }
    return true;
}

static void handle_curve(char *line)
{
    char *operation = next_token(&line);
    const char *number = next_token(&line);
    const char *field = next_token(&line);
    const char *text = next_token(&line);
    int32_t slot;
    if (!bounded(number, 0, 1, MAX_PROFILES, &slot) || next_token(&line)) {
        send_text("Bad Argument\r\n>");
        return;
    }

    Curve record;
    get_curve((unsigned)slot, &record);
    if (same(operation, "curve-get") && !field) {
        if (*staged_slot == slot)
            copy_curve(&record, staged);
        print_curve((unsigned)slot, &record);
    } else if (same(operation, "curve-set") && field && text) {
        if (*staged_slot && *staged_slot != slot) {
            send_text("Curve Pending\r\n>");
            return;
        }
        if (*staged_slot == slot)
            copy_curve(&record, staged);
        if (!change_field(&record, field, text)) {
            send_text("Bad Argument\r\n>");
            return;
        }
        copy_curve(staged, &record);
        *staged_slot = (uint8_t)slot;
        send_text("OK\r\n>");
    } else if (same(operation, "curve-save") && !field && *staged_slot == slot) {
        Curve next;
        copy_curve(&next, staged);
        update_curve((unsigned)slot, &next);
        save_original_config();
        if (!config_matches_flash()) {
            update_curve((unsigned)slot, &record);
            send_text("Storage Error\r\n>");
            return;
        }
        clear_pending_curve();
        send_text("OK\r\n>");
    } else {
        send_text("Bad Argument\r\n>");
    }
}

bool try_curve_command(void)
{
    char line[MAX_LINE];
    const uint32_t previous = suspend_interrupts();
    const unsigned size = *command_size;
    if (!serial[1] || size <= PREFIX_SIZE || size > MAX_LINE || !matching_prefix(command)) {
        restore_interrupts(previous);
        return false;
    }
    for (unsigned index = 0; index + 1 < size; ++index)
        line[index] = command[index];
    line[size - 1] = 0;
    serial[0] = 0;
    serial[1] = 0;
    serial[0x36] = 0;
    *command_size = 0;
    restore_interrupts(previous);

    if (serial[2] == 1)
        handle_curve(line);
    else
        send_text("Disconnected\r\n>");
    return true;
}

void curve_dispatch(void)
{
    static void (*const original_dispatch)(void) = (void (*)(void))0x08003eed;
    // No command was pending on entry. Leave a line completed by a later IRQ
    // for the next pass, where it must also go through the extension check.
    if (!serial[1]) return;
    if (!try_curve_command()) original_dispatch();
}
