/* ax_led.c - on-board LED (PC13) on the STM32F103C8T6 core board. */


#include "ax_led.h"


#ifdef AX_LED_PIN
void AX_LED_Init(void)
{
	GPIO_InitTypeDef GPIO_InitStructure;

	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC, ENABLE);

	GPIO_InitStructure.GPIO_Pin   = AX_LED_PIN;
	GPIO_InitStructure.GPIO_Mode  = GPIO_Mode_Out_PP;
	GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOC, &GPIO_InitStructure);

	GPIO_SetBits(GPIOC, AX_LED_PIN);   /* off (active low) */
}
#endif
