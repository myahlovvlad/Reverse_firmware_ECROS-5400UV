/*
 * eeprom.h
 *
 *  Created on: 20 авг. 2026 г.
 *      Author: krasnyansky
 *
 *      for 25AA1024
 *      1 Mbit SPI Bus Serial EEPROM
 */

#ifndef EEPROM_H_
#define EEPROM_H_
#include "main.h"
#include <stdbool.h>

#define defEepromDelay 6

#define defSizeOfNameCharArray 21
#define defStartRecordAdress 0x0100
#define defSizeOfRecord 0x3F // 64 байта
#define defWavelenghtAdressOffset 0
#define defNameAdressOffset 2
#define defUnitsAdressOffset 23
#define defFunctionTypeAdressOffset 45
#define defCoefKAdressOffset 46
#define defCoefBAdressOffset 50

#define defPresetIndexAdress 0x10

// +++++++++++++++++++ КРАТКО О 25AA1024 ++++++++++++++++++++

// 	всего 0x1FFFFh адресов по 8 бит данных

//	они делятся на сектора 4 сектора по 0x07FFF байт:
//	0x00000 .. 0x07FFF	0 сектор
//	0x08000 .. 0x0FFFF	1 сектор
//	0x10000 .. 0x17FFF	2 сектор
//	0x18000 .. 0x1FFFF	3 сектор

//	так же сектора делятся на страницы по 0xFF байт
//	записывать можно только на одну страницу за раз
//	при пересечении границы страницы, последующие данные
//	начнут записываться на начало этой же страницы, вместо следующей

// +++++++++++++++++++ РАЗМЕТКА ПАМЯТИ ++++++++++++++++++++

// 0x10 адрес хранения текущего пресета

// страницы концентрации:
// 32 ячейки по 64 байта по адресам с 0x0100 по 0x0D80
// 0x0100, 0x013F, 0x017E .. 0x0D80
// вычисляются по формуле adress = 0x0100 + 0x003F * n

// страница записи параметров концентрации
typedef struct{
	uint16_t wavelenght;					//			2 байта	//	0
	char name[defSizeOfNameCharArray];		// 1 * 20 =	21 байт	//	2
	char units[defSizeOfNameCharArray];		// 1 * 20 =	21 байт	//	23
	uint8_t function_type;					//			1 байт	//	45
	// 	0: Cx=Ax*K+B
	//	1: Ax=Cx*K+B
	union {									//			4 байта	//	46
		float f_coef_K;
		uint32_t u_coef_K;
	};										//			4 байта	//	50
	union {
		float f_coef_B;
		uint32_t u_coef_B;
	};
	uint8_t preset_index; // индекс текущего пресета концентрации
	uint16_t ui_path_mm;
	float ui_multiplier;
	float ui_absorbance_max;
	uint8_t ui_replicates;
	uint8_t ui_code;
}conc_record;								// итого  	53 байт



// 	команды низшего порядка
//	толька для внутреннего использования библиотекой

void write_8bit(uint8_t);
void write_addres(uint32_t);
uint8_t reed_8bit();

//  команды высшего порядка
//	для общего пользования

uint8_t eeprom_read_status();
void eeprom_write_status(uint8_t);

void eeprom_write_enable();
void eeprom_write_disable();

void eeprom_write_8bit(uint32_t, uint8_t);
void eeprom_write_16bit(uint32_t, uint16_t);
void eeprom_write_32bit(uint32_t, uint32_t);
void eeprom_write_64bit(uint32_t, uint64_t);

void eeprom_write_conc_record(conc_record*, uint8_t);
bool eeprom_store_conc_record(const conc_record*, uint8_t);
bool eeprom_load_serial(char serial[14]);
bool eeprom_store_serial(const char serial[14]);
void eeprom_write_defoult_record();

uint8_t eeprom_read_8bit(uint32_t);
uint16_t eeprom_read_16bit(uint32_t);
uint32_t eeprom_read_32bit(uint32_t);
uint64_t eeprom_read_64bit(uint32_t);

void eeprom_read_conc_record(conc_record*, uint8_t);


#endif /* EEPROM_H_ */
