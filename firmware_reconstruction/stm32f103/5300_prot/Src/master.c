/*
 * master.c
 *
 *  Created on: 27 июл. 2026 г.
 *      Author: krasnyansky
 */

#include "stm32f1xx_hal.h"
#include "master.h"
#include "LCD.h"
#include "paint.h"
#include "multiplexor.h"
#include "eeprom.h"
#include "pc_protocol.h"
#include "v5300_display.h"

#include <math.h>
#include <string.h>

extern TIM_HandleTypeDef htim1;
extern TIM_HandleTypeDef htim2;
extern uint16_t raw_ADC[];
extern uint16_t filter_incr;
extern uint64_t filt_acc;
extern uint16_t filtered_ADC;
extern uint8_t ind_gain_1;
extern uint8_t ind_gain_2;
extern float persent;	// расчитанное пропускание в процентах
extern float optical;	// расчитанная оптическая плотность
extern float concetration;
extern uint16_t darck_curent_ADC;	//	ячейка темнового тока
extern uint16_t full_curent_ADC;	//	ячейка тока сравнения
extern conc_record conc_param;
extern char *arr_pointer_char[];
extern const uint8_t arr_size[8];
extern uint8_t button_status;	// бит опущенной кновки
extern uint16_t play_note_frequency;	// частота воспроизведения звука
extern uint16_t play_note_cycles;	//переменная продолжительности воспроизведения звука в мС
extern uint16_t button_cool_down_counter;	// переменная для предотвращения двойного нажатия кнопок

volatile uint16_t debag_var = 0;


uint8_t menu_state = 0;	// состояние меню
uint8_t preset_index = 0; // индекс текущего пресета концентрации

enum {
    LAST_PROFILE = 24,
    MAX_REPLICATES = 9,
    FIRST_WAVELENGTH = 320,
    LAST_WAVELENGTH = 1100,
    DEFAULT_PANEL_CODE = 86,
};

static const uint8_t edit_cells[][2] = {
    {0, 0}, {0, 15}, {0, 16}, {0, 17}, {0, 18},
    {2, 3}, {2, 4}, {2, 5}, {2, 6}, {2, 8}, {2, 9}, {2, 10}, {2, 11},
    {2, 16}, {2, 17}, {2, 18},
    {3, 3}, {3, 4}, {3, 5}, {3, 6}, {3, 8}, {3, 9}, {3, 10}, {3, 11},
    {3, 16}, {3, 17}, {3, 18}, {4, 7}, {4, 9}, {4, 10}, {4, 11}, {4, 16},
};

static v5300_screen_state screen;
static conc_record original_curve;
static uint8_t code_digit;
static uint8_t code_entry;
static uint8_t edit_cell;
static uint8_t dark_calibration;
static double concentration_results[MAX_REPLICATES];

static uint8_t take_button(void)
{
    uint32_t masks = __get_PRIMASK();
    __disable_irq();
    uint8_t key = button_status;
    button_status = 0;
    __set_PRIMASK(masks);
    if (key >= defButtonHoldMode) {
        key >>= 4;
    }
    return key;
}

static void clear_series(void)
{
    screen.result_count = 0;
    screen.mean_concentration = 0;
    screen.relative_stddev = 0;
}

static void select_curve(uint8_t slot)
{
    if (slot > LAST_PROFILE) slot = 0;
    eeprom_read_conc_record(&conc_param, slot);
    conc_param.preset_index = slot;
    preset_index = slot;
    clear_series();
}

static void cancel_edit(void)
{
    if (edit_cell) {
        conc_param = original_curve;
    }
    code_digit = code_entry = edit_cell = 0;
}

static int edit_integer(int value, unsigned power, int delta, int minimum, int maximum)
{
    int step = 1;
    while (power--) step *= 10;
    int digit = value / step % 10;
    for (unsigned attempt = 0; attempt < 9; ++attempt) {
        int next_digit = (digit + delta + 10) % 10;
        value += (next_digit - digit) * step;
        digit = next_digit;
        if (value >= minimum && value <= maximum) return value;
    }
    return value + (((digit + delta + 10) % 10) - digit) * step;
}

