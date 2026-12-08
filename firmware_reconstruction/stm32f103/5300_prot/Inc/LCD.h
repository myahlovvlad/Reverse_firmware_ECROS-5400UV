/*
 * LCD.h
 *
 *  Created on: 27 июл. 2026 г.
 *      Author: krasnyansky
 */

#ifndef LCD_H_
#define LCD_H_

#include "main.h"

typedef struct{
	//uint8_t graph_mass[1026];  // 128*8+2 массив, хранящий разложенную картинку графика
	//uint16_t pre_graph_mass[128]; // массив, хранящий сырые значения переменной графика
	uint8_t last_x;	// последнее положение печатающей головки по Х
	uint8_t last_y; // последнее положение печатающей головки по Y
	uint8_t last_negativ; //был ли последний символ негативным
} struct_lsd_service_var;

typedef struct{
	uint8_t bit_height;	// высота дисплея в пикселях
	uint8_t bit_wight; // ирина дисплея в пикселях
	uint8_t last_x;	// последнее положение печатающей головки по Х
	uint8_t last_y; // последнее положение печатающей головки по Y
	uint8_t last_negativ; //был ли последний символ негативным
} struct_lcd;



void write_byte_to_LCD(uint8_t IS_DATA, uint8_t BUTE_IN);
void ini_LCD();
void clear_LCD(uint8_t IN);
uint8_t write_text_on_LCD(char mass[], uint8_t x, uint8_t y, uint8_t neg_number);
uint8_t write_8x16_numbers_on_LCD(char mass[], uint8_t x, uint8_t y, uint8_t neg_number);
uint8_t write_uint16_t_to_dec_on_LCD(uint16_t in, uint8_t x, uint8_t y, uint8_t neg_number, uint8_t is_stick_left);
uint8_t write_float(float *float_in_p, uint8_t pos_x, uint8_t pos_y, uint8_t int_amt, uint8_t frac_amt,
		uint8_t inversion_ind, uint8_t settings);
	#define	defNoInversion 0x00
	#define	defAllInversion 0xFF
	#define	defHideIntZeros 0x01
	#define	defHideFracZeros 0x02
	#define	defUse8x16 0x04
void write_u8_bin_to_LCD(uint8_t in, uint8_t x, uint8_t y, uint8_t inversion_ind);
void write_u16_bin_to_LCD(uint16_t in, uint8_t x, uint8_t y, uint8_t inversion_ind);
void char_remove_sapces(char *in);
void char_fill_out_spaces (char *in, char *out);
void utf8_replaser(char *in, uint8_t index, uint16_t new_char);
void cut_front_utf8(char *in, uint8_t cut_nomber);
#endif /* LCD_H_ */
