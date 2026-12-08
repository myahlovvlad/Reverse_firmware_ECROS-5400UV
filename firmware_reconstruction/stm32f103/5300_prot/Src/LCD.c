/*
 * LCD.c
 *
 *  Created on: 27 июл. 2026 г.
 *      Author: krasnyansky
 */

#include "LCD.h"
#include "grafica.h"
#include "math.h"
#include "eeprom.h"

struct_lsd_service_var LCD_vars = {
	.last_x = 0,
	.last_y = 0,
	.last_negativ = 0,
};

extern struct_fonts G_fonts;

void write_byte_to_LCD(uint8_t IS_DATA, uint8_t BUTE_IN){
	uint8_t BUTE_MASCK = 0b10000000;
	HAL_GPIO_WritePin(LCD_SCKL_GPIO_Port, LCD_SCKL_Pin, 1);
	HAL_GPIO_WritePin(LCD_SDA_GPIO_Port, LCD_SDA_Pin, 1);
	if (IS_DATA){
		HAL_GPIO_WritePin(LCD_DC_GPIO_Port, LCD_DC_Pin, 1);
	}else{
		HAL_GPIO_WritePin(LCD_DC_GPIO_Port, LCD_DC_Pin, 0);
	}
	HAL_GPIO_WritePin(LCD_CS_GPIO_Port, LCD_CS_Pin, 0);
	for (uint8_t i = 1; i < 9; i++){
		HAL_GPIO_WritePin(LCD_SCKL_GPIO_Port, LCD_SCKL_Pin, 0);
		if (BUTE_IN & BUTE_MASCK){
					HAL_GPIO_WritePin(LCD_SDA_GPIO_Port, LCD_SDA_Pin, 1);
				}
				else{
					HAL_GPIO_WritePin(LCD_SDA_GPIO_Port, LCD_SDA_Pin, 0);
				};
		BUTE_MASCK = BUTE_MASCK>>1;

		HAL_GPIO_WritePin(LCD_SCKL_GPIO_Port, LCD_SCKL_Pin, 1);
	};
	HAL_GPIO_WritePin(LCD_CS_GPIO_Port, LCD_CS_Pin, 1);
	HAL_GPIO_WritePin(LCD_SCKL_GPIO_Port, LCD_SCKL_Pin, 1);
	HAL_GPIO_WritePin(LCD_SDA_GPIO_Port, LCD_SDA_Pin, 1);
	HAL_GPIO_WritePin(LCD_DC_GPIO_Port, LCD_DC_Pin, 1);
}

void ini_LCD(){
	HAL_GPIO_WritePin(LCD_RST_GPIO_Port, LCD_RST_Pin, 0);
	HAL_GPIO_WritePin(LCD_RST_GPIO_Port, LCD_RST_Pin, 1);
	HAL_Delay(300);
	write_byte_to_LCD(0, 0x2F);	//	(16) выбор цепи питания
	write_byte_to_LCD(0, 0x27);	//	(17) коэффициент внутреннего сопротивления стабилизатора напряжения V0
	write_byte_to_LCD(0, 0x89);	//	(28) настройкf DC-DC
	write_byte_to_LCD(0, 0x00);	//	(28) повышение напряжения в 5 раз
	write_byte_to_LCD(0, 0x81);	//	(18) установка контраста
	write_byte_to_LCD(0, 0x30);	//	(18) значение контраста
	write_byte_to_LCD(0, 0x40);	//	(2) Display Start Line Set
	write_byte_to_LCD(0, 0xA6); 	// 	A6 - инверсия пикселей; A7 - не инверсия
	write_byte_to_LCD(0, 0xC8);	//	(15) реверсивное сканирование при чтении
	write_byte_to_LCD(0, 0xA0);	// 	(8) нет инверсии номеров столбцов
	write_byte_to_LCD(0, 0xAF);	//	(1) Включить дисплей
	//write_byte_to_LCD(0, 0xA5);
}

