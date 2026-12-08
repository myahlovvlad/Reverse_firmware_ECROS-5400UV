#ifndef V5300_PHOTOMETRY_H
#define V5300_PHOTOMETRY_H

#include <stddef.h>
#include <stdint.h>

typedef enum {
    V5300_FACTOR,
    V5300_LINEAR,
    V5300_QUADRATIC
} V5300CurveMode;

typedef enum {
    V5300_OK,
    V5300_INVALID_INPUT,
    V5300_SATURATED,
    V5300_INVALID_REFERENCE,
    V5300_INVALID_SAMPLE,
    V5300_INVALID_RESULT
} V5300Status;

typedef struct {
    const uint16_t *readings;
    size_t count;
} V5300Samples;

typedef struct {
    V5300CurveMode mode;
    double k;
    double b;
    double q;
    double multiplier; /* F. Zero keeps the unscaled calibration. */
} V5300Calibration;

typedef struct {
    double dark_counts;
    double reference_counts;
    double sample_counts;
    double transmittance_pct;
    double absorbance;
    double concentration;
} V5300Result;

V5300Status v5300_measure(V5300Samples dark, V5300Samples reference, V5300Samples sample,
                         const V5300Calibration *calibration, V5300Result *result);

#endif
