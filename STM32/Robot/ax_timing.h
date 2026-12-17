/* PA0 is free in xproject.uvprojx: main.c and the built ax_motor.c,
 * ax_encoder.c, ax_uart1.c, ax_uart2.c, ax_mpu6050.c, OLED.c, ax_ursc.c,
 * ax_led.c and ax_sys.c leave it unused. TIM2 CH1 is remapped to PA15 and
 * USART2 hardware flow control is off. PA0 also serves as WKUP, ADC12_IN0,
 * TIM2_CH1/ETR and USART2_CTS. PA0 is not 5 V tolerant.
 */
#ifndef AX_TIMING_H
#define AX_TIMING_H

#ifndef AX_TIMING_PROBE
#define AX_TIMING_PROBE 0
#endif

#if AX_TIMING_PROBE
#include "stm32f10x.h"

/* This CMSIS predates the DWT definitions used by newer headers. */
#ifndef DWT
typedef struct
{
    volatile uint32_t CTRL;
    volatile uint32_t CYCCNT;
} AX_TIMING_DWT;
#define DWT ((AX_TIMING_DWT *)0xE0001000UL)
#endif
#ifndef DWT_CTRL_CYCCNTENA_Msk
#define DWT_CTRL_CYCCNTENA_Msk (1UL << 0)
#endif

static __INLINE void AX_TIMING_Init(void)
{
    GPIO_InitTypeDef gpio;

    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
    GPIOA->BRR = GPIO_Pin_0;
    gpio.GPIO_Pin = GPIO_Pin_0;
    gpio.GPIO_Mode = GPIO_Mode_Out_PP;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(GPIOA, &gpio);

    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

void AX_TIMING_PrintSamples(void);
#define AX_TIMING_Drain() AX_TIMING_PrintSamples();

/* Instantiate the ring once, in the balance ISR's translation unit. */
#ifdef AX_TIMING_IMPLEMENTATION
#include <stdio.h>

#define AX_TIMING_CAPACITY 64u

typedef struct
{
    uint32_t period;
    uint32_t duration;
} AX_TIMING_Sample;

static volatile AX_TIMING_Sample ax_timing_samples[AX_TIMING_CAPACITY];
static volatile uint32_t ax_timing_head, ax_timing_tail, ax_timing_dropped;

static __INLINE void AX_TIMING_Record(uint32_t t0, uint32_t t1)
{
    static uint32_t previous_t0;
    static uint8_t have_previous;
    uint32_t period, head, slot;

    period = t0 - previous_t0;
    previous_t0 = t0;
    if (!have_previous)
    {
        have_previous = 1;
        return;
    }

    head = ax_timing_head;
    if (head - ax_timing_tail == AX_TIMING_CAPACITY)
    {
        ++ax_timing_dropped;
        return;
    }

    slot = head & (AX_TIMING_CAPACITY - 1u);
    /* Publish the slot after both volatile writes are visible to the task. */
    ax_timing_samples[slot].period = period;
    ax_timing_samples[slot].duration = t1 - t0;
    ax_timing_head = head + 1u;
}

void AX_TIMING_PrintSamples(void)
{
    static uint32_t reported_drops;
    uint32_t tail, slot, period, duration, dropped;

    while ((tail = ax_timing_tail) != ax_timing_head)
    {
        slot = tail & (AX_TIMING_CAPACITY - 1u);
        period = ax_timing_samples[slot].period;
        duration = ax_timing_samples[slot].duration;
        ax_timing_tail = tail + 1u;
        printf("TP %lu %lu\r\n", (unsigned long)period, (unsigned long)duration);
    }
    dropped = ax_timing_dropped;
    if (dropped != reported_drops)
    {
        printf("TD %lu\r\n", (unsigned long)dropped);
        reported_drops = dropped;
    }
}

#define AX_TIMING_ISR_LOCALS() uint32_t ax_timing_t0;
#define AX_TIMING_ISR_BEGIN() do { \
    GPIOA->BSRR = GPIO_Pin_0; \
    ax_timing_t0 = DWT->CYCCNT; \
} while (0);
#define AX_TIMING_ISR_END() do { \
    uint32_t ax_timing_t1 = DWT->CYCCNT; \
    GPIOA->BRR = GPIO_Pin_0; \
    AX_TIMING_Record(ax_timing_t0, ax_timing_t1); \
} while (0);
#endif

#else
#define AX_TIMING_Init()
#define AX_TIMING_Drain()
#define AX_TIMING_ISR_LOCALS()
#define AX_TIMING_ISR_BEGIN()
#define AX_TIMING_ISR_END()
#endif

#endif