void clear_LCD(uint8_t IN){    //	очистка дисплея
	for(uint8_t i = 0; i < 8; i++){
		write_byte_to_LCD(0, 0xb0 + i);
		write_byte_to_LCD(0, 0x10);
		write_byte_to_LCD(0, 0x00);
		for(uint8_t j = 0; j < 132; j++) write_byte_to_LCD(1, IN);
	}
}


	//	отрисовка строчки char массива "mass[]" с текстом по координатам "x", "y"
	//	в UTF-8 кодировке высотой 7+1
	//	"neg_number" индекс символа с лева на право с 1, который нужно инвертировать
	//	если "neg_number" = 0xFF, инвертируется весь массив
uint8_t write_text_on_LCD(char mass[], uint8_t x, uint8_t y, uint8_t neg_number){ // отрисовка текста
	uint8_t LINE_W = 0;	//	длинна линии и номер текущего выводимого символа
	uint8_t X_L_HALF_BIT = 0;
	uint8_t X_H_HALF_BIT = 0;
	uint16_t uni8_decoded = 0;	// юникод-индекс текущего символа
	uint16_t start_ind = 0; //индекс начала символа в массиве
	const unsigned char * mass_pointer;	//	указатель на массив с символом
	uint8_t	simbol_index = 1;
	y = y > 7 ? 0 : y;	// нормализация и отправка координат
	x = x > 142 ? 0 : x;
	X_L_HALF_BIT = x & 0x0f;
	X_H_HALF_BIT = x>>4;
	write_byte_to_LCD(0, X_L_HALF_BIT); // Младшие 4 бита столбца в формате 0x0Y
	write_byte_to_LCD(0, 0x10 + X_H_HALF_BIT); // Старшие 4 бита столбца в формате 0x1Y
	write_byte_to_LCD(0, 0xb0 + y); // Номер строки в формате 0xbY, где Y от 0 до 8

	for(uint8_t i = 0; i < 50 ; i++ ){	// перебор всего массива

		if ((mass[i] & 0xE0) == 0xC0 ){	//	если это первый откет из двух
			uni8_decoded = (mass[i] & 0x1F) << 6;
			i++;
		}
		if  (neg_number == simbol_index){
			write_byte_to_LCD(1, 0xFF);
			LINE_W++;
		}
		if (mass[i] == 0){	//	заверршение вывода, ели найден конец строки
			i = 51;
		} else{
			if (uni8_decoded) { // задействован первый откет
				uni8_decoded = uni8_decoded + (mass[i] & 0x3F);
			} else {
				uni8_decoded = mass[i];
			}
			switch (uni8_decoded){
				case 0x00 ... 0x7F:
					mass_pointer = G_fonts.Eng_line8x8;	// основная ASCII таблица
					start_ind = (uni8_decoded - 0x20)*9;
					break;
				case 0x0410 ... 0x044F:
					mass_pointer = G_fonts.Rus_line8x8;	// сегмент с кириллицей в UTF-8 таблице
					start_ind = (uni8_decoded - 0x0410)*9;
					break;
				case 0x0300 ... 0x030B:
					mass_pointer = G_fonts.simbols;		//	сегмент спецсимволов (не по таблице)
					start_ind = (uni8_decoded - 0x0300)*9;
					break;
			}

			for (uint8_t j = 0; j < 10; j ++){
				if (mass_pointer[start_ind] != j){	// проверка превышения ширины символа
					if (neg_number == 0xFF || neg_number == simbol_index){
						write_byte_to_LCD(1, ~mass_pointer[start_ind + 1 + j]);
						LINE_W++;
					} else{
						write_byte_to_LCD(1, mass_pointer[start_ind + 1 + j]);
						LINE_W++;
					}
				} else {
					j = 10;
				}
			}
			simbol_index++;
		}
		if (i != 51){	// разделитель
			if  (neg_number == 0xFF){
				write_byte_to_LCD(1, 0xFF);
				LINE_W++;
			} else if ( neg_number == simbol_index - 1){
				write_byte_to_LCD(1, 0xFF);
				write_byte_to_LCD(1, 0x00);
				LINE_W++;
				LINE_W++;
			} else {
				write_byte_to_LCD(1, 0x00);
				LINE_W++;
			}
		}
	uni8_decoded = 0;
	}
	LCD_vars.last_y = y;
	LCD_vars.last_x = x + LINE_W;
	LCD_vars.last_negativ = neg_number;
	return LINE_W;
}

