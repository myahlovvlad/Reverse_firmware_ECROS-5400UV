#include "multiwavelength.h"
#include "wavelength_input.h"

static bool wavelengths_valid(const uv5400_multiwavelength *scan, const uint16_t *values)
{
    for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
        if (values[i] < scan->minimum_nm10 || values[i] > scan->maximum_nm10) {
            return false;
        }
    }
    return true;
}

static void copy_wavelengths(uint16_t *target, const uint16_t *values)
{
    for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
        target[i] = values[i];
    }
}

static bool running(const uv5400_multiwavelength *scan)
{
    return scan->screen == UV5400_MOVING || scan->screen == UV5400_READING
        || scan->screen == UV5400_STOPPING;
}

static void request(uv5400_multiwavelength *scan, uv5400_request_kind kind)
{
    ++scan->request.token;
    scan->request.kind = kind;
    scan->request.wavelength_nm10 = 0;
    scan->request.zero = (uv5400_detector){0, 0};
    if (kind == UV5400_MOVE || kind == UV5400_READ_ZERO || kind == UV5400_READ_SAMPLE) {
        scan->request.wavelength_nm10 = scan->wavelength_nm10[scan->index];
    }
    if (kind == UV5400_READ_SAMPLE) {
        scan->request.zero = scan->zero[scan->index];
    }
}

static void move(uv5400_multiwavelength *scan)
{
    scan->screen = UV5400_MOVING;
    request(scan, UV5400_MOVE);
}

static void start(uv5400_multiwavelength *scan, bool zeroing)
{
    if (zeroing) {
        scan->zero_valid = false;
        for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
            scan->zero[i] = (uv5400_detector){0, 0};
        }
    } else {
        scan->row_count = 0;
        scan->unsaved = false;
    }
    scan->is_zeroing = zeroing;
    scan->notice = UV5400_NO_NOTICE;
    scan->index = 0;
    move(scan);
}

static void leave(uv5400_multiwavelength *scan)
{
    if (scan->unsaved) {
        scan->return_screen = scan->screen;
        scan->screen = UV5400_CONFIRM_EXIT;
    } else {
        scan->screen = UV5400_MAIN_MENU;
    }
}

static void stop(uv5400_multiwavelength *scan, bool exit_requested)
{
    scan->exit_requested |= exit_requested;
    if (scan->request.kind != UV5400_STOP) {
        scan->notice = UV5400_NO_NOTICE;
        scan->screen = UV5400_STOPPING;
        request(scan, UV5400_STOP);
    }
}

static void save(uv5400_multiwavelength *scan, bool exit_requested)
{
    if (!exit_requested) {
        scan->return_screen = scan->screen;
    }
    scan->exit_requested = exit_requested;
    scan->screen = UV5400_SAVING;
    scan->notice = UV5400_NO_NOTICE;
    request(scan, UV5400_SAVE);
}

bool uv5400_multi_init(uv5400_multiwavelength *scan, uint16_t minimum_nm10,
                      uint16_t maximum_nm10, const uint16_t wavelengths[UV5400_WAVELENGTHS])
{
    *scan = (uv5400_multiwavelength){0};
    scan->screen = UV5400_WAIT_ZERO;
    scan->minimum_nm10 = minimum_nm10;
    scan->maximum_nm10 = maximum_nm10;
    if (!wavelengths_valid(scan, wavelengths)) {
        scan->notice = UV5400_WAVELENGTH_OUT_OF_RANGE;
        return false;
    }
    copy_wavelengths(scan->wavelength_nm10, wavelengths);
    return true;
}

bool uv5400_multi_begin_entry(uv5400_multiwavelength *scan)
{
    if (running(scan) || scan->screen == UV5400_MAIN_MENU || scan->screen == UV5400_CONFIRM_EXIT
        || scan->screen == UV5400_SAVING || scan->editing) {
        return false;
    }
    scan->editing = true;
    scan->notice = UV5400_NO_NOTICE;
    copy_wavelengths(scan->draft_nm10, scan->wavelength_nm10);
    return true;
}

bool uv5400_multi_set_draft(uv5400_multiwavelength *scan, uint8_t index, uint16_t wavelength_nm10)
{
    if (!scan->editing || index >= UV5400_WAVELENGTHS) {
        return false;
    }
    scan->draft_nm10[index] = wavelength_nm10;
    return true;
}

bool uv5400_multi_edit_wavelength(uv5400_multiwavelength *scan, uint8_t index,
                                 const char *text, size_t length)
{
    if (!scan->editing || index >= UV5400_WAVELENGTHS) {
        return false;
    }
    uint16_t wavelength;
    if (!uv5400_parse_wavelength(text, length, scan->minimum_nm10, scan->maximum_nm10, &wavelength)) {
        scan->notice = UV5400_WAVELENGTH_OUT_OF_RANGE;
        return false;
    }
    scan->notice = UV5400_NO_NOTICE;
    return uv5400_multi_set_draft(scan, index, wavelength);
}

static void finish_entry(uv5400_multiwavelength *scan, uv5400_key key)
{
    if (key == UV5400_ESC || key == UV5400_MENU) {
        scan->editing = false;
        scan->notice = UV5400_NO_NOTICE;
        if (key == UV5400_MENU) {
            leave(scan);
        }
    } else if (key == UV5400_ENTER) {
        if (!wavelengths_valid(scan, scan->draft_nm10)) {
            scan->notice = UV5400_WAVELENGTH_OUT_OF_RANGE;
            return;
        }
        for (unsigned i = 0; i < UV5400_WAVELENGTHS; ++i) {
            if (scan->draft_nm10[i] != scan->wavelength_nm10[i]) {
                scan->zero_valid = false;
                scan->screen = UV5400_WAIT_ZERO;
                break;
            }
        }
        copy_wavelengths(scan->wavelength_nm10, scan->draft_nm10);
        scan->editing = false;
        scan->notice = UV5400_NO_NOTICE;
    }
}

