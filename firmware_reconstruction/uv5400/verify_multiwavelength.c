#include "multiwavelength.h"

#define CHECK(condition) do { if (!(condition)) { return __LINE__; } } while (0)

static const uint16_t wavelengths[UV5400_WAVELENGTHS] = {2622, 4314, 5856, 6855};
static const int32_t absorbance[UV5400_WAVELENGTHS] = {560, 9340, 2450, 3250};

static bool step(uv5400_multiwavelength *scan, unsigned i, bool zero)
{
    uv5400_reading reading = {{(uint16_t)(30000 + i), (uint16_t)(31000 + i)}, absorbance[i]};
    if (scan->request.kind != UV5400_MOVE || scan->request.wavelength_nm10 != wavelengths[i]
        || !uv5400_multi_complete(scan, scan->request.token, true, 0)
        || scan->request.kind != (zero ? UV5400_READ_ZERO : UV5400_READ_SAMPLE)
        || scan->request.wavelength_nm10 != wavelengths[i]) {
        return false;
    }
    if (!zero && (scan->request.zero.main != reading.detector.main
        || scan->request.zero.reference != reading.detector.reference)) {
        return false;
    }
    return uv5400_multi_complete(scan, scan->request.token, true, &reading);
}

static int check_complete_series(void)
{
    uv5400_multiwavelength scan;
    CHECK(uv5400_multi_init(&scan, 1900, 11000, wavelengths));
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(scan.notice == UV5400_NEW_ZERO_REQUIRED && scan.request.kind == UV5400_NO_REQUEST);
    uv5400_multi_key(&scan, UV5400_ZERO);
    uint32_t first_move = scan.request.token;
    uv5400_multi_key(&scan, UV5400_ESC);
    CHECK(scan.screen == UV5400_MOVING && scan.notice == UV5400_PRESS_START_STOP);
    uv5400_multi_elapsed(&scan, 1499);
    CHECK(scan.notice == UV5400_PRESS_START_STOP);
    uv5400_multi_elapsed(&scan, 1);
    CHECK(scan.notice == UV5400_NO_NOTICE);
    CHECK(scan.request.kind == UV5400_MOVE && scan.request.token == first_move);

    for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
        CHECK(step(&scan, i, true));
    }
    CHECK(scan.screen == UV5400_READY && scan.request.kind == UV5400_NO_REQUEST);
    CHECK(scan.zero_valid && scan.row_count == 0);
    uv5400_multi_key(&scan, UV5400_ENTER);
    for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
        CHECK(step(&scan, i, false));
        CHECK(scan.row_count == i + 1 && scan.rows[i].wavelength_nm10 == wavelengths[i]);
        CHECK(scan.rows[i].absorbance_1e4 == absorbance[i]);
    }
    CHECK(scan.screen == UV5400_RESULTS && scan.unsaved);

    uv5400_multi_key(&scan, UV5400_ZERO);
    CHECK(step(&scan, 0, true) && step(&scan, 1, true));
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(scan.request.kind == UV5400_STOP);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, true, 0));
    CHECK(scan.screen == UV5400_WAIT_ZERO && !scan.zero_valid);
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(scan.notice == UV5400_NEW_ZERO_REQUIRED && scan.request.kind == UV5400_NO_REQUEST);
    return 0;
}

static int check_exit_and_entry(void)
{
    uv5400_multiwavelength scan;
    CHECK(uv5400_multi_init(&scan, 1900, 11000, wavelengths));
    CHECK(uv5400_multi_begin_entry(&scan));
    CHECK(!uv5400_multi_edit_wavelength(&scan, 0, "100.0", 5));
    CHECK(!uv5400_multi_edit_wavelength(&scan, 0, "350.15", 6));
    CHECK(scan.notice == UV5400_WAVELENGTH_OUT_OF_RANGE && scan.draft_nm10[0] == wavelengths[0]);
    CHECK(uv5400_multi_edit_wavelength(&scan, 0, "262,3", 5));
    CHECK(uv5400_multi_edit_wavelength(&scan, 1, "431.5", 5));
    CHECK(scan.wavelength_nm10[1] == wavelengths[1] && scan.draft_nm10[1] == 4315);
    uv5400_multi_key(&scan, UV5400_ENTER);
    CHECK(!scan.editing && scan.wavelength_nm10[0] == 2623 && scan.wavelength_nm10[1] == 4315);
    CHECK(uv5400_multi_begin_entry(&scan));
    CHECK(uv5400_multi_set_draft(&scan, 0, 1400));
    uv5400_multi_key(&scan, UV5400_ENTER);
    CHECK(scan.editing && scan.notice == UV5400_WAVELENGTH_OUT_OF_RANGE);
    uv5400_multi_key(&scan, UV5400_ESC);
    CHECK(!scan.editing && scan.wavelength_nm10[0] == 2623);
    CHECK(uv5400_multi_init(&scan, 1900, 11000, wavelengths));
    CHECK(scan.request.kind == UV5400_NO_REQUEST);
    uv5400_multi_key(&scan, UV5400_ZERO);
    for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
        CHECK(step(&scan, i, true));
    }

    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(step(&scan, 0, false) && step(&scan, 1, false));
    uint32_t pending_move = scan.request.token;
    uv5400_multi_key(&scan, UV5400_MENU);
    CHECK(scan.screen == UV5400_STOPPING && scan.request.kind == UV5400_STOP);
    CHECK(!uv5400_multi_complete(&scan, pending_move, true, 0));
    CHECK(uv5400_multi_complete(&scan, scan.request.token, false, 0));
    CHECK(scan.screen == UV5400_STOPPING && scan.notice == UV5400_STOP_FAILED);
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, true, 0));
    CHECK(scan.screen == UV5400_CONFIRM_EXIT && scan.row_count == 2);
    uv5400_multi_exit(&scan, UV5400_KEEP_RESULTS);
    CHECK(scan.screen == UV5400_INTERRUPTED && scan.request.kind == UV5400_NO_REQUEST);
    uv5400_multi_key(&scan, UV5400_FILE);
    CHECK(scan.request.kind == UV5400_SAVE);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, false, 0));
    CHECK(scan.screen == UV5400_INTERRUPTED && scan.unsaved && scan.row_count == 2);
    uv5400_multi_key(&scan, UV5400_MENU);
    uv5400_multi_exit(&scan, UV5400_SAVE_AND_EXIT);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, false, 0));
    CHECK(scan.screen == UV5400_CONFIRM_EXIT && scan.unsaved && scan.row_count == 2);
    uv5400_multi_exit(&scan, UV5400_KEEP_RESULTS);
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(scan.row_count == 0 && scan.request.wavelength_nm10 == wavelengths[0]);
    CHECK(step(&scan, 0, false));
    uv5400_multi_key(&scan, UV5400_MENU);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, true, 0));
    uv5400_multi_exit(&scan, UV5400_SAVE_AND_EXIT);
    CHECK(scan.screen == UV5400_SAVING && scan.request.kind == UV5400_SAVE);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, true, 0));
    CHECK(scan.screen == UV5400_MAIN_MENU && !scan.unsaved && scan.row_count == 1);
    return 0;
}