//	отрисовка строчки char массива "mass[]" с текстом по координатам "x", "y" (верхний левый угол надписи)
//	в неполной ASCII кодировке высотой 8x16
//	принимаются для вывода только: символы цифр, десятичная запятая, минус, пробел
//	"neg_number" индекс символа с лева на право с 1, который нужно инвертировать
//	если "neg_number" = 0xFF, инвертируется весь массив
uint8_t write_8x16_numbers_on_LCD(char mass[], uint8_t x, uint8_t y, uint8_t neg_number){
	uint8_t LINE_W = 0;	//	длинна линии и номер текущего выводимого символа
	uint8_t X_L_HALF_BIT = 0;
	uint8_t X_H_HALF_BIT = 0;
	uint8_t start_adr = 0;
	uint8_t simbol_index = 1;
	y = y > 6 ? 0 : y;	// нормализация и отправка координат
	x = x > 142 ? 0 : x;
	LCD_vars.last_y = y;
	LCD_vars.last_x = x;
	for (uint8_t k = 0; k < 2; k++){
		y = k == 0 ? y : y+1;
		X_L_HALF_BIT = x & 0x0f;
		X_H_HALF_BIT = x>>4;
		write_byte_to_LCD(0, X_L_HALF_BIT); // Младшие 4 бита столбца в формате 0x0Y
		write_byte_to_LCD(0, 0x10 + X_H_HALF_BIT); // Старшие 4 бита столбца в формате 0x1Y
		write_byte_to_LCD(0, 0xb0 + y); // Номер строки в формате 0xbY, где Y от 0 до 8
		for(uint8_t i = 0; i < 50; i++ ){	// первый проход верхних символов
			if (mass[i] == 0){	//	заверршение вывода, ели найден конец строки
				i = 51;
			} else{
				switch (mass[i]){
					case 0x30 ... 0x39:	//	цифры
						start_adr = (mass[i] - 0x30) * 16;
						break;
					case 0x7F:	//	цифровой пробел
						start_adr = 0x0A * 16;
						break;
					case 0x20:	//	пробел
						start_adr = 0x0A * 16;
						break;
					case 0x2C:	//	запятая
						start_adr = 0x0B * 16;
						break;
					case 0x2D:	//	минус
						start_adr = 0x0C * 16;
						break;
					default:	//	если символ не найден, установится пробел
						start_adr = 0x0A * 16;
						break;
				}
				for (uint8_t j = 0; j < 8; j ++){
					if (neg_number == 0xFF || neg_number == simbol_index){
						write_byte_to_LCD(1, ~G_fonts.Untitled8x16[start_adr + j*2 + k]);
						LINE_W++;
					} else{
						write_byte_to_LCD(1, G_fonts.Untitled8x16[start_adr + j*2 + k]);
						LINE_W++;
					}
					if (mass[i] == 0x2C && j == 3){
						break;
					}
				}
				simbol_index++;
				if (i != 51){	// разделитель
					if  (neg_number == 0xFF){
						write_byte_to_LCD(1, 0xFF);
						LINE_W++;
					} else if ( neg_number == simbol_index - 1){
						write_byte_to_LCD(1, 0xFF);
						write_byte_to_LCD(1, 0x00);
						LINE_W++;
						LINE_W++;
					} else {
						write_byte_to_LCD(1, 0x00);
						write_byte_to_LCD(1, 0x00);
						LINE_W++;
						LINE_W++;
					}
				}
			}
		}
	}
	LCD_vars.last_y = y;
	LCD_vars.last_x = x + LINE_W / 2;
	return LINE_W;
}

	// 	отрисовка 16 битного беззнакового числа "in" по координатам "x", "y"
	//	"neg_number" индекс символа с лева на право с 1, который нужно инвертировать
	//	если "neg_number" = 0xFF, инвертируется всё число
