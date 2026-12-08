/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file    stm32f1xx_it.c
  * @brief   Interrupt Service Routines.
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

/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "stm32f1xx_it.h"
/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include "multiplexor.h"
#include "master.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN TD */

/* USER CODE END TD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
#define defToHoldMS	250
#define defAntiTappingMS	250
/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
/* USER CODE BEGIN PV */
uint8_t last_down_button = 0;	// 	последняя опущеная кнопка
uint8_t var8_1 = 0;	// 	служебная переменная для сканирования положения кнопок
uint32_t to_hold_counter = 0;	//	счётчик, переполняется и опущеная кнопка становится зажатой

uint8_t button_status = 0;	// бит опущенной кновки
uint16_t play_note_frequency = 0;	// частота воспроизведения звука
uint16_t play_note_cycles = 0;	//переменная продолжительности воспроизведения звука в мС
uint16_t button_cool_down_counter = 0;	// переменная для предотвращения двойного нажатия кнопок
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

/* USER CODE END 0 */

/* External variables --------------------------------------------------------*/
extern TIM_HandleTypeDef htim1;
/* USER CODE BEGIN EV */
extern TIM_HandleTypeDef htim1;
extern TIM_HandleTypeDef htim2;
extern uint16_t raw_ADC[];
extern uint16_t filter_incr;
extern uint64_t filt_acc;
extern uint16_t filtered_ADC;
extern uint16_t inc_tester;

/* USER CODE END EV */

/******************************************************************************/
/*           Cortex-M3 Processor Interruption and Exception Handlers          */
/******************************************************************************/
/**
  * @brief This function handles Non maskable interrupt.
  */
void NMI_Handler(void)
{
  /* USER CODE BEGIN NonMaskableInt_IRQn 0 */

  /* USER CODE END NonMaskableInt_IRQn 0 */
  /* USER CODE BEGIN NonMaskableInt_IRQn 1 */

  /* USER CODE END NonMaskableInt_IRQn 1 */
}

/**
  * @brief This function handles Hard fault interrupt.
  */
void HardFault_Handler(void)
{
  /* USER CODE BEGIN HardFault_IRQn 0 */

  /* USER CODE END HardFault_IRQn 0 */
  while (1)
  {
    /* USER CODE BEGIN W1_HardFault_IRQn 0 */
    /* USER CODE END W1_HardFault_IRQn 0 */
  }
}

/**
  * @brief This function handles Memory management fault.
  */
void MemManage_Handler(void)
{
  /* USER CODE BEGIN MemoryManagement_IRQn 0 */

  /* USER CODE END MemoryManagement_IRQn 0 */
  while (1)
  {
    /* USER CODE BEGIN W1_MemoryManagement_IRQn 0 */
    /* USER CODE END W1_MemoryManagement_IRQn 0 */
  }
}

/**
  * @brief This function handles Prefetch fault, memory access fault.
  */
void BusFault_Handler(void)
{
  /* USER CODE BEGIN BusFault_IRQn 0 */

  /* USER CODE END BusFault_IRQn 0 */
  while (1)
  {
    /* USER CODE BEGIN W1_BusFault_IRQn 0 */
    /* USER CODE END W1_BusFault_IRQn 0 */
  }
}

/**
  * @brief This function handles Undefined instruction or illegal state.
  */
void UsageFault_Handler(void)
{
  /* USER CODE BEGIN UsageFault_IRQn 0 */

  /* USER CODE END UsageFault_IRQn 0 */
  while (1)
  {
    /* USER CODE BEGIN W1_UsageFault_IRQn 0 */
    /* USER CODE END W1_UsageFault_IRQn 0 */
  }
}

/**
  * @brief This function handles System service call via SWI instruction.
  */
void SVC_Handler(void)
{
  /* USER CODE BEGIN SVCall_IRQn 0 */

  /* USER CODE END SVCall_IRQn 0 */
  /* USER CODE BEGIN SVCall_IRQn 1 */

  /* USER CODE END SVCall_IRQn 1 */
}

