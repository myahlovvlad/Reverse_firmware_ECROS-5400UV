/*
 * multiplexor.c
 *
 *  Created on: 14 авг. 2026 г.
 *      Author: krasnyansky
 */

#include "multiplexor.h"
#include "main.h"
#include <math.h>
#include "eeprom.h"
#include "master.h"

uint16_t raw_ADC[defMaxFilterRange];	//	массив неотфильтрованных значений АЦП
uint16_t filter_incr = 0;	//	индекс последнего записанного значения АЦП
uint64_t filt_acc = 0;		//	служебная переменная с для расчёта фильтра
uint16_t filtered_ADC = 0;	//	отфильтрованное значение АЦП, для общуго пользования
#ifdef defSettingsUseOnlyOneAmp
float pre_amp_gain[8] = {	//  массив примерных значений усиления предусилителя
		2.0, 3.0, 4.5, 6.75, 10.13, 15.19, 22.78, 34.17};
#else
float pre_amp_gain[8] = {	//  массив примерных значений усиления предусилителя
		1.0, 10.0, 22.0, 200.0, 99.0, 99.0, 99.0, 99.0};
#endif
float post_amp_gain[8] = {	//  массив примерных значений усиления постусилителя
		1.0, 1.8, 3.6, 7.1, 13.6, 25.2, 43.8, 73.6};
uint8_t ind_gain_1 = 0;	//	индекс усиления 1го усилителя
uint8_t ind_gain_2 = 0; //	индекс усиления 2го усилителя
uint8_t ampl_set_reg = 0;	//	переменная, дублирующая порты вывода сдвигового регистра]
uint16_t darck_curent_ADC = 20;	//	ячейка темнового тока
uint16_t full_curent_ADC = 25000;	//	ячейка тока сравнения
float persent = 0;	// расчитанное пропускание в процентах
float optical = 0;	// расчитанная оптическая плотность
float concetration = 0; // расчитанная концентрация
extern conc_record conc_param;

void set_shift_port(uint8_t data_in){
	HAL_GPIO_WritePin(ST_CP_GPIO_Port, ST_CP_Pin, 0);
	HAL_GPIO_WritePin(SH_CP_GPIO_Port, SH_CP_Pin, 0);
	HAL_GPIO_WritePin(DS_GPIO_Port, DS_Pin, 0);
	for (uint8_t i = 0; i < 8; i ++){
		HAL_GPIO_WritePin(DS_GPIO_Port, DS_Pin, data_in & 0x80);
		HAL_GPIO_WritePin(SH_CP_GPIO_Port, SH_CP_Pin, 1);
		data_in = data_in << 1;
		HAL_GPIO_WritePin(SH_CP_GPIO_Port, SH_CP_Pin, 0);
		HAL_GPIO_WritePin(DS_GPIO_Port, DS_Pin, 0);
	}
	HAL_GPIO_WritePin(ST_CP_GPIO_Port, ST_CP_Pin, 1);
	HAL_GPIO_WritePin(ST_CP_GPIO_Port, ST_CP_Pin, 0);
}

// принимает индекс коэф усиления от 0 до 7 предусилителя
// и отправляет на сдвиговый регистр
void set_pred_ampl(uint8_t coef_index){
	ampl_set_reg = (coef_index & 0x07) + (ampl_set_reg & 0x38);
	set_shift_port(ampl_set_reg);
}

// принимает индекс коэф усиления от 0 до 7 постусилителя
// и отправляет на сдвиговый регистр
void set_post_ampl(uint8_t coef_index){
	ampl_set_reg = ((coef_index << 3) & 0x38) + (ampl_set_reg & 0x07);
	set_shift_port(ampl_set_reg);
}

void delay(uint16_t in){
	for (uint16_t i = 0; i < in; i++){
	}
};

uint16_t get_ADC_data(void){
	//3-Wire CS Mode
	uint16_t buffer = 0;
	HAL_GPIO_WritePin(ADC_NCS_GPIO_Port, ADC_NCS_Pin, 1);
	HAL_GPIO_WritePin(ADC_CONV_GPIO_Port, ADC_CONV_Pin, 1); // начало измерения
	// пауза 0,5..8,8 мкс
	for (uint8_t i = 0; i < 255; i++){}

	for (uint8_t i = 0; i < 6; i++){
		HAL_GPIO_WritePin(ADC_CLK_GPIO_Port, ADC_CLK_Pin, 1); // CLK вверх
		HAL_GPIO_WritePin(ADC_CLK_GPIO_Port, ADC_CLK_Pin, 0); // CLK вниз
	}
	HAL_GPIO_WritePin(ADC_NCS_GPIO_Port, ADC_NCS_Pin, 0);
	for (uint8_t i = 0; i < 255; i++){}

	for (uint8_t i = 0; i < 15; i++){
		HAL_GPIO_WritePin(ADC_CLK_GPIO_Port, ADC_CLK_Pin, 1); // CLK вверх
		if(HAL_GPIO_ReadPin(ADC_DOUT_GPIO_Port, ADC_DOUT_Pin)){
			buffer++;
		}
		buffer = buffer << 1;
		HAL_GPIO_WritePin(ADC_CLK_GPIO_Port, ADC_CLK_Pin, 0); // CLK вниз
	}
	HAL_GPIO_WritePin(ADC_CLK_GPIO_Port, ADC_CLK_Pin, 1); // CLK вверх
	if(HAL_GPIO_ReadPin(ADC_DOUT_GPIO_Port, ADC_DOUT_Pin)){
		buffer++;
	}
	HAL_GPIO_WritePin(ADC_CLK_GPIO_Port, ADC_CLK_Pin, 0); // CLK вниз
	HAL_GPIO_WritePin(ADC_CONV_GPIO_Port, ADC_CONV_Pin, 0); // конец измерения
	return buffer;
}

void calculate_persent_and_opt(void){
	float real_full_curent = full_curent_ADC - darck_curent_ADC;
	float real_mejured_curent = ((int32_t)filtered_ADC - darck_curent_ADC) >= 0 ? filtered_ADC - darck_curent_ADC : 0;
	persent = (real_mejured_curent / real_full_curent) * 100;
	persent = persent > 200 ? 200 : persent;
	persent = persent < 0.0001 ? 0.0001 : persent;
	optical = (float)log10(real_full_curent / real_mejured_curent);
	optical = optical < -0.3 ? -0.3 : optical;
	optical = optical > 3 ? 3 : optical;
	concetration = optical * conc_param.f_coef_K;
	if (conc_param.preset_index != 0)
		concetration = (concetration + conc_param.f_coef_B) * conc_param.ui_multiplier;
	concetration = concetration > 9999.999 ? 9999.999 : concetration;
	concetration = concetration < -9999.999 ? -9999.999 : concetration;
}