uint8_t write_uint16_t_to_dec_on_LCD(uint16_t in, uint8_t x, uint8_t y, uint8_t neg_number, uint8_t is_stick_left){
	char out_mass[] = {0, 0, 0, 0, 0, 0};
	uint16_t mass[] = {0, 0, 0, 0, 0};
	uint16_t integer = 0;
	uint8_t integer_index = 0;	//	индекс первого ненулевого знака
	for (int8_t i = 4; i >= 0; i--){	//	получение массива без остатка от деления
		integer = in / pow(10, i);
		if (integer != 0){
			mass[4-i] = integer;
		}
	}
	for (int8_t i = 0; i < 5; i++){	//	поиск индекса первого ненулевого знака
		if (mass[i] != 0){
			integer_index = i;
			break;
		}
	}
	if (is_stick_left){	// выравнивание по левому краю
		if (in == 0){
			out_mass[0] = 48;
		}else{
			uint8_t out_index = 0;
			out_mass[out_index] = mass[integer_index] + 48;
			for (int8_t i = integer_index + 1; i < 5; i++){		//	нормализация массива и запись в char массив
				out_index ++;
				out_mass[out_index] = mass[i] - mass[i-1] * 10 + 48;
			}
		}
	} else {	// выравнивание по правому краю
		if (in == 0){
			for (uint8_t i = 0; i < 4; i++){
				out_mass[i] = 0x7F;
			}
			out_mass[4] = 48;
		}else{
			if (mass[0]){
				out_mass[0] = mass[0] + 48;
			} else {
				out_mass[0] = 0x7F;
			}
			for (int8_t i = 4; i > 0; i--){		//	нормализация массива и запись в char массив
				if (i < integer_index){
					out_mass[i] = 0x7F;
				} else {
					out_mass[i] = mass[i] - mass[i-1] * 10 + 48;
				}
			}
		}

	}
	LCD_vars.last_x = x;
	LCD_vars.last_y = y;
	write_text_on_LCD(out_mass, LCD_vars.last_x, LCD_vars.last_y, neg_number);
	return 0;
}

	//	отрисовка числа с плавющй точкой типа float
	//	float 		*float_in_p		указатель на число
	//	uint8_t 	pos_x			позиция по X
	//	uint8_t 	pos_y			номер строки
	//	uint8_t 	int_amt			длинна целой части вывода
	//	uint8_t 	frac_amt		длинна дробной части вывода
	//	uint8_t 	inversion_ind	параметры инверсии цвета
	//								0x00 - нет инверсии
	//								0xFF - инверсия всего числа
	//								0x0n - инверсия n знака (начиная с 1)
	//	uint8_t 	settings		битовый блок флагов
	//								defHideIntZeros - скрытее нулей целой части
	//								defHideFracZeros - скрытее нулей дробной части
	//								defUse8x16	-	использование двухстрочного шрифта
