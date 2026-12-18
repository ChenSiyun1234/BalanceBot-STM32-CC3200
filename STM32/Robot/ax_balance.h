/* ax_balance.h - STM32 self-balancing cart firmware (adapted from XTARK OpenCTR). */


/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __AX_BALANCE_H
#define __AX_BALANCE_H

/* Includes ------------------------------------------------------------------*/	 
#include "stm32f10x.h"

/* One control step; see ax_balance.c. The IMU interrupt calls it, and so does the PC-side simulation. */
void Balance_ControlStep(uint8_t fresh);
void Balance_IMUTick(void);



#endif


