#include "ax_board.h"
#if AX_USE_ICM42688

#include "ax_icm42688.h"
#include "ax_delay.h"
#include "ax_vin.h"

uint8_t AX_ICM42688_Powered(void)
{
	return AX_VIN_BatteryPresent();
}

void AX_ICM42688_Wait(uint16_t ms)
{
	AX_Delayms(ms);
}

void AX_ICM42688_EnableIRQ(void)
{
	GPIO_InitTypeDef pin = {GPIO_Pin_5, GPIO_Speed_2MHz, GPIO_Mode_IN_FLOATING};
	EXTI_InitTypeDef line = {EXTI_Line5, EXTI_Mode_Interrupt, EXTI_Trigger_Falling, ENABLE};
	NVIC_InitTypeDef irq = {EXTI9_5_IRQn, 6, 0, ENABLE};

	/* INT1 drives both levels now. Leave PB5 without a pull-up on USB. */
	RCC_APB2PeriphClockCmd(AX_IMU_INT_CLOCK | RCC_APB2Periph_AFIO, ENABLE);
	GPIO_Init(AX_IMU_INT_PORT, &pin);
	GPIO_EXTILineConfig(AX_IMU_INT_SOURCE, GPIO_PinSource5);
	EXTI_ClearITPendingBit(EXTI_Line5);
	EXTI_Init(&line);
	NVIC_Init(&irq);
}

#endif