uint8_t write_float(float *float_in_p, uint8_t pos_x, uint8_t pos_y, uint8_t int_amt, uint8_t frac_amt,
		uint8_t inversion_ind, uint8_t settings){
	char out_mass[] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
	uint8_t char_conter = 0;
	uint8_t line_w = 0; //длинна строки
	if(int_amt < 1 || frac_amt > 5){
		line_w = write_text_on_LCD("err", pos_x, pos_y, 0);
		return line_w;
	}
	LCD_vars.last_x = pos_x;
	LCD_vars.last_y = pos_y;
	volatile float float_in = *float_in_p;
	volatile uint8_t below_zero = (float_in < 0) ? 1 : 0;	// переменная состояния отрицательности
	float_in = (below_zero == 1) ? (- float_in) : float_in;  // если отрицательный ввод, делаем положительным
	float_in = float_in * pow(10, frac_amt);
	volatile uint32_t rounded_32 = round(float_in); // число для отображения, умноженное на 10^frac_amt
	volatile uint32_t int_part = rounded_32 / pow(10, frac_amt);
	volatile uint32_t frac_part = rounded_32 - int_part * pow(10, frac_amt);
	out_mass[char_conter] = 0x7f; // прописывание цифрового пробела под минус
	char_conter++;
	if (int_part){
		uint16_t mass[] = {0, 0, 0, 0, 0};
		uint16_t integer = 0;
		uint8_t integer_index = 0;	//	индекс первого ненулевого знака
		for (int8_t i = 4; i >= 0; i--){	//	получение массива без остатка от деления
			integer = int_part / pow(10, i);
			if (integer != 0){
				mass[4-i] = integer;
			}
		}
		for (int8_t i = 0; i < 5; i++){	//	поиск индекса первого ненулевого знака
			if (mass[i] != 0){
				integer_index = i;
				break;
			}
		}
		if (5 - integer_index > int_amt){	//	исключение при привышении максимума
			write_text_on_LCD("to_high", pos_x, pos_y, 0);
			return 0;
		}
		for (int8_t i = 4; i > integer_index; i--){	//	нормализация массива
			mass[i] = mass[i] - mass[i-1] * 10;
		}
		for (int8_t i = 0; i < int_amt; i++){
			if (mass[4 - i]){
				out_mass[1 + int_amt - 1 - i] = mass[4 - i] + 0x30;
			} else {
				if (settings & defHideIntZeros & (4 - i < integer_index)){
					out_mass[1 + int_amt - 1 - i] = 0x7f;
				} else {
					out_mass[1 + int_amt - 1 - i] = '0';
				}
			}
		}
	}else{// целая часть отсудствует
		if(settings & defHideIntZeros){
			for (uint8_t i = 0; i < int_amt-1; i++){
				out_mass[char_conter] = 0x7f;	//	заполнение цифровыми пробелами
				char_conter++;
			}
			out_mass[char_conter] = '0';	//	заполнение цифровыми пробелами
		}else{
			for (uint8_t i = 0; i < int_amt; i++){
				out_mass[char_conter] = '0';	//	заполнение цифровыми пробелами
				char_conter++;
			}
		}
	}
	out_mass[1+int_amt] = ',';
	if (frac_part){
			uint16_t mass[] = {0, 0, 0, 0, 0};
			uint16_t integer = 0;
			uint8_t integer_index = 0;	//	индекс первого ненулевого знака
			for (int8_t i = 4; i >= 0; i--){	//	получение массива без остатка от деления
				integer = frac_part / pow(10, i);
				if (integer != 0){
					mass[4-i] = integer;
				}
			}

			for (int8_t i = 0; i < 5; i++){	//	поиск индекса первого ненулевого знака
				if (mass[i] != 0){
					integer_index = i;
					break;
				}
			}

			for (int8_t i = 4; i > integer_index; i--){	//	нормализация массива
				mass[i] = mass[i] - mass[i-1] * 10;
			}

			for (int8_t i = 0; i < frac_amt; i++){
				out_mass[1 + int_amt + 1 + i] = mass[5 - frac_amt + i] + 0x30;
			}

			if(settings & defHideFracZeros){
				for (int8_t i = frac_amt - 1; i >= 0 ; i--){
					if (out_mass[1 + int_amt + 1 + i] == 0x30){
						out_mass[1 + int_amt + 1 + i] = 0x7f;
					}else{
						break;
					}
				}
			}


			/*
			for (int8_t i = 0; i < frac_amt; i++){
				if (mass[integer_index + i] && (i < frac_amt)){
					out_mass[1 + int_amt + 1 + i] = mass[integer_index + i] + 0x30;
				} else {
					if(settings & defHideFracZeros){

					}else{
						out_mass[1 + int_amt + 1 + i] = '0';
					}

				}
			}
			*/
		}else{// дробная часть отсудствует
			if(settings & defHideFracZeros){
				out_mass[1 + int_amt + 1] = '0';	//	один ноль
				for (uint8_t i = 1; i < frac_amt; i++){
					out_mass[1 + int_amt + 1 + i] = 0x7f;	//	заполнение цифровыми пробелами
				}
			}else{
				for (uint8_t i = 0; i < frac_amt; i++){
					out_mass[1 + int_amt + 1 + i] = '0';	//	заполнение нулями
				}
			}
		}

	if (below_zero){	// прописывание знака минуса, если нужно
		for (uint8_t i = 1; i <= int_amt; i++){
			if(out_mass[i] != 0x7f){
				out_mass[i-1] = '-';
				break;
			}

		}
	}

	if (settings & defUse8x16){
		line_w = write_8x16_numbers_on_LCD(out_mass, LCD_vars.last_x, LCD_vars.last_y, inversion_ind);
	}else{
		line_w = write_text_on_LCD(out_mass, LCD_vars.last_x, LCD_vars.last_y, inversion_ind);
	}

	return line_w;
}

