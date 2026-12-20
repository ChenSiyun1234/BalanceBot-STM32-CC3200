#include "ax_board.h"
#if AX_USE_CURRENT
#include <stddef.h>
#include "stm32f10x.h"
#include "ax_current.h"
#include "ax_vin.h"
#include "ax_delay.h"

static volatile uint16_t buffer[2 * AX_CURRENT_WORDS];
static volatile uint8_t motors;

/* Same free-running counter as sonar. Never reset it here. */
#ifndef DWT
typedef struct { volatile uint32_t CTRL, CYCCNT; } CurrentDWT;
#define DWT ((CurrentDWT *)0xE0001000UL)
#endif

uint32_t AX_CURRENT_Cycles(void)
{
	return DWT->CYCCNT;
}

void AX_CURRENT_WaitMs(void)
{
	AX_Delayms(1);
}

uint8_t AX_CURRENT_DmaPending(void)
{
	return DMA_GetFlagStatus(DMA1_FLAG_GL1);
}

void DMA1_Channel1_IRQHandler(void)
{
	uint32_t event = DMA1->ISR & (DMA1_IT_HT1 | DMA1_IT_TC1 | DMA1_IT_TE1);
	if (!event) return;
	DMA_ClearITPendingBit(event);
	if (event == DMA1_IT_HT1)
		AX_CURRENT_Window(buffer, motors);
	else if (event == DMA1_IT_TC1)
		AX_CURRENT_Window(buffer + AX_CURRENT_WORDS, motors);
	else
		AX_CURRENT_Window(NULL, motors);  /* missed a boundary or transfer failed */
}

/* Start on VIN alone. Both configurations fill a half in the same time. */
void AX_CURRENT_StartDMA(uint8_t with_motors)
{
	ADC_InitTypeDef adc;
	DMA_InitTypeDef dma;
	/* Let the balance loop preempt us. A half lasts 2.898 ms vs 2.4 ms for a step. */
	NVIC_InitTypeDef irq = {DMA1_Channel1_IRQn, 7, 0, ENABLE};

	if (with_motors)
	{
		GPIO_InitTypeDef pin = {AX_CURRENT_A_PIN, GPIO_Speed_2MHz, GPIO_Mode_AIN};
		if (motors) return;
		RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB, ENABLE);
		GPIO_Init(AX_CURRENT_A_PORT, &pin);
		pin.GPIO_Pin = AX_CURRENT_B_PIN;
		GPIO_Init(AX_CURRENT_B_PORT, &pin);
	}

	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CTRL |= 1u;
	RCC_AHBPeriphClockCmd(RCC_AHBPeriph_DMA1, ENABLE);
	ADC_Cmd(ADC1, DISABLE);
	DMA_DeInit(DMA1_Channel1);
	(void)ADC_GetConversionValue(ADC1);  /* discard the last VIN-only conversion */
	motors = with_motors;
	DMA_StructInit(&dma);
	dma.DMA_PeripheralBaseAddr = (uint32_t)&ADC1->DR;
	dma.DMA_MemoryBaseAddr = (uint32_t)buffer;
	dma.DMA_BufferSize = 2 * AX_CURRENT_WORDS;
	dma.DMA_MemoryInc = DMA_MemoryInc_Enable;
	dma.DMA_PeripheralDataSize = DMA_PeripheralDataSize_HalfWord;
	dma.DMA_MemoryDataSize = DMA_MemoryDataSize_HalfWord;
	dma.DMA_Mode = DMA_Mode_Circular;
	dma.DMA_Priority = DMA_Priority_High;
	DMA_Init(DMA1_Channel1, &dma);
	DMA_ITConfig(DMA1_Channel1, DMA_IT_HT | DMA_IT_TC | DMA_IT_TE, ENABLE);
	NVIC_Init(&irq);
	DMA_Cmd(DMA1_Channel1, ENABLE);

	ADC_StructInit(&adc);
	adc.ADC_ExternalTrigConv = ADC_ExternalTrigConv_None;
	adc.ADC_ContinuousConvMode = ENABLE;
	adc.ADC_ScanConvMode = ENABLE;
	adc.ADC_NbrOfChannel = motors ? 3 : 1;
	ADC_Init(ADC1, &adc);
	ADC_RegularChannelConfig(ADC1, AX_VIN_CHANNEL, 1, ADC_SampleTime_239Cycles5);
	if (motors)
	{
		ADC_RegularChannelConfig(ADC1, AX_CURRENT_A_CHANNEL, 2, ADC_SampleTime_239Cycles5);
		ADC_RegularChannelConfig(ADC1, AX_CURRENT_B_CHANNEL, 3, ADC_SampleTime_239Cycles5);
	}
	ADC_DMACmd(ADC1, ENABLE);
	ADC_Cmd(ADC1, ENABLE);
	AX_Delayus(2);
	ADC_SoftwareStartConvCmd(ADC1, ENABLE);
	AX_Delayms(3);  /* first half */
}
#endif
