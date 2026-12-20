#ifndef AX_VIN_H
#define AX_VIN_H

#include <stdint.h>

/* Set after comparing one reading with a meter: 1000 * meter mV / reported mV. */
#define AX_VIN_TRIM_PER_MILLE 1000u

#define AX_VIN_PRESENT_MV 5000u
#define AX_VIN_MAX_MV     15000u   /* above a 3S pack: not a battery reading */

static inline uint16_t AX_VIN_Convert(uint16_t raw)
{
	/* 100k over 10k, 3.3 V reference. */
	uint32_t full_scale = 3300u * 11u * AX_VIN_TRIM_PER_MILLE / 1000u;
	return (raw * full_scale + 2047u) / 4095u;
}

void AX_VIN_Init(void);
uint16_t AX_VIN_ReadMillivolts(void);
uint8_t AX_VIN_BatteryPresent(void);

#endif