void write_u8_bin_to_LCD(uint8_t in, uint8_t x, uint8_t y, uint8_t inversion_ind){
	char mass[] = {0, 0, 0, 0, 0, 0, 0, 0};
	for (uint8_t i = 0; i < 9; i++){
		if(i == 4){
			mass[i] = 0x20;	//	пробел
			continue;
		}
		if (in & (0x10000000>>i)){
			mass[i] = 0x31;	//	1
		}else{
			mass[i] = 0x30;	//	0
		}
	}
	write_text_on_LCD(mass, x, y, inversion_ind);
}

void write_u16_bin_to_LCD(uint16_t in, uint8_t x, uint8_t y, uint8_t inversion_ind){
	char mass[] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
	uint8_t char_index = 0;
	for (uint8_t i = 0; i < 16; i++){

		if(i == 4 || i == 8 || i == 12){
			mass[char_index] = 0x20;	//	пробел
			char_index++;
		}
		if (in & (0b1000000000000000 >> i)){
			mass[char_index] = 0x31;	//	1
		}else{
			mass[char_index] = 0x30;	//	0
		}
		char_index++;
	}
	write_text_on_LCD(mass, x, y, inversion_ind);
}

// заменяет в char *in массиве все нули пробелами до 10 знака включительно и выводит в char *out
void char_fill_out_spaces (char *in, char *out){
	uint8_t j = 0;
	for (uint8_t i = 0; i < defSizeOfNameCharArray; i++){
		if (*(in + i) == 0 && j < (defSizeOfNameCharArray - 1) / 2){ // это 0, который нужно заполнить пробелом
			*(out + i) = 0x20;
		} else {
			*(out + i) = *(in + i);
		}
		if ((*(in + i) & 0xE0) == 0xC0 ){ // это первый откет из двух

		} else {
			j++;
		}
	}
}

// идёт с конца массива и заменяет пробелы на нули до первого знака
// после первого знака заменяет все нули пробелами
void char_remove_sapces1(char *in){
	uint16_t caracter = 0;
	uint8_t end_string_is_passed = 0;
	for (uint8_t i = defSizeOfNameCharArray - 1; i + 1 > 1; i--){
		if ((*(in + i) & 0xC0) == 0x80){	// это второй откет из двух
			caracter = (*(in + i) & 0x3F) + ((uint16_t)(*(in + i - 1) & 0x1F) << 6);
			if (caracter == 1){ // это пробел
			}
			i--;
		} else {	// единичный откет ASCII
			caracter = *(in + i);
		}
		if (end_string_is_passed){ // прошли ли конец строки
			if (caracter != 0x00){ // если это 0
				if ((*(in + i) & 0xE0) == 0xC0){	// это двухоткетный символ
					*(in + i + 1) = 0x20; // записываем в двухоткетный символ пробел
				}else{
					*(in + i) = 0x20;	//	записываем в однооткетный символ пробел
				}
			}
		}else{	// ещё не прошли конец строки
			if (caracter != 0x00 && caracter != 0x20){	// это не пробел и не 0
				end_string_is_passed = 1; // это конец строки
				continue;
			}
			if (caracter == 0x20){	// это пробел до конца строки
				if ((*(in + i) & 0xE0) == 0xC0){	// это двухоткетный символ
					*(in + i + 1) = 0x00; // записываем в двухоткетный символ ноль
				}else{
					*(in + i) = 0x00;	//	записываем в однооткетный символ ноль
				}
			}
		}
	}
}

