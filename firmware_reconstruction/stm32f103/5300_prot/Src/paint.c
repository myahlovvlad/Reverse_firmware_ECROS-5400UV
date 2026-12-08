/*
 * paint.c
 *
 *  Created on: 28 июл. 2026 г.
 *      Author: krasnyansky
 */

#include "paint.h"
#include "grafica.h"
#include "LCD.h"
#include "multiplexor.h"
#include "master.h"
#include "eeprom.h"

extern struct_fonts G_fonts;
extern struct_img G_img;
extern struct_lsd_service_var LCD_vars;
extern float pre_amp_gain[];
extern float post_amp_gain[];
extern uint16_t raw_ADC[];	//	массив неотфильтрованных значений АЦП
extern uint16_t filter_incr;	//	индекс последнего записанного значения АЦП
extern uint64_t filt_acc;		//	служебная переменная с для расчёта фильтра
extern uint16_t filtered_ADC;	//	отфильтрованное значение АЦП, для общуго пользования
extern uint8_t ind_gain_1;
extern uint8_t ind_gain_2;
extern uint16_t darck_curent_ADC;	//	ячейка темнового тока
extern uint16_t full_curent_ADC;	//	ячейка тока сравнения
extern float persent;	// расчитанное пропускание в процентах
extern float optical;	// расчитанная оптическая плотность
extern float concetration;
extern conc_record conc_param;

const uint8_t arr_size[8] = {
	23, 22, 22, 22, 21, 18, 19, 23
};

char arr_char_1 [] = " !\"#$%&()*+,-./01234567";
char arr_char_2 [] = "89:;<=>?@ABCDEFGHIJKLM";
char arr_char_3 [] = "NOPQRSTUVWXYZ[\\]^_`abc";
char arr_char_4 [] = "defghijklmnopqrstuvwxy";
char arr_char_5 [] = "z{|}~АБВГДЕЖЗИЙКЛМНОП";
char arr_char_6 [] = "РСТУФХЦЧШЩЪЫЬЭЮЯаб";
char arr_char_7 [] = "вгдежзийклмнопрстуф";
char arr_char_8 [] = "хцчшщъыьэюя\u0300\u0301\u0302\u0303\u0304\u0305\u0306\u0307\u0308\u0309\u030A\u030B";

char *arr_pointer_char[] = {&arr_char_1[0], &arr_char_2[0], &arr_char_3[0], &arr_char_4[0],
		&arr_char_5[0], &arr_char_6[0], &arr_char_7[0], &arr_char_8[0]};


void write_all_simbols(uint8_t x, uint8_t y){
	for (uint8_t i = 0; i < 8; i++){
		write_text_on_LCD(arr_pointer_char[i],0,i,y == i + 1 ? ( x ? x : 0xFF) : 0);
	}
}

void paint_bar(uint8_t in_mode){
	for(uint8_t i = 0; i < 8; i++){
		write_byte_to_LCD(0, 0); // Младшие 4 бита столбца в формате 0x0Y
		write_byte_to_LCD(0, 0x10 + 0); // Старшие 4 бита столбца в формате 0x1Y
		write_byte_to_LCD(0, 0xb0 + i); // Номер строки в формате 0xbY, где Y от 0 до 8
		//write_byte_to_LCD(0, 0xb0 + i);
		//write_byte_to_LCD(0, 0x00);
		for(uint8_t j = 0; j < 7; j++) {
			if (in_mode == i/2 ){
				write_byte_to_LCD(1, ~G_img.bar[i * 7 + j]);
			} else {
				write_byte_to_LCD(1, G_img.bar[i * 7 + j]);
			}
		}
		write_byte_to_LCD(1, 0xFF);
	}

}

