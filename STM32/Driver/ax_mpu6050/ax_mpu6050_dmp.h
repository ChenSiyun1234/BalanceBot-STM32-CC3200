/* ax_mpu6050_dmp.h - STM32 self-balancing cart firmware (adapted from XTARK OpenCTR). */
 
  
  
/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __AX_MPU6050_DMP_H
#define __AX_MPU6050_DMP_H

/* Includes ------------------------------------------------------------------*/
#include "stm32f10x.h"
#include "ax_imu_bus.h"

#if AX_IMU_BUS != AX_IMU_BUS_SOFT
extern volatile uint8_t ax_dmp_ready;
#endif
#if AX_IMU_BUS == AX_IMU_BUS_HW_DMA
uint8_t AX_MPU6050_DMP_Start(void);
uint8_t AX_MPU6050_DMP_Finish(int16_t *gyro, int16_t *acc, int16_t *angle);
#endif


void AX_MPU6050_DMP_Init(void);
uint8_t AX_MPU6050_DMP_GetData(int16_t *gyro, int16_t *acc, int16_t *angle);   /* 1 = a new sample arrived */
//void AX_MPU6050_DMP_GetData(int16_t *data);  

#endif