static float edit_float(float value, unsigned power, unsigned scale, int delta, int max)
{
    int scaled = (int)(fabsf(value) * scale + 0.5f);
    return copysignf((float)edit_integer(scaled, power, delta, 0, max) / scale, value);
}

static void step_edit(int delta)
{
    if (edit_cell < 5) {
        conc_param.wavelenght = (uint16_t)edit_integer(conc_param.wavelenght, 4U - edit_cell, delta,
                                                     FIRST_WAVELENGTH, LAST_WAVELENGTH);
    } else if (edit_cell == 5) {
        conc_param.f_coef_K = -conc_param.f_coef_K;
    } else if (edit_cell <= 12) {
        conc_param.f_coef_K = edit_float(conc_param.f_coef_K, 12U - edit_cell, 10000, delta, 9999999);
    } else if (edit_cell <= 15) {
        conc_param.ui_path_mm = (uint16_t)edit_integer(conc_param.ui_path_mm, 15U - edit_cell,
                                                      delta, 1, 255);
    } else if (edit_cell == 16) {
        conc_param.f_coef_B = -conc_param.f_coef_B;
    } else if (edit_cell <= 23) {
        conc_param.f_coef_B = edit_float(conc_param.f_coef_B, 23U - edit_cell, 10000, delta, 9999999);
    } else if (edit_cell <= 26) {
        conc_param.ui_multiplier = (float)edit_integer((int)conc_param.ui_multiplier,
                                                       26U - edit_cell, delta, 1, 255);
    } else if (edit_cell <= 30) {
        conc_param.ui_absorbance_max = edit_float(conc_param.ui_absorbance_max,
                                                 30U - edit_cell, 1000, delta, 3000);
    } else {
        conc_param.ui_replicates = (uint8_t)edit_integer(conc_param.ui_replicates, 0,
                                                         delta, 1, MAX_REPLICATES);
    }
}

static void handle_curve_keys(uint8_t key)
{
    if (key == defButtonEnter) {
        if (edit_cell) {
            unsigned last = conc_param.preset_index ? 31 : 12;
            if (edit_cell < last) {
                ++edit_cell;
            } else if ((conc_param.f_coef_K != original_curve.f_coef_K ||
                        conc_param.f_coef_B != original_curve.f_coef_B ||
                        conc_param.wavelenght != original_curve.wavelenght ||
                        conc_param.ui_path_mm != original_curve.ui_path_mm ||
                        conc_param.ui_multiplier != original_curve.ui_multiplier ||
                        conc_param.ui_absorbance_max != original_curve.ui_absorbance_max ||
                        conc_param.ui_replicates != original_curve.ui_replicates) &&
                       !eeprom_store_conc_record(&conc_param, conc_param.preset_index)) {
                play_note(defRe, defNoteTime);
            } else {
                edit_cell = 0;
            }
        } else if (code_digit < 2) {
            ++code_digit;
        } else {
            unsigned expected = conc_param.ui_code ? conc_param.ui_code : DEFAULT_PANEL_CODE;
            if (code_entry == expected) {
                original_curve = conc_param;
                edit_cell = conc_param.preset_index ? 1 : 5;
            }
            code_digit = code_entry = 0;
        }
    } else if (key == defButtonUp || key == defButtonDown) {
        int delta = key == defButtonUp ? 1 : -1;
        if (edit_cell) {
            step_edit(delta);
        } else if (code_digit) {
            code_entry = (uint8_t)edit_integer(code_entry, 2U - code_digit, delta, 0, 99);
        } else {
            int slot = ((int)conc_param.preset_index - delta + LAST_PROFILE + 1) % (LAST_PROFILE + 1);
            select_curve((uint8_t)slot);
            eeprom_write_8bit(defPresetIndexAdress, (uint8_t)slot);
        }
    }
}

