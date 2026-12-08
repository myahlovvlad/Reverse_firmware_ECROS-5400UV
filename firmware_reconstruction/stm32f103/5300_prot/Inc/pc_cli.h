#ifndef PC_CLI_H
#define PC_CLI_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PC_CLI_MAX_LINE 95u
#define PC_CURVE_LAST_SLOT 24u

typedef struct {
    float m, k, multiplier, absorbance_max;
    uint16_t wavelength_nm, path_mm;
    uint8_t replicates;
} PcCurve;

typedef struct {
    void (*write)(const char *bytes, size_t count);
    void (*select_gain)(uint8_t gain);
    uint16_t (*read_energy)(void);
    void (*read_reference)(uint16_t *value, uint8_t *gain);
    void (*read_dark)(uint16_t dark[8]);
    bool (*load_curve)(uint8_t slot, PcCurve *curve);
    bool (*save_curve)(uint8_t slot, const PcCurve *curve);
    bool (*load_serial)(char serial[14]);
    bool (*save_serial)(const char serial[14]);
} PcCliIo;

typedef struct {
    PcCliIo io;
    PcCurve pending;
    uint16_t dark[8];
    uint8_t gain, pending_slot, length;
    bool connected, after_cr, bad_line;
    char serial[14];
    char line[PC_CLI_MAX_LINE + 1];
} PcCli;

typedef struct {
    PcCurve curve;
    float transmittance_pct, absorbance, concentration;
    uint8_t slot;
    bool concentration_mode;
} PcMeasurement;

void pc_cli_init(PcCli *cli, const PcCliIo *io, uint8_t initial_gain);
void pc_cli_disconnect(PcCli *cli);
bool pc_cli_connected(const PcCli *cli);
void pc_cli_rx(PcCli *cli, uint8_t byte);
void pc_cli_drop_input(PcCli *cli);
void pc_cli_measurement(const PcCli *cli, const PcMeasurement *measurement);

#endif
