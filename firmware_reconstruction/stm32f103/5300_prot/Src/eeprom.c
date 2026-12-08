/*
 * eeprom.c
 *
 *  Created on: 20 авг. 2026 г.
 *      Author: krasnyansky
 *
 *      for 25AA1024
 *      1 Mbit SPI Bus Serial EEPROM
 */

#include "eeprom.h"
#include "main.h"
#include "pc_cli.h"
#include <math.h>
#include <string.h>

conc_record conc_param = {
		.wavelenght = 320,
		.name = "Name",
		.units = "Units",
		.function_type = 0,
		.f_coef_K = 1.0,
		.f_coef_B = 0.0,
		.preset_index = 0,
		.ui_path_mm = 10,
		.ui_multiplier = 1.0f,
		.ui_absorbance_max = 0.0f,
		.ui_replicates = 1
};

// команды низшего порядка

void write_8bit(uint8_t comand){
	for (uint8_t i = 0; i < 8; i++){
		if (comand & (0x80 >> i)){
			HAL_GPIO_WritePin(EEPROM_MOSI_GPIO_Port, EEPROM_MOSI_Pin, 1);
		} else {
			HAL_GPIO_WritePin(EEPROM_MOSI_GPIO_Port, EEPROM_MOSI_Pin, 0);
		}
		HAL_GPIO_WritePin(EEPROM_SCK_GPIO_Port, EEPROM_SCK_Pin, 1);
		HAL_GPIO_WritePin(EEPROM_SCK_GPIO_Port, EEPROM_SCK_Pin, 0);
	}
}

void write_addres(uint32_t addres){
	uint32_t mask = 0x00800000;
	for (uint8_t i = 0; i < 24; i++){
		if (addres & (mask >> i)){
			HAL_GPIO_WritePin(EEPROM_MOSI_GPIO_Port, EEPROM_MOSI_Pin, 1);
		} else {
			HAL_GPIO_WritePin(EEPROM_MOSI_GPIO_Port, EEPROM_MOSI_Pin, 0);
		}
		HAL_GPIO_WritePin(EEPROM_SCK_GPIO_Port, EEPROM_SCK_Pin, 1);
		HAL_GPIO_WritePin(EEPROM_SCK_GPIO_Port, EEPROM_SCK_Pin, 0);
	}
}

uint8_t reed_8bit(){
	uint8_t data_in = 0;
	for (uint8_t i = 0; i < 8; i++){
		HAL_GPIO_WritePin(EEPROM_SCK_GPIO_Port, EEPROM_SCK_Pin, 1);
		if (HAL_GPIO_ReadPin(EEPROM_MISO_GPIO_Port, EEPROM_MISO_Pin)){
			data_in = data_in + (128 >> i);
		}
		HAL_GPIO_WritePin(EEPROM_SCK_GPIO_Port, EEPROM_SCK_Pin, 0);
	}
	return data_in;
}



// команды высшего порядка


uint8_t eeprom_read_status(){
	uint8_t data = 0;
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x05); // READ SATUS
	data = reed_8bit();
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_Delay(defEepromDelay);
	return data;
}

void eeprom_write_status(uint8_t data){
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x01); // WRITE SATUS
	write_8bit(data);
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_Delay(defEepromDelay);
}

void eeprom_write_enable(){
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x06);	// WREN
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_Delay(defEepromDelay);
}

void eeprom_write_disable(){
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x04);	// WRDI
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_Delay(defEepromDelay);
}

void eeprom_write_8bit(uint32_t addres, uint8_t data){
	eeprom_write_enable();
	HAL_GPIO_WritePin(EEPROM_NWP_GPIO_Port, EEPROM_NWP_Pin, 1);
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x02); // WRITE
	write_addres(addres);
	write_8bit(data);
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_GPIO_WritePin(EEPROM_NWP_GPIO_Port, EEPROM_NWP_Pin, 0);
	HAL_Delay(defEepromDelay);
};

void eeprom_write_16bit(uint32_t addres, uint16_t data){
	eeprom_write_enable();
	HAL_GPIO_WritePin(EEPROM_NWP_GPIO_Port, EEPROM_NWP_Pin, 1);
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x02); // WRITE
	write_addres(addres);
	write_8bit((uint8_t)((data & 0xFF00)>>8)); // старшие 8 бит
	write_8bit((uint8_t)(data & 0x00FF));  // младшие 8 бит
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_GPIO_WritePin(EEPROM_NWP_GPIO_Port, EEPROM_NWP_Pin, 0);
	HAL_Delay(defEepromDelay);
};

