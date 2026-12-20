#ifndef AX_VIN_H
#define AX_VIN_H

#include "stm32f10x.h"

/* Set after comparing one reading with a meter: 1000 * meter mV / reported mV. */
#define AX_VIN_TRIM_PER_MILLE 1000u

void AX_VIN_Init(void);
uint16_t AX_VIN_ReadMillivolts(void);
uint8_t AX_VIN_BatteryPresent(void);

#endif
