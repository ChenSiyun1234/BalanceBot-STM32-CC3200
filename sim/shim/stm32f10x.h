#pragma once
#include <stdint.h>

typedef void *TaskHandle_t;
#define RESET 0
#define EXTI_GetITStatus(line) RESET
#define EXTI_ClearITPendingBit(line) ((void)0)
#define __disable_irq() ((void)0)
#define __enable_irq() ((void)0)
#define FLASH_Unlock() ((void)0)
#define FLASH_Lock() ((void)0)
#define FLASH_ErasePage(addr) memset((void *)(addr), 0xff, sizeof flash_page)
#define FLASH_ProgramHalfWord(addr, value) (*(uint16_t *)(addr) = (value))
extern uint16_t flash_page[512];
#define CFG_ADDR ((uintptr_t)flash_page)