void paint_right_slider(uint8_t position){
	uint64_t mask = 0x000000000000001E;
	if (position < 16){
		mask = mask << position*2;
		mask = mask >> 2;
	} else {
		mask = mask << (position*2 - 2);
	}

	uint64_t first 	= 0x5555555555555555 | mask;
	uint64_t second = 0xAAAAAAAAAAAAAAAA | mask;

	for(uint8_t i = 0; i < 8; i++){
		write_byte_to_LCD(0, 0x0C); // Младшие 4 бита столбца в формате 0x0Y
		write_byte_to_LCD(0, 0x10 + 0x07); // Старшие 4 бита столбца в формате 0x1Y
		write_byte_to_LCD(0, 0xb0 + i); // Номер строки в формате 0xbY, где Y от 0 до 8

		write_byte_to_LCD(1, first >> i*8);
		write_byte_to_LCD(1, second >> i*8);
		write_byte_to_LCD(1, first >> i*8);
		write_byte_to_LCD(1, second >> i*8);
	}
}

void paint_dev(){
	float float_var_1;
	// усиление
	write_text_on_LCD("G", 0, 0, defNoInversion);
	write_float(&pre_amp_gain[ind_gain_1], 8, 0, 3, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD("x", 47, 0, defNoInversion);
	write_float(&post_amp_gain[ind_gain_2], 52, 0, 2, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD("=", 82, 0, defNoInversion);
	float_var_1 = post_amp_gain[ind_gain_2] * pre_amp_gain[ind_gain_1];
	write_float(&float_var_1, 85, 0, 4, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD("ADC_F:",0,1,0);
	write_uint16_t_to_dec_on_LCD(filtered_ADC,40,1,0,0);
	write_text_on_LCD("ADC_R:",0,2,0);
	write_uint16_t_to_dec_on_LCD(raw_ADC[filter_incr],40,2,0,0);
	write_text_on_LCD("0%:",0,3,0);
	write_uint16_t_to_dec_on_LCD(darck_curent_ADC,40,3,0,0);
	write_text_on_LCD("100%:",0,4,0);
	write_uint16_t_to_dec_on_LCD(full_curent_ADC,40,4,0,0);
	write_text_on_LCD("T:",0,5,0);
	write_float(&persent, 10, 5, 3, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD("T:",0,6,0);
	write_float(&persent, 10, 6, 3, 2, defNoInversion, defHideFracZeros);
	write_text_on_LCD("A:",0,7,0);
	write_float(&optical, 10, 7, 1, 3, defNoInversion, defHideIntZeros|defHideFracZeros);
	// значение ацп
}

void paint_menu_opt(){
	paint_dop_data();
	//write_uint16_t_to_dec_on_LCD(filtered_ADC,40,0,0,0);
	write_text_on_LCD("Оптическая плотность",11,0,0);
	//write_8x16_numbers_on_LCD("       ", 33, 4, defNoInversion);
	write_float(&optical, 27, 3, 2, 3, defNoInversion, defHideIntZeros|defHideFracZeros|defUse8x16);
	paint_bar(0);
}

void paint_menu_persent(){
	paint_dop_data();
	//write_uint16_t_to_dec_on_LCD(filtered_ADC,40,0,0,0);
	write_text_on_LCD("Пропускание",35,0,0);
	//write_8x16_numbers_on_LCD("      ", 30, 4, defNoInversion);
	write_float(&persent, 30, 3, 3, 1, defNoInversion, defHideIntZeros|defHideFracZeros|defUse8x16);
	write_text_on_LCD("%", LCD_vars.last_x, LCD_vars.last_y , 0);
	paint_bar(1);

}

void paint_menu_conc(){
	//float f = 12.0;
	uint8_t uint = 0;
	paint_bar(2);
	write_text_on_LCD("Концентрация",32,0,0);
	uint = write_text_on_LCD(conc_param.name, 32, 1, 0);
	write_text_on_LCD("                                  ",8,1,0);
	write_text_on_LCD(conc_param.name,68 - uint / 2,1,0);
	//write_text_on_LCD("                                  ",LCD_vars.last_x, LCD_vars.last_y,0);
	//write_8x16_numbers_on_LCD("      ", 10, 4, defNoInversion);
	write_float(&concetration, 10, 3, 4, 3, defNoInversion, defUse8x16|defHideIntZeros|defHideFracZeros);
	//write_float(&concetration, 10, 4, 4, 2, defNoInversion, defHideIntZeros|defUse8x16);
	uint = write_text_on_LCD(conc_param.units, 50, 5, 0);
	write_text_on_LCD("                                  ",8, 5, 0);
	write_text_on_LCD(conc_param.units, 68 - uint / 2, 5, 0);
	write_uint16_t_to_dec_on_LCD(conc_param.wavelenght, 9, 7, 0, 1);
	write_text_on_LCD("нм",LCD_vars.last_x, LCD_vars.last_y, 0);
	write_text_on_LCD("#", 103, LCD_vars.last_y, 0);
	write_uint16_t_to_dec_on_LCD(conc_param.preset_index + 1, LCD_vars.last_x, LCD_vars.last_y, 0, 1);
	write_text_on_LCD("     ", LCD_vars.last_x, LCD_vars.last_y, 0);
	paint_right_slider(conc_param.preset_index);
}

void paint_dop_data(){
	write_text_on_LCD("F:",15,1,0);
	write_uint16_t_to_dec_on_LCD(filtered_ADC, LCD_vars.last_x, LCD_vars.last_y,0,0);
	write_text_on_LCD("0%:",60,1,0);
	write_uint16_t_to_dec_on_LCD(darck_curent_ADC, 90, LCD_vars.last_y,0,0);
	write_text_on_LCD("100%:",60,2,0);
	write_uint16_t_to_dec_on_LCD(full_curent_ADC, 90, LCD_vars.last_y,0,0);
	//write_text_on_LCD("g1:",15,1,0);
	float f = post_amp_gain[ind_gain_2] * pre_amp_gain[ind_gain_1];
	write_float(&pre_amp_gain[ind_gain_1], 9, 6, 3, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD(" *",LCD_vars.last_x, LCD_vars.last_y,0);
	write_float(&post_amp_gain[ind_gain_2], LCD_vars.last_x, LCD_vars.last_y, 2, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD(" =",LCD_vars.last_x, LCD_vars.last_y,0);
	write_float(&f, LCD_vars.last_x, LCD_vars.last_y, 4, 1, defNoInversion, defHideFracZeros);
	write_text_on_LCD("     ",LCD_vars.last_x, LCD_vars.last_y,0);
	write_u16_bin_to_LCD(raw_ADC[filter_incr], 15, 7, defNoInversion);

}

void paint_menu_conc_set(uint8_t chose_line, uint8_t sub_chose_line){
	char var_char[defSizeOfNameCharArray];
	paint_bar(3);
	write_text_on_LCD("Номер пресета:              ",10,0,0);
	write_uint16_t_to_dec_on_LCD(conc_param.preset_index + 1, 90, LCD_vars.last_y,
			chose_line == 0 ? (sub_chose_line ? sub_chose_line + 3 : 0xFF) : 0, 0);

	write_text_on_LCD("Длинна волны:               ",9,1,0);
	write_uint16_t_to_dec_on_LCD(conc_param.wavelenght, 90, LCD_vars.last_y,
			chose_line == 1 ? (sub_chose_line ? sub_chose_line + 1 : 0xFF) : 0, 0);

	write_text_on_LCD("Имя:\"                      ",10,2,0);
	char_fill_out_spaces(conc_param.name, var_char);
	write_text_on_LCD(var_char, 40, LCD_vars.last_y,
			chose_line == 2 ? (sub_chose_line ? sub_chose_line : 0xFF) : 0);
	write_text_on_LCD("\"",LCD_vars.last_x + 1,LCD_vars.last_y,0);

	write_text_on_LCD("Ед.",10,3,0);
	write_text_on_LCD(":\"                        ",32,3,0);
	char_fill_out_spaces(conc_param.units, var_char);
	write_text_on_LCD(var_char, 40, LCD_vars.last_y,
			chose_line == 3 ? (sub_chose_line ? sub_chose_line : 0xFF) : 0);
	write_text_on_LCD("\"",LCD_vars.last_x + 1,LCD_vars.last_y,0);

	write_text_on_LCD("Функция градуировки",9,4,0);
	write_text_on_LCD(conc_param.function_type ? "Ax=Cx*K+B" : "Cx=Ax*K+B",45,5,chose_line == 4 ? 0xFF : 0);

	write_text_on_LCD("K=",10,6,0);
	write_float(&conc_param.f_coef_K, LCD_vars.last_x, LCD_vars.last_y, 3, 4,
			chose_line == 5 ? (sub_chose_line ? (sub_chose_line > 3 ? sub_chose_line + 1 : sub_chose_line) + 1 : 0xFF) : 0, 0);
	write_text_on_LCD("  ",LCD_vars.last_x, LCD_vars.last_y,0); // затирка хвоста прошлого значения

	write_text_on_LCD("B=",10,7,0);
	write_float(&conc_param.f_coef_B, LCD_vars.last_x, LCD_vars.last_y, 3, 4,
			chose_line == 6 ? (sub_chose_line ? (sub_chose_line > 3 ? sub_chose_line + 1 : sub_chose_line) + 1 : 0xFF) : 0, 0);
	write_text_on_LCD("  ",LCD_vars.last_x, LCD_vars.last_y,0); // затирка хвоста прошлого значения
}

void paint_box(uint8_t l, uint8_t h, uint8_t x, uint8_t y){
	//send_comand_to_LCD(0x10);
	//send_comand_to_LCD(0x0F);
	//send_comand_to_LCD(0xb2);

	// верхняя строка
	write_byte_to_LCD(0, 0x10 + (x >> 4)); // Старшие 4 бита столбца в формате 0x1Y
	write_byte_to_LCD(0, 0x00 + (x & 0x0F)); // Младшие 4 бита столбца в формате 0x0Y
	write_byte_to_LCD(0, 0xb0 + y); // Номер строки в формате 0xbY, где Y от 0 до 8
	// верхний левый угол
	write_byte_to_LCD(1, 0x00);
	write_byte_to_LCD(1, 0x00);
	write_byte_to_LCD(1, 0xFC);
	// верхняя линия
	for (uint8_t j = 0; j < l - 6; j ++){
		write_byte_to_LCD(1, 0x04);
	}
	// верхний правый угол угол
	write_byte_to_LCD(1, 0xFC);
	write_byte_to_LCD(1, 0x00);
	write_byte_to_LCD(1, 0x00);

	// n строка
	for (uint8_t i = 0; i < h - 2; i++){
		write_byte_to_LCD(0, 0x10 + (x >> 4)); // Старшие 4 бита столбца в формате 0x1Y
		write_byte_to_LCD(0, 0x00 + (x & 0x0F)); // Младшие 4 бита столбца в формате 0x0Y
		write_byte_to_LCD(0, 0xb0 + y + i + 1); // Номер строки в формате 0xbY, где Y от 0 до 8
		// левая сторона
		write_byte_to_LCD(1, 0x00);
		write_byte_to_LCD(1, 0x00);
		write_byte_to_LCD(1, 0xFF);
		// затирка строки
		for (uint8_t j = 0; j < l - 6; j ++){
			write_byte_to_LCD(1, 0x00);
		}
		// правая сторона
		write_byte_to_LCD(1, 0xFF);
		write_byte_to_LCD(1, 0x00);
		write_byte_to_LCD(1, 0x00);
	}

	//нижняя строка
	write_byte_to_LCD(0, 0x10 + (x >> 4)); // Старшие 4 бита столбца в формате 0x1Y
	write_byte_to_LCD(0, 0x00 + (x & 0x0F)); // Младшие 4 бита столбца в формате 0x0Y
	write_byte_to_LCD(0, 0xb0 + y + h - 1); // Номер строки в формате 0xbY, где Y от 0 до 8
	// левый нижний угол
	write_byte_to_LCD(1, 0x00);
	write_byte_to_LCD(1, 0x00);
	write_byte_to_LCD(1, 0x3F);
	// нижняя линия
	for (uint8_t j = 0; j < l - 6; j ++){
		write_byte_to_LCD(1, 0x20);
	}
	//	правый нижний угол
	write_byte_to_LCD(1, 0x3F);
	write_byte_to_LCD(1, 0x00);
	write_byte_to_LCD(1, 0x00);
}

void paint_sign_darck_curent(){
	paint_box(100,4,15,2);
	write_text_on_LCD("Внесение", 43, 3, 0);
	write_text_on_LCD("темнового тока", 25, 4 ,0);
}

void paint_sign_full_curent(){
	paint_box(120,4,8,2);
	write_text_on_LCD("Внесение", 43, 3, 0);
	write_text_on_LCD("образца сравнения", 18, 4 ,0);
}


void paint_float_test16(uint8_t list_nomber){
	list_nomber = list_nomber > 7 ? 7 : list_nomber;
	float f[8]={1.1, 1.01, 10.1, 1.001,
			10.01, 100.1, 0000.0, 0.0000};
	write_float(&f[list_nomber], 0, 0, 3, 3, defNoInversion, 0|defUse8x16);
	write_float(&f[list_nomber], 0, 2, 3, 3, defNoInversion, defHideIntZeros|defUse8x16);
	write_float(&f[list_nomber], 0, 4, 3, 3, defNoInversion, defHideFracZeros|defUse8x16);
	write_float(&f[list_nomber], 0, 6, 3, 3, defNoInversion, defHideIntZeros|defHideFracZeros|defUse8x16);
	/*
	write_float(&f[list_nomber], 0, 4, 2, 2, defNoInversion, 0);
	write_float(&f[list_nomber], 0, 5, 2, 2, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 0, 6, 2, 2, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 0, 7, 2, 2, defNoInversion, defHideIntZeros|defHideFracZeros);
	write_float(&f[list_nomber], 60, 0, 3, 3, defNoInversion, 0);
	write_float(&f[list_nomber], 60, 1, 3, 3, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 60, 2, 3, 3, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 60, 3, 3, 3, defNoInversion, defHideIntZeros|defHideFracZeros);
	write_float(&f[list_nomber], 60, 4, 4, 4, defNoInversion, 0);
	write_float(&f[list_nomber], 60, 5, 4, 4, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 60, 6, 4, 4, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 60, 7, 4, 4, defNoInversion, defHideIntZeros|defHideFracZeros);
	*/
}

void paint_float_test(uint8_t list_nomber){
	list_nomber = list_nomber > 7 ? 7 : list_nomber;
	float f[8]={1.1, 1.01, 10.1, 1.001,
			10.01, 100.1, 0000.0, 0.0000};
	write_float(&f[list_nomber], 0, 0, 1, 1, defNoInversion, 0);
	write_float(&f[list_nomber], 0, 1, 1, 1, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 0, 2, 1, 1, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 0, 3, 1, 1, defNoInversion, defHideIntZeros|defHideFracZeros);
	write_float(&f[list_nomber], 0, 4, 2, 2, defNoInversion, 0);
	write_float(&f[list_nomber], 0, 5, 2, 2, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 0, 6, 2, 2, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 0, 7, 2, 2, defNoInversion, defHideIntZeros|defHideFracZeros);
	write_float(&f[list_nomber], 60, 0, 3, 3, defNoInversion, 0);
	write_float(&f[list_nomber], 60, 1, 3, 3, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 60, 2, 3, 3, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 60, 3, 3, 3, defNoInversion, defHideIntZeros|defHideFracZeros);
	write_float(&f[list_nomber], 60, 4, 4, 4, defNoInversion, 0);
	write_float(&f[list_nomber], 60, 5, 4, 4, defNoInversion, defHideIntZeros);
	write_float(&f[list_nomber], 60, 6, 4, 4, defNoInversion, defHideFracZeros);
	write_float(&f[list_nomber], 60, 7, 4, 4, defNoInversion, defHideIntZeros|defHideFracZeros);
}