void uv5400_multi_key(uv5400_multiwavelength *scan, uv5400_key key)
{
    if (scan->editing) {
        finish_entry(scan, key);
        return;
    }
    if (running(scan)) {
        if (key == UV5400_MENU || key == UV5400_START_STOP) {
            stop(scan, key == UV5400_MENU);
        } else if (key == UV5400_ESC) {
            scan->notice = UV5400_PRESS_START_STOP;
            scan->hint_remaining_ms = 1500;
        }
        return;
    }
    if (scan->screen == UV5400_CONFIRM_EXIT && key == UV5400_ESC) {
        uv5400_multi_exit(scan, UV5400_KEEP_RESULTS);
        return;
    }
    if (scan->screen == UV5400_MAIN_MENU || scan->screen == UV5400_CONFIRM_EXIT
        || scan->screen == UV5400_SAVING) {
        return;
    }
    if (key == UV5400_MENU || key == UV5400_ESC) {
        leave(scan);
    } else if (key == UV5400_FILE && scan->row_count) {
        save(scan, false);
    } else if (key == UV5400_ZERO) {
        if (wavelengths_valid(scan, scan->wavelength_nm10)) {
            start(scan, true);
        } else {
            scan->notice = UV5400_WAVELENGTH_OUT_OF_RANGE;
        }
    } else if (key == UV5400_START_STOP || (key == UV5400_ENTER && scan->screen == UV5400_READY)) {
        if (scan->zero_valid) {
            start(scan, false);
        } else {
            scan->notice = UV5400_NEW_ZERO_REQUIRED;
        }
    }
}

void uv5400_multi_elapsed(uv5400_multiwavelength *scan, uint32_t milliseconds)
{
    if (scan->notice == UV5400_PRESS_START_STOP) {
        if (milliseconds >= scan->hint_remaining_ms) {
            scan->notice = UV5400_NO_NOTICE;
            scan->hint_remaining_ms = 0;
        } else {
            scan->hint_remaining_ms -= (uint16_t)milliseconds;
        }
    }
}

void uv5400_multi_exit(uv5400_multiwavelength *scan, uv5400_exit_choice choice)
{
    if (scan->screen != UV5400_CONFIRM_EXIT) {
        return;
    }
    scan->notice = UV5400_NO_NOTICE;
    if (choice == UV5400_KEEP_RESULTS) {
        scan->screen = scan->return_screen;
    } else if (choice == UV5400_DISCARD_RESULTS) {
        scan->row_count = 0;
        scan->unsaved = false;
        scan->screen = UV5400_MAIN_MENU;
    } else if (choice == UV5400_SAVE_AND_EXIT) {
        save(scan, true);
    }
}

static void finish_save(uv5400_multiwavelength *scan, bool ok)
{
    if (ok) {
        scan->unsaved = false;
        scan->screen = scan->exit_requested ? UV5400_MAIN_MENU : scan->return_screen;
    } else {
        scan->notice = UV5400_SAVE_FAILED;
        scan->screen = scan->exit_requested ? UV5400_CONFIRM_EXIT : scan->return_screen;
    }
    scan->exit_requested = false;
}

static void finish_stop(uv5400_multiwavelength *scan, bool ok)
{
    if (!ok) {
        scan->notice = UV5400_STOP_FAILED;
        return;
    }
    scan->notice = UV5400_NO_NOTICE;
    scan->screen = scan->is_zeroing ? UV5400_WAIT_ZERO : UV5400_INTERRUPTED;
    if (scan->exit_requested) {
        scan->exit_requested = false;
        leave(scan);
    }
}

bool uv5400_multi_complete(uv5400_multiwavelength *scan, uint32_t token, bool ok,
                          const uv5400_reading *reading)
{
    uv5400_request_kind kind = scan->request.kind;
    if (kind == UV5400_NO_REQUEST || scan->request.token != token) {
        return false;
    }
    if (ok && (kind == UV5400_READ_ZERO || kind == UV5400_READ_SAMPLE) && !reading) {
        return false;
    }
    scan->request.kind = UV5400_NO_REQUEST;
    if (kind == UV5400_STOP) {
        finish_stop(scan, ok);
    } else if (kind == UV5400_SAVE) {
        finish_save(scan, ok);
    } else if (!ok) {
        scan->screen = UV5400_FAILED;
        scan->notice = UV5400_OPERATION_FAILED;
    } else if (kind == UV5400_MOVE) {
        scan->screen = UV5400_READING;
        request(scan, scan->is_zeroing ? UV5400_READ_ZERO : UV5400_READ_SAMPLE);
    } else {
        if (kind == UV5400_READ_ZERO) {
            scan->zero[scan->index] = reading->detector;
        } else {
            scan->rows[scan->row_count++] = (uv5400_row){
                scan->wavelength_nm10[scan->index], reading->absorbance_1e4
            };
            scan->unsaved = true;
        }
        if (++scan->index < UV5400_WAVELENGTHS) {
            move(scan);
        } else if (scan->is_zeroing) {
            scan->zero_valid = true;
            scan->screen = UV5400_READY;
        } else {
            scan->screen = UV5400_RESULTS;
        }
    }
    return true;
}