void eeprom_write_32bit(uint32_t addres, uint32_t data){
	eeprom_write_enable();
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x02); // WRITE
	write_addres(addres);
	write_8bit((uint8_t)((data & 0xFF000000)>>24)); // старшие 8 бит
	write_8bit((uint8_t)((data & 0x00FF0000)>>16));  //  8 бит
	write_8bit((uint8_t)((data & 0x0000FF00)>>8)); // 8 бит
	write_8bit((uint8_t) (data & 0x000000FF));  // младшие 8 бит
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	HAL_Delay(defEepromDelay);
};

void eeprom_write_defoult_record(){
	eeprom_write_8bit(defPresetIndexAdress, 0);
	for(uint8_t i = 0; i <= PC_CURVE_LAST_SLOT; i++){
		eeprom_write_conc_record(&conc_param, i);
	}
}

uint8_t eeprom_read_8bit(uint32_t addres){
	uint8_t data = 0;
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x03); // READ
	write_addres(addres);
	data = reed_8bit();
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	return data;
};

uint16_t eeprom_read_16bit(uint32_t addres){
	uint16_t data = 0;
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x03); // READ
	write_addres(addres);
	data = reed_8bit();
	data = (data << 8) + reed_8bit();
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	return data;
};

uint32_t eeprom_read_32bit(uint32_t addres){
	uint32_t data = 0;
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 0);
	write_8bit(0x03); // READ
	write_addres(addres);
	data = reed_8bit();
	data = (data << 8) + reed_8bit();
	data = (data << 8) + reed_8bit();
	data = (data << 8) + reed_8bit();
	HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, 1);
	return data;
};

static void read_legacy_curve(conc_record* record, uint8_t nomber){
	//HAL_Delay(defEepromDelay);
	record->wavelenght = eeprom_read_16bit(defStartRecordAdress + nomber *defSizeOfRecord + defWavelenghtAdressOffset);
	//HAL_Delay(defEepromDelay);
	for (uint8_t i = 0; i < defSizeOfNameCharArray; i++){
		record->name[i] = eeprom_read_8bit(defStartRecordAdress + nomber *defSizeOfRecord + defNameAdressOffset + i);
		//HAL_Delay(defEepromDelay);
		record->units[i] = eeprom_read_8bit(defStartRecordAdress + nomber *defSizeOfRecord + defUnitsAdressOffset + i);
		//HAL_Delay(defEepromDelay);
	}
	record->function_type = eeprom_read_8bit(defStartRecordAdress + nomber *defSizeOfRecord + defFunctionTypeAdressOffset);
	//HAL_Delay(defEepromDelay);
	record->u_coef_K = eeprom_read_32bit(defStartRecordAdress + nomber *defSizeOfRecord + defCoefKAdressOffset);
	//HAL_Delay(defEepromDelay);
	record->u_coef_B = eeprom_read_32bit(defStartRecordAdress + nomber *defSizeOfRecord + defCoefBAdressOffset);
	//HAL_Delay(defEepromDelay);
}

/* Preserve the archived project’s records. Each new record gets two separately
 * aligned EEPROM pages. Invalidation and commit writes surround the payload.
 */
enum {
    CURVE_BASE = 0x4000, CURVE_PAGE = 256,
    GENERATION = 4, WAVELENGTH = 8, NAME = 10, UNITS = 31, COEF_M = 52,
    COEF_K = 56, MULTIPLIER = 60, ABSORBANCE_MAX = 64, PATH = 68,
    REPLICATES = 70, CODE = 71, CHECKSUM = 72, RECORD_BYTES = 76,
};
static const uint8_t curve_magic[4] = {'C', 'R', 'V', 1};
static const uint8_t serial_magic[4] = {'S', 'E', 'R', 1};
enum { SERIAL_BASE = 0x7400, SERIAL_NUMBER = 8, SERIAL_CHECKSUM = 21, SERIAL_BYTES = 25 };

static void read_bytes(uint32_t address, uint8_t *buffer, size_t count)
{
    HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, GPIO_PIN_RESET);
    write_8bit(0x03);
    write_addres(address);
    for (size_t i = 0; i < count; ++i) buffer[i] = reed_8bit();
    HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, GPIO_PIN_SET);
}

static void write_bytes(uint32_t address, const uint8_t *buffer, size_t count)
{
    eeprom_write_enable();
    HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, GPIO_PIN_RESET);
    write_8bit(0x02);
    write_addres(address);
    for (size_t i = 0; i < count; ++i) write_8bit(buffer[i]);
    HAL_GPIO_WritePin(EEPROM_NCS_GPIO_Port, EEPROM_NCS_Pin, GPIO_PIN_SET);
    HAL_Delay(defEepromDelay);
}

static uint32_t get_u32(const uint8_t *data)
{
    return (uint32_t)data[0] | (uint32_t)data[1] << 8 |
        (uint32_t)data[2] << 16 | (uint32_t)data[3] << 24;
}