static void record_concentration(void)
{
    if (screen.result_count >= conc_param.ui_replicates ||
        screen.result_count >= MAX_REPLICATES) {
        clear_series();
        return;
    }
    if (!isfinite(optical) || !isfinite(concetration)) return;
    unsigned index = screen.result_count;
    unsigned cell = index % V5300_VISIBLE_RESULTS;
    concentration_results[index] = concetration;
    screen.measured_absorbance[cell] = optical;
    screen.measured_concentration[cell] = concetration;
    ++screen.result_count;
    if (screen.result_count == conc_param.ui_replicates) {
        double sum = 0;
        for (unsigned i = 0; i < screen.result_count; ++i) {
            sum += concentration_results[i];
        }
        double mean = sum / screen.result_count;
        double variance = 0;
        for (unsigned i = 0; i < screen.result_count; ++i) {
            double residual = concentration_results[i] - mean;
            variance += residual * residual;
        }
        screen.mean_concentration = mean;
        if (screen.result_count > 1 && mean != 0) {
            screen.relative_stddev = sqrt(variance / (screen.result_count - 1)) * 100 / fabs(mean);
        }
    }
    pc_protocol_print_measurement(true);
}

static void handle_panel_key(uint8_t key)
{
    if (key == defButtonMode) {
        cancel_edit();
        clear_series();
        menu_state = menu_state == defMenuConcSet ? defMenuOpt : menu_state + 1;
    } else if (menu_state == defMenuConcSet) {
        handle_curve_keys(key);
    } else if (key == defButtonEnter) {
        if (menu_state == defMenuConc && conc_param.preset_index) {
            record_concentration();
        } else {
            pc_protocol_print_measurement(menu_state == defMenuConc);
        }
    } else if (key == defButtonUp || key == defButtonDown) {
        dark_calibration = key == defButtonUp;
        if (dark_calibration) {
            paint_sign_darck_curent();
            pc_protocol_reset_dark();
        } else {
            paint_sign_full_curent();
            pc_protocol_rezero();
        }
        dark_calibration = 0;
        clear_series();
    }
}

static void refresh_screen(bool remote, uint32_t now)
{
    static uint8_t last[V5300_LCD_BYTES];
    static uint8_t next[V5300_LCD_BYTES];
    static bool valid;
    static uint32_t last_update;
    if (valid && now - last_update < 100) return;
    last_update = now;
    screen.screen = remote ? V5300_SCREEN_PC : (v5300_screen)menu_state;
    screen.profile = conc_param.preset_index;
    screen.wavelength = conc_param.wavelenght;
    screen.path_length = conc_param.ui_path_mm;
    screen.replicates = conc_param.ui_replicates;
    screen.slope = conc_param.f_coef_K;
    screen.intercept = conc_param.f_coef_B;
    screen.multiplier = conc_param.ui_multiplier;
    screen.max_absorbance = conc_param.ui_absorbance_max;
    screen.absorbance = optical;
    screen.transmittance = persent;
    screen.concentration = concetration;
    screen.code = code_entry;
    screen.cursor_visible = (edit_cell || code_digit) && (now % 600 < 300);
    if (edit_cell) {
        screen.cursor_row = edit_cells[edit_cell][0];
        screen.cursor_column = edit_cells[edit_cell][1] - 1;
    } else {
        screen.cursor_row = 0;
        screen.cursor_column = code_digit == 1 ? 8 : 9;
    }
    v5300_render(next, &screen);
    if (!valid || memcmp(last, next, sizeof(last))) {
        for (unsigned page = 0; page < 8; ++page) {
            write_byte_to_LCD(0, (uint8_t)(0xB0 + page));
            write_byte_to_LCD(0, 0x10);
            write_byte_to_LCD(0, 0x00);
            for (unsigned col = 0; col < V5300_LCD_WIDTH; ++col) {
                write_byte_to_LCD(1, next[page * V5300_LCD_WIDTH + col]);
            }
        }
        memcpy(last, next, sizeof(last));
        valid = true;
    }
}


