#ifndef AX_IMU_BUS_H
#define AX_IMU_BUS_H

#include <stdint.h>

#define AX_IMU_BUS_SOFT      0
#define AX_IMU_BUS_HW        1
#define AX_IMU_BUS_HW_DMA    2
#ifndef AX_IMU_BUS
#define AX_IMU_BUS AX_IMU_BUS_SOFT
#endif

extern volatile uint32_t g_imu_bus_errors, g_imu_bus_recoveries, g_imu_overruns;

void AX_IMU_BusInit(void);

#if AX_IMU_BUS == AX_IMU_BUS_HW_DMA
uint8_t AX_IMU_DMAActive(void);
uint8_t AX_IMU_DMAStart(uint8_t *packet, uint8_t len);
uint8_t AX_IMU_DMAFinish(uint8_t abort);
void AX_IMU_DMATick(void);
#endif

#endif
