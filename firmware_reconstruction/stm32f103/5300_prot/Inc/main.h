/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.h
  * @brief          : Header for main.c file.
  *                   This file contains the common defines of the application.
  ******************************************************************************
  * @attention
  *
  * <h2><center>&copy; Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.</center></h2>
  *
  * This software component is licensed by ST under BSD 3-Clause license,
  * the "License"; You may not use this file except in compliance with the
  * License. You may obtain a copy of the License at:
  *                        opensource.org/licenses/BSD-3-Clause
  *
  ******************************************************************************
  */
/* USER CODE END Header */

/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

/* Includes ------------------------------------------------------------------*/
#include "stm32f1xx_hal.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

/* USER CODE END Includes */

/* Exported types ------------------------------------------------------------*/
/* USER CODE BEGIN ET */

/* USER CODE END ET */

/* Exported constants --------------------------------------------------------*/
/* USER CODE BEGIN EC */

/* USER CODE END EC */

/* Exported macro ------------------------------------------------------------*/
/* USER CODE BEGIN EM */

/* USER CODE END EM */

void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);

/* Exported functions prototypes ---------------------------------------------*/
void Error_Handler(void);

/* USER CODE BEGIN EFP */

/* USER CODE END EFP */

/* Private defines -----------------------------------------------------------*/
#define DS_Pin GPIO_PIN_2
#define DS_GPIO_Port GPIOA
#define EEPROM_NCS_Pin GPIO_PIN_3
#define EEPROM_NCS_GPIO_Port GPIOA
#define EEPROM_SCK_Pin GPIO_PIN_4
#define EEPROM_SCK_GPIO_Port GPIOA
#define EEPROM_MISO_Pin GPIO_PIN_5
#define EEPROM_MISO_GPIO_Port GPIOA
#define EEPROM_MOSI_Pin GPIO_PIN_6
#define EEPROM_MOSI_GPIO_Port GPIOA
#define EEPROM_NWP_Pin GPIO_PIN_7
#define EEPROM_NWP_GPIO_Port GPIOA
#define EEPROM_NHOLD_Pin GPIO_PIN_0
#define EEPROM_NHOLD_GPIO_Port GPIOB
#define ADC_NCS_Pin GPIO_PIN_1
#define ADC_NCS_GPIO_Port GPIOB
#define ADC_CONV_Pin GPIO_PIN_2
#define ADC_CONV_GPIO_Port GPIOB
#define ADC_CLK_Pin GPIO_PIN_10
#define ADC_CLK_GPIO_Port GPIOB
#define ADC_DOUT_Pin GPIO_PIN_11
#define ADC_DOUT_GPIO_Port GPIOB
#define SH_CP_Pin GPIO_PIN_12
#define SH_CP_GPIO_Port GPIOB
#define ST_CP_Pin GPIO_PIN_13
#define ST_CP_GPIO_Port GPIOB
#define LCD_SCKL_Pin GPIO_PIN_14
#define LCD_SCKL_GPIO_Port GPIOB
#define LCD_CS_Pin GPIO_PIN_15
#define LCD_CS_GPIO_Port GPIOB
#define LCD_RST_Pin GPIO_PIN_8
#define LCD_RST_GPIO_Port GPIOA
#define LCD_DC_Pin GPIO_PIN_9
#define LCD_DC_GPIO_Port GPIOA
#define LCD_SDA_Pin GPIO_PIN_10
#define LCD_SDA_GPIO_Port GPIOA
#define BUT_4_Pin GPIO_PIN_6
#define BUT_4_GPIO_Port GPIOB
#define BUT_4_EXTI_IRQn EXTI9_5_IRQn
#define BUT_3_Pin GPIO_PIN_7
#define BUT_3_GPIO_Port GPIOB
#define BUT_3_EXTI_IRQn EXTI9_5_IRQn
#define BUT_2_Pin GPIO_PIN_8
#define BUT_2_GPIO_Port GPIOB
#define BUT_2_EXTI_IRQn EXTI9_5_IRQn
#define BUT_1_Pin GPIO_PIN_9
#define BUT_1_GPIO_Port GPIOB
#define BUT_1_EXTI_IRQn EXTI9_5_IRQn

/* USER CODE BEGIN Private defines */

/* USER CODE END Private defines */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