void loop(){
	for(uint16_t i = 0; i < defMaxFilterRange; i++){
		raw_ADC[i] = 0;
	}

	ini_LCD();
	clear_LCD(0x00);

	set_pred_ampl(ind_gain_1);
	set_post_ampl(ind_gain_2);
	HAL_Delay(1000);
	HAL_TIM_Base_Start_IT(&htim1);
	//paint_bar(0);
	//write_all_simbols();
/*
	write_uint16_t_to_dec_on_LCD(65535,0,0,1,0);
	write_uint16_t_to_dec_on_LCD( 5535,0,1,2,0);
	write_uint16_t_to_dec_on_LCD(  535,0,2,2,0);
	write_uint16_t_to_dec_on_LCD(   35,0,3,2,0);
	write_uint16_t_to_dec_on_LCD(    5,0,4,2,0);
	write_uint16_t_to_dec_on_LCD(    0,0,4,2,0);

	write_uint16_t_to_dec_on_LCD(65535,50,0,1,1);
	write_uint16_t_to_dec_on_LCD( 5535,50,1,2,1);
	write_uint16_t_to_dec_on_LCD(  535,50,2,3,1);
	write_uint16_t_to_dec_on_LCD(   35,50,3,4,1);
	write_uint16_t_to_dec_on_LCD(    0,50,4,5,1);
*/
/*
	float f = 83.00;
	write_float(&f, 0, 0, 3, 1, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 0, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.04;
	write_float(&f, 0, 1, 3, 1, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 1, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.05;
	write_float(&f, 0, 2, 3, 1, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 2, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.10;
	write_float(&f, 0, 3, 3, 1, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 3, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.14;
	write_float(&f, 0, 4, 3, 1, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 4, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.15;
	write_float(&f, 0, 5, 3, 1, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 5, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.01;
	write_float(&f, 0, 6, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 6, 3, 3, defNoInversion, defHideIntZeros | defHideFracZeros);
	f = 83.05;
	write_float(&f, 0, 7, 3, 2, defNoInversion, defHideIntZeros | defHideFracZeros);
	write_float(&f, 50, 7, 3, 3, defNoInversion, defHideIntZeros | defHideFracZeros);
	//write_text_on_LCD("hello",0,0,0);
	//write_text_on_LCD("ntrcn",0,1,0);
	//write_8x16_numbers_on_LCD("-123,567 890",0,1,0);
	//set_shift_port(0x55);
*/
	//set_shift_port(0x09);
#ifdef defSettingsTestIsOn
	uint8_t counter = 0;
	while(1){
		HAL_Delay(250);
		paint_float_test16(counter);
		if (button_status){
			counter++;
			counter = counter == 8 ? 0 : counter;
			button_status = 0;
			clear_LCD(0x55);
		}
	}


#endif


#ifdef defSettingsDebagIsOn
	while(1){
		HAL_Delay(250);
		calculate_persent_and_opt();
		paint_dev();
		switch (button_status){
			case defButtonMode:		//	кнопка выбора режима
				if (ind_gain_1 == 3){
					ind_gain_1 = 0;
				} else {
					ind_gain_1++;
				}
				set_pred_ampl(ind_gain_1);
				button_status = 0;
				break;
			case defButtonEnter:		//	кнопка ввода
				if (ind_gain_2 == 7){
					ind_gain_2 = 0;
				} else {
					ind_gain_2++;
				}
				set_post_ampl(ind_gain_2);

				button_status = 0;
				break;
			case defButtonZero:		// кнопка ввода темнового тока
				darck_curent_ADC = filtered_ADC;
				button_status = 0;
				break;
			case defButtonHundred:		// кнопка ввода максимума тока
				full_curent_ADC = filtered_ADC;
				button_status = 0;
				break;
			case 0:
				break;
		}
	}
#else

/*
	//uint8_t var2 = 234;
	uint8_t var3 = 231;
	uint8_t var4 = 12;
	uint16_t var41 = 12345;



	uint8_t var7 = 0;
	uint8_t var8 = 0;
	uint16_t var81 = 0;

	uint8_t var9 = 0;
*/
/*
	eeprom_write_8bit(100, var1);
	//HAL_Delay(10);
	eeprom_write_8bit(120, var2);
	//HAL_Delay(10);
	eeprom_write_8bit(140, var3);
	//HAL_Delay(10);
	eeprom_write_8bit(160, var4);
	//HAL_Delay(10);
	eeprom_write_16bit(180, var41);
	//HAL_Delay(10);
	var5 = eeprom_read_8bit(100);
	//HAL_Delay(10);
	var6 = eeprom_read_8bit(120);
	//HAL_Delay(10);
	var7 = eeprom_read_8bit(140);
	//HAL_Delay(10);
	var8 = eeprom_read_8bit(160);
	//HAL_Delay(10);
	var81 = eeprom_read_16bit(180);


	write_uint16_t_to_dec_on_LCD(var5, 0, 0, 0, 1);
	write_uint16_t_to_dec_on_LCD(var6, 0, 1, 0, 1);
	write_uint16_t_to_dec_on_LCD(var7, 0, 2, 0, 1);
	write_uint16_t_to_dec_on_LCD(var8, 0, 3, 0, 1);
	//write_uint16_t_to_dec_on_LCD(var81 >> 8, 0, 4, 0, 1);
	write_uint16_t_to_dec_on_LCD(var81, 0, 4, 0, 1);
	*/
	//eeprom_write_defoult_record();
	/*
	uint8_t var1 = 123;
	uint16_t var2 = 12;
	uint8_t var5[8];
	uint16_t var6[8];

	while(1){
		for (uint8_t i = 0; i < 8; i++){
			// 8 байт чередование запись и чтене
			for (uint8_t j = 0; j < 8; j++){
				eeprom_write_8bit(0x1000 + j, i);
				var1 = eeprom_read_8bit(0x1000 + j);
				write_uint16_t_to_dec_on_LCD(var1, 0, j, 0, 1);
			}
			// 8 байт последовательно запись и чтен
			for (uint8_t j = 0; j < 8; j++){
				eeprom_write_8bit(0x1010 + j, i);
			}
			for (uint8_t j = 0; j < 8; j++){
				var5[j] = eeprom_read_8bit(0x1010 + j);
			}
			for (uint8_t j = 0; j < 8; j++){
				write_uint16_t_to_dec_on_LCD(var5[j], 32, j, 0, 1);
			}
			// 16 байт чередование запись и чтене
			for (uint8_t j = 0; j < 8; j++){
				eeprom_write_16bit(0x1020 + j*2, i + 10000);
				var2 = eeprom_read_16bit(0x1020 + j*2);
				write_uint16_t_to_dec_on_LCD(var2, 64, j, 0, 1);
			}
			// 16 байт последовательно запись и чтен
			for (uint8_t j = 0; j < 8; j++){
				eeprom_write_16bit(0x1030 + j*2, i + 20000);
			}
			for (uint8_t j = 0; j < 8; j++){
				var6[j] = eeprom_read_16bit(0x1030 + j*2);
			}
			for (uint8_t j = 0; j < 8; j++){
				write_uint16_t_to_dec_on_LCD(var6[j], 96, j, 0, 1);
			}

			HAL_Delay(2000);
			clear_LCD(0x00);
		}
	}
*/
    select_curve(eeprom_read_8bit(defPresetIndexAdress));
    // Allow one full acquisition window before using the first sample as the optical reference.
    HAL_Delay(defMaxFilterRange + 20U);
    if (filtered_ADC > darck_curent_ADC) full_curent_ADC = filtered_ADC;
    bool was_remote = false;
    for (;;) {
        pc_protocol_poll();
        bool remote = pc_protocol_connected();
        if (remote != was_remote) {
            cancel_edit();
            clear_series();
            if (!remote) {
                select_curve(0);
                menu_state = defMenuOpt;
            }
            was_remote = remote;
        }
        uint8_t key = take_button();
        calculate_persent_and_opt();
        if (!remote && key) {
            play_note(defDo, defNoteTime);
            handle_panel_key(key);
            calculate_persent_and_opt();
        }
        refresh_screen(remote, HAL_GetTick());
        HAL_Delay(2);
    }

#endif
}



