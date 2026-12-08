#ifndef UV5400_MULTIWAVELENGTH_H
#define UV5400_MULTIWAVELENGTH_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { UV5400_WAVELENGTHS = 4 };

typedef enum {
    UV5400_WAIT_ZERO, UV5400_READY, UV5400_MOVING, UV5400_READING,
    UV5400_STOPPING, UV5400_RESULTS, UV5400_INTERRUPTED, UV5400_FAILED,
    UV5400_CONFIRM_EXIT, UV5400_SAVING, UV5400_MAIN_MENU
} uv5400_screen;

typedef enum {
    UV5400_ZERO, UV5400_START_STOP, UV5400_ENTER, UV5400_ESC, UV5400_MENU, UV5400_FILE
} uv5400_key;

typedef enum {
    UV5400_NO_NOTICE, UV5400_PRESS_START_STOP, UV5400_NEW_ZERO_REQUIRED,
    UV5400_WAVELENGTH_OUT_OF_RANGE, UV5400_OPERATION_FAILED, UV5400_STOP_FAILED,
    UV5400_SAVE_FAILED
} uv5400_notice;

typedef enum {
    UV5400_NO_REQUEST, UV5400_MOVE, UV5400_READ_ZERO, UV5400_READ_SAMPLE,
    UV5400_STOP, UV5400_SAVE
} uv5400_request_kind;

typedef enum {
    UV5400_KEEP_RESULTS, UV5400_DISCARD_RESULTS, UV5400_SAVE_AND_EXIT
} uv5400_exit_choice;

typedef struct {
    uint16_t main;
    uint16_t reference;
} uv5400_detector;

typedef struct {
    uv5400_detector detector;
    int32_t absorbance_1e4;
} uv5400_reading;

typedef struct {
    uint16_t wavelength_nm10;
    int32_t absorbance_1e4;
} uv5400_row;

typedef struct {
    uv5400_request_kind kind;
    uint32_t token;
    uint16_t wavelength_nm10;
    uv5400_detector zero;
} uv5400_request;

typedef struct {
    uint16_t wavelength_nm10[UV5400_WAVELENGTHS];
    uint16_t draft_nm10[UV5400_WAVELENGTHS];
    uint16_t minimum_nm10;
    uint16_t maximum_nm10;
    uv5400_detector zero[UV5400_WAVELENGTHS];
    uv5400_row rows[UV5400_WAVELENGTHS];
    uv5400_request request;
    uv5400_screen screen;
    uv5400_screen return_screen;
    uv5400_notice notice;
    uint16_t hint_remaining_ms;
    uint8_t row_count;
    uint8_t index;
    bool zero_valid;
    bool is_zeroing;
    bool unsaved;
    bool editing;
    bool exit_requested;
} uv5400_multiwavelength;

bool uv5400_multi_init(uv5400_multiwavelength *scan, uint16_t minimum_nm10,
                      uint16_t maximum_nm10, const uint16_t wavelengths[UV5400_WAVELENGTHS]);
bool uv5400_multi_begin_entry(uv5400_multiwavelength *scan);
bool uv5400_multi_set_draft(uv5400_multiwavelength *scan, uint8_t index, uint16_t wavelength_nm10);
bool uv5400_multi_edit_wavelength(uv5400_multiwavelength *scan, uint8_t index,
                                 const char *text, size_t length);
void uv5400_multi_key(uv5400_multiwavelength *scan, uv5400_key key);
void uv5400_multi_exit(uv5400_multiwavelength *scan, uv5400_exit_choice choice);
void uv5400_multi_elapsed(uv5400_multiwavelength *scan, uint32_t milliseconds);

/* A backend executes the request once and completes it with the same token.
 * READ_SAMPLE receives the corresponding zero and returns calibrated absorbance.
 * SAVE uses rows[0..row_count) and reports success only after storage commits. */
bool uv5400_multi_complete(uv5400_multiwavelength *scan, uint32_t token, bool ok,
                          const uv5400_reading *reading);

#endif