static void put_u32(uint8_t *data, uint32_t value)
{
    for (unsigned byte = 0; byte < 4; ++byte) data[byte] = (uint8_t)(value >> (byte * 8));
}

static float get_float(const uint8_t *data)
{
    const uint32_t bits = get_u32(data);
    float value;
    memcpy(&value, &bits, sizeof value);
    return value;
}

static void put_float(uint8_t *data, float value)
{
    uint32_t bits;
    memcpy(&bits, &value, sizeof bits);
    put_u32(data, bits);
}

static uint32_t record_crc(const uint8_t *data, size_t checksum)
{
    uint32_t crc = UINT32_MAX;
    for (size_t i = GENERATION; i < checksum; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ ((crc & 1u) ? UINT32_C(0xedb88320) : 0);
        }
    }
    return ~crc;
}

static uint32_t curve_page(uint8_t slot, unsigned bank)
{
    return CURVE_BASE + (slot * 2u + bank) * CURVE_PAGE;
}

static bool read_bank(uint8_t slot, unsigned bank, uint8_t data[RECORD_BYTES])
{
    read_bytes(curve_page(slot, bank), data, RECORD_BYTES);
    return memcmp(data, curve_magic, sizeof curve_magic) == 0 &&
        record_crc(data, CHECKSUM) == get_u32(data + CHECKSUM);
}

static uint8_t *latest_bank(uint8_t slot, uint8_t data[2][RECORD_BYTES], unsigned *bank)
{
    const bool valid0 = read_bank(slot, 0, data[0]);
    const bool valid1 = read_bank(slot, 1, data[1]);
    if (!valid0 && !valid1) return NULL;
    const uint32_t difference = get_u32(data[0] + GENERATION) - get_u32(data[1] + GENERATION);
    *bank = valid0 && (!valid1 || difference < UINT32_C(0x80000000)) ? 0u : 1u;
    return data[*bank];
}

static bool curve_valid(const conc_record *record)
{
    return record->wavelenght >= 320 && record->wavelenght <= 1100 &&
        isfinite(record->f_coef_K) && fabsf(record->f_coef_K) <= 999.9999f &&
        isfinite(record->f_coef_B) && fabsf(record->f_coef_B) <= 999.9999f &&
        isfinite(record->ui_multiplier) && record->ui_multiplier >= 1 &&
        record->ui_multiplier <= 255 && record->ui_multiplier == (float)(unsigned)record->ui_multiplier &&
        record->ui_path_mm && record->ui_path_mm <= 255 &&
        isfinite(record->ui_absorbance_max) && record->ui_absorbance_max >= 0 &&
        record->ui_absorbance_max <= 3 && record->ui_replicates &&
        record->ui_replicates <= 9 && record->ui_code <= 99;
}

static void default_curve(conc_record *record, uint8_t slot)
{
    *record = (conc_record){
        .wavelenght = 320, .name = "Name", .units = "Units",
        .f_coef_K = 1, .preset_index = slot, .ui_path_mm = 10,
        .ui_multiplier = 1, .ui_absorbance_max = 0, .ui_replicates = 1,
    };
}

void eeprom_read_conc_record(conc_record *record, uint8_t slot)
{
    default_curve(record, slot);
    if (slot > PC_CURVE_LAST_SLOT) return;
    uint8_t buffers[2][RECORD_BYTES];
    unsigned bank;
    const uint8_t *data = latest_bank(slot, buffers, &bank);
    if (data) {
        record->wavelenght = (uint16_t)(data[WAVELENGTH] | data[WAVELENGTH + 1] << 8);
        memcpy(record->name, data + NAME, sizeof record->name);
        memcpy(record->units, data + UNITS, sizeof record->units);
        record->f_coef_K = get_float(data + COEF_M);
        record->f_coef_B = get_float(data + COEF_K);
        record->ui_multiplier = get_float(data + MULTIPLIER);
        record->ui_absorbance_max = get_float(data + ABSORBANCE_MAX);
        record->ui_path_mm = (uint16_t)(data[PATH] | data[PATH + 1] << 8);
        record->ui_replicates = data[REPLICATES];
        record->ui_code = data[CODE];
    } else {
        read_legacy_curve(record, slot);
        if (record->function_type == 1 && record->f_coef_K != 0) {
            record->f_coef_B = -record->f_coef_B / record->f_coef_K;
            record->f_coef_K = 1 / record->f_coef_K;
        } else if (record->function_type != 0) {
            default_curve(record, slot);
        }
    }
    if (!curve_valid(record)) default_curve(record, slot);
    record->function_type = 0;
    record->name[sizeof record->name - 1] = '\0';
    record->units[sizeof record->units - 1] = '\0';
}

