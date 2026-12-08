/*
 * multiplexor.h
 *
 *  Created on: 14 авг. 2026 г.
 *      Author: krasnyansky
 */

#ifndef MULTIPLEXOR_H_
#define MULTIPLEXOR_H_

#include "main.h"

#define defMaxFilterRange 1000
//#define defMaxFilterRange 250

void set_shift_port(uint8_t data_in);
void set_pred_ampl(uint8_t coef_index);
void set_post_ampl(uint8_t coef_index);
uint16_t get_ADC_data(void);
void calculate_persent_and_opt(void);

#endif /* MULTIPLEXOR_H_ */