// идёт с конца массива и заменяет пробелы на нули до первого знака
// после первого знака заменяет все нули пробелами
void char_remove_sapces(char *in){
	uint8_t end_string_is_passed = 0;
	for (int8_t i = defSizeOfNameCharArray - 1; i > 0; i--){
		if ((*(in + i) != 0) && (*(in + i) != 1)){ // это не пробел и не ноль
			end_string_is_passed = 1;
		} else if ((*(in + i) == 0x20) && !end_string_is_passed){ // если это пробел это за гранью
			*(in + i) = 0x00; // замена на ноль
		} else if ((*(in + i) == 0) && end_string_is_passed){ // если ноль и грань пройдена
			*(in + i) = 0x20; // замена на пробел
		}
	}
}


void utf8_replaser(char *in, uint8_t index, uint16_t new_char){
		// если new_char & 0xFF80 // требует два откета
	char debag_char_arr [defSizeOfNameCharArray];
	for (uint8_t i = 0; i < defSizeOfNameCharArray; i++){
		debag_char_arr[i] = *(in + i);
	}
	char *debag_char_pointer = in;
	in = &debag_char_arr[0];
	uint8_t char_index = 0; // индекс искомого символа // если 2х откетный, будет указывать на второй откет
	int8_t real_index = -1;
	for (uint8_t i = 0; i < defSizeOfNameCharArray; i++){ // поиск индекса искомого символа
		if (((*(in + i) & 0xE0) == 0xC0) || ((*(in + i) & 0x80) == 0x00)){ // первый откет из двух или ASCII символ
			real_index++;
		}
		if (index == real_index){
			char_index = i;
			break;
		}
	}
	if ((*(in + char_index) & 0xE0) == 0xC0){ // символ под замену двух откетный и это первый откет
		if (new_char & 0x07F8){	// новый символ тоже двухоткетный
			//	просто переписываем
			*(in + char_index) = ((new_char & 0x07C0) >> 6) + 0xC0; //запись в первый откет
			*(in + char_index + 1) = (new_char & 0x3F) + 0x80; //запись во второй откет
		}else{	//	новый символ однооткетный
			// сдвигаем массив влево на 1, поглащая 2й откет символа под замену
			for (uint8_t i = char_index; i < defSizeOfNameCharArray - 1; i ++){
				*(in + i) = *(in + i + 1);
			}
			// переписываем в первый откет новый однооткетный символ
			*(in + char_index) = new_char & 0x7F; //запись в первый откет
		}
	}else{ // старый символ однооткетный
		if (new_char & 0x0780){	// новый символ двухоткетный
			// сдвигаем массив право на 1
			for (uint8_t i = defSizeOfNameCharArray; i > char_index; i --){
				*(in + i) = *(in + i - 1);
			}
			*(in + char_index) = ((new_char & 0x07C0) >> 6) + 0xC0; //запись в первый откет
			*(in + char_index + 1) = (new_char & 0x3F) + 0x80; //запись во второй откет
		}else{	//	новый символ тоже однооткетный
			// просто переписываем
			*(in + char_index) = new_char & 0x7F; //запись в единственный откет
		}
	}

	for (uint8_t i = 0; i < defSizeOfNameCharArray; i++){
		*(debag_char_pointer + i) = debag_char_arr[i];
	}
}

void cut_front_utf8(char *in, uint8_t cut_nomber){
	if (!cut_nomber){
		return;
	}
	for (uint8_t i = 0; i < cut_nomber; i++){
		if (*in == 0){ // условие конца
			break;
		}
		if ((*in & 0xE0) == 0xC0){ // это первый откет из двух
			for (uint8_t i = 0; i < defSizeOfNameCharArray - 2; i ++){
				*(in + i) = *(in + i + 2);
				if(*(in + i) == 0){
					break;
				}
			}
		} else {
			for (uint8_t i = 0; i < defSizeOfNameCharArray - 1; i ++){
				*(in + i) = *(in + i + 1);
				if(*(in + i) == 0){
					break;
				}
			}
		}

	}

}
