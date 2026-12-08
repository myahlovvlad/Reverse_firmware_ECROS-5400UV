/*
 * paint.h
 *
 *  Created on: 28 июл. 2026 г.
 *      Author: krasnyansky
 */

#ifndef PAINT_H_
#define PAINT_H_
#include "LCD.h"

void write_all_simbols(uint8_t x, uint8_t y);
void paint_bar(uint8_t);
void paint_right_slider(uint8_t position);
void paint_dev();
void paint_menu_opt();
void paint_menu_persent();
void paint_menu_conc();
void paint_dop_data();
void paint_float_test(uint8_t list_nomber);
void paint_float_test16(uint8_t list_nomber);
void paint_menu_conc_set(uint8_t chose_line, uint8_t sub_chose_line);
void paint_box(uint8_t l, uint8_t h, uint8_t x, uint8_t y);
void paint_sign_darck_curent();
void paint_sign_full_curent();

#endif /* PAINT_H_ */

