/*
 * grafica.h
 *
 *  Created on: 28 июл. 2026 г.
 *      Author: krasnyansky
 */

#ifndef GRAFICA_H_
#define GRAFICA_H_

typedef struct{
	char bar[64];
} struct_img;

typedef struct{
	const unsigned char Rus_line8x8[576];
	const unsigned char Eng_line8x8[891];
	const unsigned char simbols[108];
	const unsigned char Untitled8x16[208];
} struct_fonts;


#endif /* GRAFICA_H_ */
