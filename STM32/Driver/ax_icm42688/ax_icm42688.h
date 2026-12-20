#ifndef AX_ICM42688_H
#define AX_ICM42688_H

#include <stdint.h>

/* PLACEHOLDER. Rows are cart x forward, y left, z up. Columns are chip XYZ.
   Point the nose up, then the left axle end up, then stand the cart upright.
   For each row put +1 where the chip reads +1 g, or -1 for -1 g. Check
   x cross y = z. Apply this once to both sensors, independent of the MPU. */
#define AX_ICM42688_MOUNT { \
	{ 1, 0, 0 }, \
	{ 0, 1, 0 }, \
	{ 0, 0, 1 }  \
}

/* Slow for the first bring-up. The chip takes 24 MHz (DS-000347 rev 1.8, Table 5);
   the bus offers 562.5 kHz below this ceiling. */
#define AX_ICM42688_SPI_HZ 1000000u

/* Init while disarmed after a VIN reading. Zero on success, retry later on failure. */
extern volatile uint8_t ax_icm_ready;
uint8_t AX_ICM42688_Init(void);

/* 1 for fresh raw gyro, raw accel and roll/pitch/yaw in 0.01 degree.
   On failure return 0 and keep the last outputs. */
uint8_t AX_ICM42688_GetData(int16_t *gyro, int16_t *acc, int16_t *angle);

/* Board hooks, in addition to the shared SPI bus. */
uint8_t AX_ICM42688_Powered(void);
void AX_ICM42688_Wait(uint16_t ms);
void AX_ICM42688_EnableIRQ(void);

#endif
