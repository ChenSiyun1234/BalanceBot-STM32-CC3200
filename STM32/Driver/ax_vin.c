#include "ax_board.h"

#ifdef AX_VIN_PIN
#include "ax_vin.h"
#include "ax_delay.h"

#define ADC_POLLS 4096u

static uint8_t calibrated;
static uint16_t last_mv;

void AX_VIN_Init(void)
{
	GPIO_InitTypeDef pin = {AX_VIN_PIN, GPIO_Speed_2MHz, GPIO_Mode_AIN};
	ADC_InitTypeDef adc;
	unsigned polls;

	RCC_ADCCLKConfig(RCC_PCLK2_Div6);  /* 12 MHz */
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA | RCC_APB2Periph_ADC1, ENABLE);
	GPIO_Init(GPIOA, &pin);

	ADC_StructInit(&adc);
	adc.ADC_ExternalTrigConv = ADC_ExternalTrigConv_None;
	ADC_Init(ADC1, &adc);
	ADC_Cmd(ADC1, ENABLE);
	AX_Delayus(2);

	ADC_ResetCalibration(ADC1);
	for (polls = 0; ADC_GetResetCalibrationStatus(ADC1); ++polls)
		if (polls == ADC_POLLS) return;

	ADC_StartCalibration(ADC1);
	for (polls = 0; ADC_GetCalibrationStatus(ADC1); ++polls)
		if (polls == ADC_POLLS) return;
	calibrated = 1;
}

uint16_t AX_VIN_ReadMillivolts(void)
{
	if (!calibrated) return 0;

	/* Schedule this conversion around TIM1 when ADC1 also samples motor current. */
	ADC_RegularChannelConfig(ADC1, AX_VIN_CHANNEL, 1, ADC_SampleTime_239Cycles5);
	ADC_ClearFlag(ADC1, ADC_FLAG_EOC);
	ADC_SoftwareStartConvCmd(ADC1, ENABLE);
	for (unsigned polls = 0; polls < ADC_POLLS; ++polls)
	{
		if (ADC_GetFlagStatus(ADC1, ADC_FLAG_EOC))
		{
			uint32_t raw = ADC_GetConversionValue(ADC1);
			/* 100k over 10k, 3.3 V reference. */
			uint32_t full_scale = 3300u * 11u * AX_VIN_TRIM_PER_MILLE / 1000u;
			last_mv = (raw * full_scale + 2047u) / 4095u;
			return last_mv;
		}
	}
	last_mv = 0;
	return 0;
}

uint8_t AX_VIN_BatteryPresent(void)
{
	return last_mv > 5000u;
}
#endif
