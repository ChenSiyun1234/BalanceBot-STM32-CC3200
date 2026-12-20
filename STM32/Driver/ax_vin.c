#include "ax_board.h"

#ifdef AX_VIN_PIN
#include "ax_vin.h"
#include "ax_delay.h"

#define ADC_POLLS 4096u

#if AX_USE_CURRENT
#include "ax_current.h"
#else
static uint8_t calibrated;
static uint16_t last_mv;
#endif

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
#if AX_USE_CURRENT
	AX_CURRENT_StartDMA(0);
#else
	calibrated = 1;
#endif
}

#if !AX_USE_CURRENT
uint16_t AX_VIN_ReadMillivolts(void)
{
	if (!calibrated) return 0;

	ADC_RegularChannelConfig(ADC1, AX_VIN_CHANNEL, 1, ADC_SampleTime_239Cycles5);
	ADC_ClearFlag(ADC1, ADC_FLAG_EOC);
	ADC_SoftwareStartConvCmd(ADC1, ENABLE);
	for (unsigned polls = 0; polls < ADC_POLLS; ++polls)
	{
		if (ADC_GetFlagStatus(ADC1, ADC_FLAG_EOC))
		{
			last_mv = AX_VIN_Convert(ADC_GetConversionValue(ADC1));
			return last_mv;
		}
	}
	last_mv = 0;
	return 0;
}

uint8_t AX_VIN_BatteryPresent(void)
{
	return last_mv > AX_VIN_PRESENT_MV;
}
#endif
#endif
