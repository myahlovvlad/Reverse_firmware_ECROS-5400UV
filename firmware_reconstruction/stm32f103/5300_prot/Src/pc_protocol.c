#include "pc_protocol.h"
#include "pc_cli.h"
#include "pc_transport.h"
#include "eeprom.h"
#include "multiplexor.h"

extern conc_record conc_param;
extern uint16_t raw_ADC[];
extern uint16_t filter_incr;
extern uint16_t darck_curent_ADC;
extern uint16_t full_curent_ADC;
extern uint8_t ind_gain_1;
extern float persent;
extern float optical;
extern float concetration;

static PcCli cli;

static void select_gain(uint8_t gain)
{
    ind_gain_1 = (uint8_t)(gain - 1);
    set_pred_ampl(ind_gain_1);
}

static uint16_t read_energy(void)
{
    HAL_Delay(1);
    return raw_ADC[filter_incr];
}

static uint16_t settled_energy(void)
{
    uint32_t total = 0;
    HAL_Delay(5);
    for (unsigned sample = 0; sample < 8; ++sample) total += read_energy();
    return (uint16_t)((total + 4) / 8);
}

static void read_reference(uint16_t *value, uint8_t *selected)
{
    for (uint8_t gain = 1; gain <= 8; ++gain) {
        select_gain(gain);
        *value = settled_energy();
        *selected = gain;
        if (*value > 18000) break;
    }
    darck_curent_ADC = cli.dark[*selected - 1u];
    full_curent_ADC = *value;
}

static void read_dark(uint16_t dark[8])
{
    const uint8_t previous_gain = (uint8_t)(ind_gain_1 + 1);
    select_gain(1);
    if (settled_energy() < 200u) {
        for (uint8_t gain = 1; gain <= 8; ++gain) {
            select_gain(gain);
            dark[gain - 1u] = settled_energy();
        }
    }
    select_gain(previous_gain);
    darck_curent_ADC = dark[previous_gain - 1u];
}

static PcCurve export_curve(const conc_record *record)
{
    return (PcCurve){
        .m = record->f_coef_K, .k = record->f_coef_B, .multiplier = record->ui_multiplier,
        .absorbance_max = record->ui_absorbance_max, .wavelength_nm = record->wavelenght,
        .path_mm = record->ui_path_mm, .replicates = record->ui_replicates,
    };
}

static bool load_curve(uint8_t slot, PcCurve *curve)
{
    conc_record record;
    eeprom_read_conc_record(&record, slot);
    *curve = export_curve(&record);
    return true;
}

static bool save_curve(uint8_t slot, const PcCurve *curve)
{
    conc_record record;
    eeprom_read_conc_record(&record, slot);
    record.f_coef_K = curve->m;
    record.f_coef_B = curve->k;
    record.ui_multiplier = curve->multiplier;
    record.ui_absorbance_max = curve->absorbance_max;
    record.wavelenght = curve->wavelength_nm;
    record.ui_path_mm = curve->path_mm;
    record.ui_replicates = curve->replicates;
    if (!eeprom_store_conc_record(&record, slot)) return false;
    if (conc_param.preset_index == slot) conc_param = record;
    return true;
}

void pc_protocol_init(void)
{
    const PcCliIo io = {
        .write = pc_transport_write,
        .select_gain = select_gain,
        .read_energy = read_energy,
        .read_reference = read_reference,
        .read_dark = read_dark,
        .load_curve = load_curve,
        .save_curve = save_curve,
        .load_serial = eeprom_load_serial,
        .save_serial = eeprom_store_serial,
    };
    pc_cli_init(&cli, &io, 8);
    pc_transport_init();
}

void pc_protocol_poll(void)
{
    if (ind_gain_1 < 8) cli.gain = (uint8_t)(ind_gain_1 + 1u);
    if (pc_transport_take_link_loss()) pc_cli_disconnect(&cli);
    if (pc_transport_take_overrun()) pc_cli_drop_input(&cli);
    uint8_t byte;
    while (pc_transport_read(&byte)) {
        pc_cli_rx(&cli, byte);
        pc_transport_flush();
    }
    pc_transport_flush();
}

bool pc_protocol_connected(void)
{
    return pc_cli_connected(&cli);
}

void pc_protocol_print_measurement(bool concentration_mode)
{
    const PcMeasurement measurement = {
        .curve = export_curve(&conc_param), .transmittance_pct = persent,
        .absorbance = optical, .concentration = concetration,
        .slot = conc_param.preset_index, .concentration_mode = concentration_mode,
    };
    pc_cli_measurement(&cli, &measurement);
}

void pc_protocol_reset_dark(void)
{
    read_dark(cli.dark);
}

void pc_protocol_rezero(void)
{
    uint16_t value;
    read_reference(&value, &cli.gain);
}