void play_note_blocking(uint16_t NOTE, uint16_t TIME){
	TIM2->ARR = NOTE;
	TIM2->CCR1 = NOTE/2;
	HAL_TIM_PWM_Start_IT(&htim2, TIM_CHANNEL_1);
	HAL_Delay(TIME);
	HAL_TIM_PWM_Stop_IT(&htim2, TIM_CHANNEL_1);
}

void play_note(uint16_t NOTE, uint16_t TIME){
	play_note_frequency = NOTE;
	play_note_cycles = TIME;
}



//	eeprom_write_8bit(defPresetIndexAdress, conc_param.preset_index);
//	conc_param.preset_index = eeprom_read_8bit(defPresetIndexAdress);
//	eeprom_write_conc_record(&conc_param, conc_param.preset_index);
//	eeprom_read_conc_record(&conc_param, conc_param.preset_index);

void menu_conc_set(){
	uint8_t EXIT = 0;
	uint8_t chose_line = 0;
	uint8_t	sub_chose_line = 0;
	eeprom_read_conc_record(&conc_param, conc_param.preset_index);
	paint_menu_conc_set(chose_line, sub_chose_line);
	button_status = 0;
	HAL_Delay(1000);
	button_status = 0;
	while(!EXIT){

		if (button_status){
			switch(button_status){
				case defButtonMode:
					EXIT = 1;
					break;
				case defButtonDown:
					play_note(defDo, defNoteTime);
					if (!sub_chose_line){
						chose_line = chose_line == 6 ? 0 : chose_line + 1;
					} else {
						switch(chose_line){
							case 0:	// номер пресета
								if (sub_chose_line == 1 && conc_param.preset_index > 9){
									conc_param.preset_index = conc_param.preset_index - 10;
								} else if (sub_chose_line == 2 && conc_param.preset_index > 0){
									conc_param.preset_index = conc_param.preset_index - 1;
								}
								eeprom_write_8bit(defPresetIndexAdress, conc_param.preset_index);
								break;
							case 1:	// длинна волны
								if (sub_chose_line == 1 ){
									conc_param.wavelenght = 320;
								} else if (sub_chose_line == 2 && conc_param.wavelenght - 100 >= 320){
									conc_param.wavelenght = conc_param.wavelenght - 100;
								} else if (sub_chose_line == 3 && conc_param.wavelenght - 10 >= 320){
									conc_param.wavelenght = conc_param.wavelenght - 10;
								} else if (sub_chose_line == 4 && conc_param.wavelenght - 1 >= 320){
									conc_param.wavelenght = conc_param.wavelenght - 1;
								}
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							break;
							case 2:	//имя
								utf8_replaser(conc_param.name, sub_chose_line - 1, LCD_utf8_chuser());
								char_remove_sapces(conc_param.name);
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
								break;
							case 3:	//единицы
								utf8_replaser(conc_param.units, sub_chose_line - 1, LCD_utf8_chuser());
								char_remove_sapces(conc_param.units);
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
								break;
							case 5:	// K
								if (sub_chose_line == 1 && conc_param.f_coef_K - 100 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 100;
								} else if (sub_chose_line == 2 && conc_param.f_coef_K - 10 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 10;
								} else if (sub_chose_line == 3 && conc_param.f_coef_K - 1 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 1;
								} else if (sub_chose_line == 4 && conc_param.f_coef_K - 0.1 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 0.1;
								} else if (sub_chose_line == 5 && conc_param.f_coef_K - 0.01 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 0.01;
								} else if (sub_chose_line == 6 && conc_param.f_coef_K - 0.001 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 0.001;
								} else if (sub_chose_line == 7 && conc_param.f_coef_K - 0.0001 > -1000){
									conc_param.f_coef_K = conc_param.f_coef_K - 0.0001;
								}
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							break;
							case 6:	// B
								if (sub_chose_line == 1 && conc_param.f_coef_B - 100 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 100;
								} else if (sub_chose_line == 2 && conc_param.f_coef_B - 10 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 10;
								} else if (sub_chose_line == 3 && conc_param.f_coef_B - 1 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 1;
								} else if (sub_chose_line == 4 && conc_param.f_coef_B - 0.1 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 0.1;
								} else if (sub_chose_line == 5 && conc_param.f_coef_B - 0.01 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 0.01;
								} else if (sub_chose_line == 6 && conc_param.f_coef_B - 0.001 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 0.001;
								} else if (sub_chose_line == 7 && conc_param.f_coef_B - 0.0001 > -1000){
									conc_param.f_coef_B = conc_param.f_coef_B - 0.0001;
								}
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							break;
						}
					}
					break;
				case defButtonUp:
					play_note(defDo, defNoteTime);
					if (!sub_chose_line){
						chose_line = chose_line == 0 ? 6 : chose_line - 1;
					} else {
						switch(chose_line){
							case 0:	// номер пресета
								if (sub_chose_line == 1 && conc_param.preset_index + 10 < 32){
									conc_param.preset_index = conc_param.preset_index + 10;
								} else if (sub_chose_line == 2 && conc_param.preset_index + 1 < 32){
									conc_param.preset_index = conc_param.preset_index + 1;
								}
								eeprom_write_8bit(defPresetIndexAdress, conc_param.preset_index);
							break;
							case 1:	// длинна волны
								if (sub_chose_line == 1 ){
									conc_param.wavelenght = 1020;
								} else if (sub_chose_line == 2 && conc_param.wavelenght + 100 < 1020){
									conc_param.wavelenght = conc_param.wavelenght + 100;
								} else if (sub_chose_line == 3 && conc_param.wavelenght + 10 < 1020){
									conc_param.wavelenght = conc_param.wavelenght + 10;
								} else if (sub_chose_line == 4 && conc_param.wavelenght + 1 < 1020){
									conc_param.wavelenght = conc_param.wavelenght + 1;
								}
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							break;
							case 2:	//имя
								utf8_replaser(conc_param.name, sub_chose_line - 1, LCD_utf8_chuser());
								char_remove_sapces(conc_param.name);
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
								break;
							case 3:	//единицы
								utf8_replaser(conc_param.units, sub_chose_line - 1, LCD_utf8_chuser());
								char_remove_sapces(conc_param.units);
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
								break;
							case 5:	// K
								if (sub_chose_line == 1 && conc_param.f_coef_K + 100 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 100;
								} else if (sub_chose_line == 2 && conc_param.f_coef_K + 10 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 10;
								} else if (sub_chose_line == 3 && conc_param.f_coef_K + 1 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 1;
								} else if (sub_chose_line == 4 && conc_param.f_coef_K + 0.1 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 0.1;
								} else if (sub_chose_line == 5 && conc_param.f_coef_K + 0.01 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 0.01;
								} else if (sub_chose_line == 6 && conc_param.f_coef_K + 0.001 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 0.001;
								} else if (sub_chose_line == 7 && conc_param.f_coef_K + 0.0001 < 1000){
									conc_param.f_coef_K = conc_param.f_coef_K + 0.0001;
								}
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							break;
							case 6:	// B
								if (sub_chose_line == 1 && conc_param.f_coef_B + 100 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 100;
								} else if (sub_chose_line == 2 && conc_param.f_coef_B + 10 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 10;
								} else if (sub_chose_line == 3 && conc_param.f_coef_B + 1 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 1;
								} else if (sub_chose_line == 4 && conc_param.f_coef_B + 0.1 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 0.1;
								} else if (sub_chose_line == 5 && conc_param.f_coef_B + 0.01 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 0.01;
								} else if (sub_chose_line == 6 && conc_param.f_coef_B + 0.001 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 0.001;
								} else if (sub_chose_line == 7 && conc_param.f_coef_B + 0.0001 < 1000){
									conc_param.f_coef_B = conc_param.f_coef_B + 0.0001;
								}
								eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							break;
						}
					}
					break;
				case defButtonEnter:
					play_note(defDo, defNoteTime);
					switch (chose_line){
						case 0: // номер пресета
							sub_chose_line = sub_chose_line == 2 ? 0 : sub_chose_line + 1;
						break;
						case 1: // длинна волны
							sub_chose_line = sub_chose_line == 4 ? 0 : sub_chose_line + 1;
						break;
						case 2: // имя
							sub_chose_line = sub_chose_line == 10 ? 0 : sub_chose_line + 1;
						break;
						case 3: // единицы
							sub_chose_line = sub_chose_line == 10 ? 0 : sub_chose_line + 1;
						break;
						case 4: // Функция
							conc_param.function_type = (~conc_param.function_type) & 0x01;
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
						break;
						case 5: // K
							sub_chose_line = sub_chose_line == 7 ? 0 : sub_chose_line + 1;
						break;
						case 6: // B
							sub_chose_line = sub_chose_line == 7 ? 0 : sub_chose_line + 1;
						break;
					}
					//eeprom_write_conc_record(&conc_param, conc_param.preset_index);
					break;
				case defButtonHoldEnter:	//сброс до дефолтного значения
					switch (chose_line){
						case 1: // длинна волны
							conc_param.wavelenght = 400;
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							play_note(defFa, defNoteTime);
							HAL_Delay(defNoteTime);
							play_note(defFa, defNoteTime);
							HAL_Delay(500);
							break;
						case 2: // имя
							conc_param.name[0] = 'N';
							conc_param.name[1] = 'a';
							conc_param.name[2] = 'm';
							conc_param.name[3] = 'e';
							for (uint8_t i = 4; i < defSizeOfNameCharArray; i++){
								conc_param.name[i] = 0;
							}
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							play_note(defFa, defNoteTime);
							HAL_Delay(defNoteTime);
							play_note(defFa, defNoteTime);
							HAL_Delay(500);
							break;
						case 3: // единицы
							conc_param.units[0] = 'U';
							conc_param.units[1] = 'n';
							conc_param.units[2] = 'i';
							conc_param.units[3] = 't';
							conc_param.units[4] = 's';
							for (uint8_t i = 5; i < defSizeOfNameCharArray; i++){
								conc_param.units[i] = 0;
							}
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							play_note(defFa, defNoteTime);
							HAL_Delay(defNoteTime);
							play_note(defFa, defNoteTime);
							HAL_Delay(500);
							break;
						case 4: // Функция
							conc_param.function_type = 0;
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							play_note(defFa, defNoteTime);
							HAL_Delay(defNoteTime);
							play_note(defFa, defNoteTime);
							HAL_Delay(500);
							break;
						case 5: // K
							conc_param.f_coef_K = 1;
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							play_note(defFa, defNoteTime);
							HAL_Delay(defNoteTime);
							play_note(defFa, defNoteTime);
							HAL_Delay(500);
							break;
						case 6: // B
							conc_param.f_coef_B = 0;
							eeprom_write_conc_record(&conc_param, conc_param.preset_index);
							play_note(defFa, defNoteTime);
							HAL_Delay(defNoteTime);
							play_note(defFa, defNoteTime);
							HAL_Delay(500);
							break;
					}
					break;
				default:
					break;
			}
			/*
			if (EXIT){
				button_status = 0;
				break;
			}
			*/
			button_status = 0;
		//conc_param.preset_index = eeprom_read_8bit(defPresetIndexAdress);
			//HAL_Delay(1);
			eeprom_read_conc_record(&conc_param, conc_param.preset_index);
			paint_menu_conc_set(chose_line, sub_chose_line);
		}
	}
	clear_LCD(0x00);
}