static bool commit_record(uint32_t address, const uint8_t *data, size_t count)
{
    uint8_t verify[RECORD_BYTES];
    static const uint8_t invalid[GENERATION] = {0};
    write_bytes(address, invalid, sizeof invalid);
    read_bytes(address, verify, sizeof invalid);
    if (memcmp(verify, invalid, sizeof invalid)) return false;
    write_bytes(address + GENERATION, data + GENERATION, count - GENERATION);
    read_bytes(address + GENERATION, verify + GENERATION, count - GENERATION);
    if (memcmp(verify + GENERATION, data + GENERATION, count - GENERATION)) return false;
    write_bytes(address, data, GENERATION);
    read_bytes(address, verify, count);
    return !memcmp(data, verify, count);
}

bool eeprom_store_conc_record(const conc_record *record, uint8_t slot)
{
    if (slot > PC_CURVE_LAST_SLOT || !curve_valid(record)) return false;
    uint8_t buffers[2][RECORD_BYTES];
    unsigned bank = 1;
    const uint8_t *old = latest_bank(slot, buffers, &bank);
    uint8_t *data = buffers[bank ^ 1u];
    const uint32_t address = curve_page(slot, bank ^ 1u);
    memcpy(data, curve_magic, sizeof curve_magic);
    put_u32(data + GENERATION, old ? get_u32(old + GENERATION) + 1 : 0);
    data[WAVELENGTH] = (uint8_t)record->wavelenght;
    data[WAVELENGTH + 1] = (uint8_t)(record->wavelenght >> 8);
    memcpy(data + NAME, record->name, sizeof record->name);
    memcpy(data + UNITS, record->units, sizeof record->units);
    put_float(data + COEF_M, record->f_coef_K);
    put_float(data + COEF_K, record->f_coef_B);
    put_float(data + MULTIPLIER, record->ui_multiplier);
    put_float(data + ABSORBANCE_MAX, record->ui_absorbance_max);
    data[PATH] = (uint8_t)record->ui_path_mm;
    data[PATH + 1] = (uint8_t)(record->ui_path_mm >> 8);
    data[REPLICATES] = record->ui_replicates;
    data[CODE] = record->ui_code;
    put_u32(data + CHECKSUM, record_crc(data, CHECKSUM));
    return commit_record(address, data, RECORD_BYTES);
}

void eeprom_write_conc_record(conc_record *record, uint8_t slot)
{
    (void)eeprom_store_conc_record(record, slot);
}

static bool read_serial_bank(unsigned bank, uint8_t data[SERIAL_BYTES])
{
    read_bytes(SERIAL_BASE + bank * CURVE_PAGE, data, SERIAL_BYTES);
    if (memcmp(data, serial_magic, sizeof serial_magic) ||
        record_crc(data, SERIAL_CHECKSUM) != get_u32(data + SERIAL_CHECKSUM)) return false;
    for (unsigned index = SERIAL_NUMBER; index < SERIAL_CHECKSUM; ++index) {
        if (data[index] < ' ' || data[index] > '~') return false;
    }
    return true;
}

static uint8_t *latest_serial(uint8_t data[2][SERIAL_BYTES], unsigned *bank)
{
    const bool valid0 = read_serial_bank(0, data[0]);
    const bool valid1 = read_serial_bank(1, data[1]);
    if (!valid0 && !valid1) return NULL;
    const uint32_t difference = get_u32(data[0] + GENERATION) - get_u32(data[1] + GENERATION);
    *bank = valid0 && (!valid1 || difference < UINT32_C(0x80000000)) ? 0u : 1u;
    return data[*bank];
}

bool eeprom_load_serial(char serial[14])
{
    uint8_t buffers[2][SERIAL_BYTES];
    unsigned bank;
    const uint8_t *data = latest_serial(buffers, &bank);
    if (!data) return false;
    memcpy(serial, data + SERIAL_NUMBER, 13);
    serial[13] = '\0';
    return true;
}

bool eeprom_store_serial(const char serial[14])
{
    uint8_t buffers[2][SERIAL_BYTES];
    unsigned bank = 1;
    const uint8_t *old = latest_serial(buffers, &bank);
    uint8_t *data = buffers[bank ^ 1u];
    memcpy(data, serial_magic, sizeof serial_magic);
    put_u32(data + GENERATION, old ? get_u32(old + GENERATION) + 1 : 0);
    memcpy(data + SERIAL_NUMBER, serial, 13);
    put_u32(data + SERIAL_CHECKSUM, record_crc(data, SERIAL_CHECKSUM));
    return commit_record(SERIAL_BASE + (bank ^ 1u) * CURVE_PAGE, data, SERIAL_BYTES);
}


