/*
 * master.h
 *
 *  Created on: 27 июл. 2026 г.
 *      Author: krasnyansky
 */

#ifndef MASTER_H_
#define MASTER_H_

//#define defSettingsDebagIsOn
//#define defSettingsTestIsOn
#define defSettingsNewButtonsHandler // новая система нажввода
#define defSettingsNewBeepSignature
//#define defSettingsUseOnlyOneAmp	//	использование только первого предусилителя


#define defButtonMode 1
#define defButtonZero 2
#define defButtonUp 2
#define defButtonHundred 4
#define defButtonDown 4
#define defButtonEnter 8

#define defButtonHoldMode 16
#define defButtonHoldZero 32
#define defButtonHoldUp 32
#define defButtonHoldHundred 64
#define defButtonHoldDown 64
#define defButtonHoldEnter 128

#define defMenuOpt 0
#define defMenuPercent 1
#define defMenuConc 2
#define defMenuConcSet 3

#define defDo 275
#define defRe 244
#define defMi 217
#define defFa 205
#define defSo 182
#define defLa 162
#define defSi 145

#define defNoteTime 100

void loop();
uint8_t buttons_satus_chec();
void play_NOTE(uint16_t NOTE, uint16_t TIME);
void menu_conc_set();
uint16_t LCD_utf8_chuser();
void play_note_blocking(uint16_t, uint16_t);
void play_note(uint16_t, uint16_t);

#endif /* MASTER_H_ */