/**
  * @brief This function handles Debug monitor.
  */
void DebugMon_Handler(void)
{
  /* USER CODE BEGIN DebugMonitor_IRQn 0 */

  /* USER CODE END DebugMonitor_IRQn 0 */
  /* USER CODE BEGIN DebugMonitor_IRQn 1 */

  /* USER CODE END DebugMonitor_IRQn 1 */
}

/**
  * @brief This function handles Pendable request for system service.
  */
void PendSV_Handler(void)
{
  /* USER CODE BEGIN PendSV_IRQn 0 */

  /* USER CODE END PendSV_IRQn 0 */
  /* USER CODE BEGIN PendSV_IRQn 1 */

  /* USER CODE END PendSV_IRQn 1 */
}

/**
  * @brief This function handles System tick timer.
  */
void SysTick_Handler(void)
{
  /* USER CODE BEGIN SysTick_IRQn 0 */

  /* USER CODE END SysTick_IRQn 0 */
  HAL_IncTick();
  /* USER CODE BEGIN SysTick_IRQn 1 */

  /* USER CODE END SysTick_IRQn 1 */
}

/******************************************************************************/
/* STM32F1xx Peripheral Interrupt Handlers                                    */
/* Add here the Interrupt Handlers for the used peripherals.                  */
/* For the available peripheral interrupt handler names,                      */
/* please refer to the startup file (startup_stm32f1xx.s).                    */
/******************************************************************************/

/**
  * @brief This function handles EXTI line[9:5] interrupts.
  */
void EXTI9_5_IRQHandler(void)
{
  /* USER CODE BEGIN EXTI9_5_IRQn 0 */

  /* USER CODE END EXTI9_5_IRQn 0 */
  HAL_GPIO_EXTI_IRQHandler(BUT_4_Pin);
  HAL_GPIO_EXTI_IRQHandler(BUT_3_Pin);
  HAL_GPIO_EXTI_IRQHandler(BUT_2_Pin);
  HAL_GPIO_EXTI_IRQHandler(BUT_1_Pin);
  /* USER CODE BEGIN EXTI9_5_IRQn 1 */
#ifdef defSettingsNewButtonsHandler
    if(!last_down_button && !button_cool_down_counter && !to_hold_counter && !button_status ){ // это первое срабатывание прерывания
    	if (!HAL_GPIO_ReadPin(BUT_1_GPIO_Port, BUT_1_Pin)){
    		last_down_button = defButtonMode;
    	} else	if (!HAL_GPIO_ReadPin(BUT_2_GPIO_Port, BUT_2_Pin)){
    		last_down_button = defButtonUp;
    	} else	if (!HAL_GPIO_ReadPin(BUT_3_GPIO_Port, BUT_3_Pin)){
    		last_down_button = defButtonDown;
    	} else	if (!HAL_GPIO_ReadPin(BUT_4_GPIO_Port, BUT_4_Pin)){
    		last_down_button = defButtonEnter;
    	}
    	to_hold_counter = defToHoldMS;
    }

#else
    if (!button_status && !play_note_cycles && !button_cool_down_counter){
    	if (!HAL_GPIO_ReadPin(BUT_1_GPIO_Port, BUT_1_Pin)){
    		button_status = defButtonMode;
    	} else	if (!HAL_GPIO_ReadPin(BUT_2_GPIO_Port, BUT_2_Pin)){
    		button_status = defButtonUp;
    	} else	if (!HAL_GPIO_ReadPin(BUT_3_GPIO_Port, BUT_3_Pin)){
    		button_status = defButtonDown;
    	} else	if (!HAL_GPIO_ReadPin(BUT_4_GPIO_Port, BUT_4_Pin)){
    		button_status = defButtonEnter;
    	}
	  //play_note_cycles = 100;
	  play_note_cycles = 10;
	  play_note = defDo;
	  button_cool_down_counter = 500;
	  //play_NOTE(defDo, 250);
  }
#endif
  /* USER CODE END EXTI9_5_IRQn 1 */
}