uint16_t LCD_utf8_chuser(){
	uint8_t x = 0;
	uint8_t y = 1;
	button_status = 0;
	write_all_simbols(x, y);
	while (1){
		//HAL_Delay(250);
		if (button_status){
			play_note(defDo, defNoteTime);
			switch(button_status){
				case 0:
					break;
				case defButtonUp:
					if (!x){
						y = y > 1 ? y - 1 : 8;
					} else {
						x = x > 1 ? x - 1 : arr_size[y-1];
					}
					break;
				case defButtonDown:
					if (!x){
						y = y < 8 ? y + 1 : 1;
					} else {
						x = x < arr_size[y-1] ? x + 1 : 1;
					}
					break;
				case defButtonEnter:
					if (!x){
						x++;
					} else {
						button_status = 0;
						clear_LCD(0x00);
						uint8_t is_2_byte = 0;
						uint8_t simbol_index = 0;
						for (uint8_t i = 0; i < 46; i++){
							if ((*(arr_pointer_char[y-1]+i) & 0xE0) == 0xC0){
								is_2_byte = 1;
								i++;
							}
							simbol_index++;
							if (simbol_index == x){ // i на индексе последнего откета нужного символа
								if (is_2_byte){
									return (*(arr_pointer_char[y-1]+i) & 0x3F) + (((uint16_t)(*(arr_pointer_char[y-1]+i-1) & 0x1F)) << 6);
								}else{
									return *(arr_pointer_char[y-1]+i);
								}
								//return *(arr_pointer_char[y-1]+i) + (is_2_byte ? ((uint16_t)(*(arr_pointer_char[y-1]+i-1))) << 8 : 0);
							}
						}
						return 0;
					}
					break;
			}
			clear_LCD(0x00);
			write_all_simbols(x, y);
			button_status = 0;
		}

	}
}

