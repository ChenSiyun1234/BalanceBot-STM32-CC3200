/* PA0 is free in xproject.uvprojx: main.c and the built ax_motor.c,
 * ax_encoder.c, ax_uart1.c, ax_uart2.c, ax_mpu6050.c, OLED.c, ax_ursc.c,
 * ax_led.c and ax_sys.c leave it unused. TIM2 CH1 is remapped to PA15 and
 * USART2 hardware flow control is off. PA0 also serves as WKUP, ADC12_IN0,
 * TIM2_CH1/ETR and USART2_CTS. PA0 is not 5 V tolerant.
 * That is the breadboard. Rev A uses PB4, which is free once JTAG is released.
 */
#ifndef AX_TIMING_H
#define AX_TIMING_H

#ifndef AX_TIMING_PROBE
#define AX_TIMING_PROBE 0
#endif

#if AX_TIMING_PROBE
#include "stm32f10x.h"
#include "ax_board.h"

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

    RCC_APB2PeriphClockCmd(AX_PROBE_CLOCK, ENABLE);
    AX_PROBE_PORT->BRR = AX_PROBE_PIN;
    gpio.GPIO_Pin = AX_PROBE_PIN;
    gpio.GPIO_Mode = GPIO_Mode_Out_PP;
    gpio.GPIO_Speed = GPIO_Speed_50MHz;
    GPIO_Init(AX_PROBE_PORT, &gpio);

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
    uint32_t cpu, latency;
} AX_TIMING_Sample;

static volatile AX_TIMING_Sample ax_timing_samples[AX_TIMING_CAPACITY];
static volatile uint32_t ax_timing_head, ax_timing_tail, ax_timing_dropped;

static uint32_t ax_timing_t0, ax_timing_period, ax_timing_gap;

static __INLINE void AX_TIMING_Record(uint32_t latency)
{
    static uint8_t have_previous;
    uint32_t head, slot;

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
    /* Publish the slot after all volatile writes are visible to the task. */
    ax_timing_samples[slot].period = ax_timing_period;
    ax_timing_samples[slot].cpu = latency - ax_timing_gap;
    ax_timing_samples[slot].latency = latency;
    ax_timing_head = head + 1u;
}

void AX_TIMING_PrintSamples(void)
{
    static uint32_t reported_drops;
    uint32_t tail, slot, period, cpu, latency, dropped;
#if !AX_USE_ICM42688 && AX_IMU_BUS != AX_IMU_BUS_SOFT
    static uint32_t last_errors, last_recoveries, last_overruns;
    uint32_t mask = __get_PRIMASK();
    __disable_irq();
    uint32_t errors = g_imu_bus_errors, recoveries = g_imu_bus_recoveries, overruns = g_imu_overruns;
    __set_PRIMASK(mask);
    if (errors != last_errors || recoveries != last_recoveries || overruns != last_overruns)
    {
        printf("TE %lu %lu %lu\r\n", (unsigned long)errors, (unsigned long)recoveries, (unsigned long)overruns);
        last_errors = errors;
        last_recoveries = recoveries;
        last_overruns = overruns;
    }
#endif

#if AX_USE_EXTRAS
    for (unsigned i = 0; i < 5 && (tail = ax_timing_tail) != ax_timing_head; ++i)
#else
    while ((tail = ax_timing_tail) != ax_timing_head)
#endif
    {
        slot = tail & (AX_TIMING_CAPACITY - 1u);
        period = ax_timing_samples[slot].period;
        cpu = ax_timing_samples[slot].cpu;
        latency = ax_timing_samples[slot].latency;
        ax_timing_tail = tail + 1u;
        printf("TP %lu %lu %lu\r\n", (unsigned long)period, (unsigned long)cpu, (unsigned long)latency);
    }
    dropped = ax_timing_dropped;
    if (dropped != reported_drops)
    {
        printf("TD %lu\r\n", (unsigned long)dropped);
        reported_drops = dropped;
    }
}

#define AX_TIMING_ISR_BEGIN() do { \
    uint32_t previous = ax_timing_t0; \
    AX_PROBE_PORT->BSRR = AX_PROBE_PIN; \
    ax_timing_t0 = DWT->CYCCNT; \
    ax_timing_period = ax_timing_t0 - previous; \
    ax_timing_gap = 0; \
} while (0);
#define AX_TIMING_ISR_PAUSE() do { \
    ax_timing_gap = DWT->CYCCNT; \
    AX_PROBE_PORT->BRR = AX_PROBE_PIN; \
} while (0);
#define AX_TIMING_ISR_RESUME() do { \
    AX_PROBE_PORT->BSRR = AX_PROBE_PIN; \
    ax_timing_gap = DWT->CYCCNT - ax_timing_gap; \
} while (0);
#define AX_TIMING_ISR_END() do { \
    uint32_t latency = DWT->CYCCNT - ax_timing_t0; \
    AX_PROBE_PORT->BRR = AX_PROBE_PIN; \
    AX_TIMING_Record(latency); \
} while (0);
#endif

#else
#define AX_TIMING_Init()
#define AX_TIMING_Drain()
#define AX_TIMING_ISR_PAUSE()
#define AX_TIMING_ISR_RESUME()
#define AX_TIMING_ISR_BEGIN()
#define AX_TIMING_ISR_END()
#endif

#endif