/**
  * @brief This function handles TIM1 update interrupt.
  */
void TIM1_UP_IRQHandler(void)
{
  /* USER CODE BEGIN TIM1_UP_IRQn 0 */
	/*
	 *	тактирование от APB1 - 72МГц
	 *	предделитель 71 + 1 = 72 -> 1МГц
	 *	перезагрузка 1000 -> 1КГц
	 *	между вызовами 1 мСек
	 *	весь цикл измерения частотой 1000 Гц
	 * */


  /* USER CODE END TIM1_UP_IRQn 0 */
  HAL_TIM_IRQHandler(&htim1);
  /* USER CODE BEGIN TIM1_UP_IRQn 1 */
	if (filter_incr == defMaxFilterRange - 1){
		filter_incr = 0;
	} else {
		filter_incr++;
	}

	//быстрый расчёт
	filt_acc = filt_acc - raw_ADC[filter_incr];
	raw_ADC[filter_incr] = get_ADC_data();
	filt_acc = filt_acc + raw_ADC[filter_incr];
	filtered_ADC = filt_acc / defMaxFilterRange;

#ifdef defSettingsNewButtonsHandler
	var8_1 = 0;
	var8_1 = !HAL_GPIO_ReadPin(BUT_1_GPIO_Port, BUT_1_Pin) ? var8_1 + defButtonMode : var8_1;
	var8_1 = !HAL_GPIO_ReadPin(BUT_2_GPIO_Port, BUT_2_Pin) ? var8_1 + defButtonUp : var8_1;
	var8_1 = !HAL_GPIO_ReadPin(BUT_3_GPIO_Port, BUT_3_Pin) ? var8_1 + defButtonDown : var8_1;
	var8_1 = !HAL_GPIO_ReadPin(BUT_4_GPIO_Port, BUT_4_Pin) ? var8_1 + defButtonEnter : var8_1;

	if(to_hold_counter && last_down_button){ // если идёт накопление удержания
		if (var8_1 & last_down_button){ // кнопка всё ещё зажта
			to_hold_counter--;
		} else {	//	кнопка была отпущена до инициации зажатия
			button_status = last_down_button;
			to_hold_counter = 0;
			last_down_button = 0;
		}
	}

	if (last_down_button && !to_hold_counter){ // условие окончания удержания
		button_status = last_down_button << 4;	//	выставляем бит удержания кнопки
		to_hold_counter = 0;
		last_down_button = 0;
	}

	if (to_hold_counter && (!last_down_button)){ // исключение на всякий случай
		to_hold_counter = 0;
	}


#else
	if(play_note & play_note_cycles){
		HAL_TIM_PWM_Start_IT(&htim2, TIM_CHANNEL_1);
		TIM3->ARR = 100000/play_note;
		TIM3->CCR1 = 100000/play_note/2;
		play_note = 0;
	}
	if (play_note_cycles){
		play_note_cycles--;
	} else {
		HAL_TIM_PWM_Stop_IT(&htim2, TIM_CHANNEL_1);
	}
	if (button_cool_down_counter)
	{
		button_cool_down_counter--;
	}
#endif

#ifdef	defSettingsNewBeepSignature
	if(play_note_frequency & play_note_cycles){
		HAL_TIM_PWM_Start_IT(&htim2, TIM_CHANNEL_1);
		TIM2->ARR = play_note_frequency;
		TIM2->CCR1 = play_note_frequency/2;
		play_note_frequency = 0;
	}
	if (play_note_cycles > 1){
		play_note_cycles--;
	} else if (play_note_cycles == 1){
		play_note_cycles = 0;
		HAL_TIM_PWM_Stop_IT(&htim2, TIM_CHANNEL_1);
	}
#endif

  /* USER CODE END TIM1_UP_IRQn 1 */
}

/* USER CODE BEGIN 1 */

/* USER CODE END 1 */
