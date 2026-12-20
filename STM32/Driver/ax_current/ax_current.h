#ifndef AX_CURRENT_H
#define AX_CURRENT_H

#include <stdint.h>

/* 1000 * meter current / reported current, after zeroing. */
#define AX_CURRENT_TRIM_A_PER_MILLE 1000
#define AX_CURRENT_TRIM_B_PER_MILLE 1000
#define AX_CURRENT_LIMIT_MA         3000

/* After AX_VIN_Init. Zero on success. Retry with battery power. */
uint8_t AX_CURRENT_Init(void);

/* Startup or task only, wheels still and drive off throughout. Zero on success.
   A refusal or timeout keeps both old offsets. Allow 80 ms with interrupts on. */
uint8_t AX_CURRENT_Calibrate(void);

#define AX_CURRENT_VALID  1u
#define AX_CURRENT_OVER_A 2u
#define AX_CURRENT_OVER_B 4u

/* Latest complete window. No valid bit means both outputs are zero. */
uint8_t AX_CURRENT_Read(int16_t *ma_a, int16_t *ma_b);

/* ADC1 port and DMA half-buffer handoff. */
#define AX_CURRENT_FRAMES 46u
#define AX_CURRENT_WORDS  (3u * AX_CURRENT_FRAMES)
void AX_CURRENT_StartDMA(uint8_t with_motors);
void AX_CURRENT_Window(const volatile uint16_t *raw, uint8_t motors);
uint8_t AX_CURRENT_DmaPending(void);
uint32_t AX_CURRENT_Cycles(void);
void AX_CURRENT_WaitMs(void);

#endif
