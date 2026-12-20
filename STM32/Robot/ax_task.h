/* ax_task.h - STM32 self-balancing cart firmware (adapted from XTARK OpenCTR). */


/* Define to prevent recursive inclusion -------------------------------------*/
#ifndef __AX_TASK_H
#define __AX_TASK_H

/* Includes ------------------------------------------------------------------*/	 
#include "stm32f10x.h"
#include "ax_board.h"

#if AX_USE_FLASH
enum { LOG_OFF, LOG_MOUNT_REQUEST, LOG_MOUNTING, LOG_RECORDING, LOG_READ_REQUEST, LOG_ERASE_REQUEST,
       LOG_DUMPING, LOG_ERASING };
extern volatile uint8_t ax_log_state;
#endif

#endif