static int check_acquisition_faults(void)
{
    uv5400_multiwavelength scan;
    CHECK(uv5400_multi_init(&scan, 1900, 11000, wavelengths));
    uv5400_multi_key(&scan, UV5400_ZERO);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, false, 0));
    CHECK(scan.screen == UV5400_FAILED && scan.notice == UV5400_OPERATION_FAILED);
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(scan.request.kind == UV5400_NO_REQUEST && scan.notice == UV5400_NEW_ZERO_REQUIRED);

    uv5400_multi_key(&scan, UV5400_ZERO);
    for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
        CHECK(step(&scan, i, true));
    }

    uv5400_multi_key(&scan, UV5400_ENTER);
    CHECK(step(&scan, 0, false));
    CHECK(uv5400_multi_complete(&scan, scan.request.token, true, 0));
    uint32_t failed_read = scan.request.token;
    CHECK(scan.request.kind == UV5400_READ_SAMPLE);
    CHECK(!uv5400_multi_complete(&scan, failed_read, true, 0));
    CHECK(scan.request.kind == UV5400_READ_SAMPLE && scan.row_count == 1);
    CHECK(uv5400_multi_complete(&scan, failed_read, false, 0));
    CHECK(scan.screen == UV5400_FAILED && scan.unsaved && scan.row_count == 1);
    CHECK(scan.rows[0].wavelength_nm10 == wavelengths[0]);
    CHECK(!uv5400_multi_complete(&scan, failed_read, false, 0));

    uv5400_multi_key(&scan, UV5400_FILE);
    CHECK(scan.request.kind == UV5400_SAVE);
    CHECK(uv5400_multi_complete(&scan, scan.request.token, true, 0));
    CHECK(!scan.unsaved && scan.row_count == 1);
    uv5400_multi_key(&scan, UV5400_START_STOP);
    CHECK(scan.row_count == 0 && scan.request.wavelength_nm10 == wavelengths[0]);
    return 0;
}

static int tests(void)
{
    int result = check_complete_series();
    if (!result) {
        result = check_exit_and_entry();
    }
    return result ? result : check_acquisition_faults();
}

#ifdef UV5400_TEST_CORTEX_M3
#include <stddef.h>

extern unsigned char stack_top;

void *memset(void *memory, int value, size_t size)
{
    unsigned char *byte = memory;
    for (size_t i = 0; i < size; ++i) {
        byte[i] = (unsigned char)value;
    }
    return memory;
}

static void report(uint32_t result)
{
    *(volatile uint32_t *)0x20000000 = result;
    for (;;) {
        __asm__ volatile("wfi");
    }
}

void reset(void)
{
    report(0x54000000u | (uint32_t)tests());
}

static void fault(void)
{
    report(0x5400ffffu);
}

__attribute__((used, section(".vectors")))
static const uintptr_t vectors[] = {
    (uintptr_t)&stack_top, (uintptr_t)reset, (uintptr_t)fault, (uintptr_t)fault
};
#else
#include <stdio.h>

int main(void)
{
    int result = tests();
    if (result) {
        fprintf(stderr, "Multiwavelength check failed at line %d.\n", result);
        return 1;
    }
    puts("Multiwavelength: zero, acquisition, faults, stop, ESC, MENU, save/retry passed.");
    return 0;
}
#endif
