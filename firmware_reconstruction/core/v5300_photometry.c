#include "v5300_photometry.h"

#include <math.h>

static V5300Status mean_adc(V5300Samples samples, double *mean)
{
    if (samples.readings == NULL || samples.count == 0 || samples.count > 10000) {
        return V5300_INVALID_INPUT;
    }
    uint32_t sum = 0;
    for (size_t index = 0; index < samples.count; index++) {
        const uint16_t reading = samples.readings[index];
        if (reading == UINT16_MAX) {
            return V5300_SATURATED;
        }
        sum += reading;
    }
    *mean = (double)sum / (double)samples.count;
    return V5300_OK;
}

V5300Status v5300_measure(V5300Samples dark, V5300Samples reference, V5300Samples sample,
                         const V5300Calibration *calibration, V5300Result *result)
{
    if (calibration == NULL || result == NULL || !isfinite(calibration->k) ||
        !isfinite(calibration->b) || !isfinite(calibration->q) ||
        !isfinite(calibration->multiplier) || calibration->multiplier < 0.0) {
        return V5300_INVALID_INPUT;
    }
    V5300Result measurement;
    V5300Status status = mean_adc(dark, &measurement.dark_counts);
    if (status != V5300_OK) {
        return status;
    }
    status = mean_adc(reference, &measurement.reference_counts);
    if (status != V5300_OK) {
        return status;
    }
    status = mean_adc(sample, &measurement.sample_counts);
    if (status != V5300_OK) {
        return status;
    }
    if (measurement.reference_counts <= measurement.dark_counts) {
        return V5300_INVALID_REFERENCE;
    }
    if (measurement.sample_counts <= measurement.dark_counts) {
        return V5300_INVALID_SAMPLE;
    }

    const double ratio = (measurement.sample_counts - measurement.dark_counts) /
                         (measurement.reference_counts - measurement.dark_counts);
    measurement.transmittance_pct = 100.0 * ratio;
    measurement.absorbance = -log10(ratio);
    const double a = measurement.absorbance;
    switch (calibration->mode) {
    case V5300_FACTOR:
        measurement.concentration = calibration->k * a;
        break;
    case V5300_LINEAR:
        measurement.concentration = calibration->k * a + calibration->b;
        break;
    case V5300_QUADRATIC:
        measurement.concentration = calibration->q * a * a + calibration->k * a + calibration->b;
        break;
    default:
        return V5300_INVALID_INPUT;
    }
    if (calibration->multiplier > 0.0) {
        measurement.concentration *= calibration->multiplier;
    }
    if (!isfinite(measurement.concentration)) {
        return V5300_INVALID_RESULT;
    }
    *result = measurement;
    return V5300_OK;
}
