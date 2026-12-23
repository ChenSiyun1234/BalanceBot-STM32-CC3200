/* main.c - STM32F103C8T6 self-balancing cart
 *
 * Both: MPU6050 PB10/11, encoder A PA15/PB3, Bluetooth PA2/3, sonar PB0/PA12,
 *       TB6612 PWM PA8/11, direction PB12-15, STBY PA4, debug TX PA9.
 * Breadboard: INT PA5, encoder B PB4/5, OLED power PB6/7 and bus PB8/9,
 *             probe PA0, LED PC13, debug RX PA10.
 * Rev A: INT PB5, encoder B PB6/7, OLED PC14/15, probe PB4, battery PA0.
 *
 * The balance loop runs in the MPU6050 INT (EXTI9_5_IRQHandler, ax_balance.c).
 * FreeRTOS hosts the slower supervisor tasks (see ax_task.c).
 */

/* Includes ------------------------------------------------------------------*/
#include "stm32f10x.h"
#include <stdio.h>
#include "ax_robot.h"
#include "ax_cfg.h"
#include "ax_timing.h"
#if AX_BT_LINK
#include "ax_link.h"
#endif
#if AX_USE_EXTRAS
#include "ax_vin.h"
#endif
#if AX_USE_ICM42688
#include "ax_icm42688.h"
#endif
#if AX_USE_CURRENT
#include "ax_current.h"
static uint8_t zeroed;
#endif

#if AX_USE_CURRENT || AX_USE_ICM42688
#define START_TASK_PRIO		4
#else
#define START_TASK_PRIO		1
#endif
#define START_STK_SIZE		256
TaskHandle_t StartTask_Handler = NULL;
void Start_Task(void *pvParameters);

#define CONTROL_TASK_PRIO	5
#if AX_BT_LINK
#define CONTROL_STK_SIZE	320     /* it formats and reads the Bluetooth messages as well */
#else
#define CONTROL_STK_SIZE	256
#endif
TaskHandle_t Control_Task_Handle = NULL;
void Control_Task(void *pvParameters);

#define ULTRA_TASK_PRIO		4
#define ULTRA_STK_SIZE		128
TaskHandle_t Ultra_Task_Handle = NULL;
void Ultra_Task(void *pvParameters);

#define DISP_TASK_PRIO		3
#define DISP_STK_SIZE		128
TaskHandle_t Disp_Task_Handle = NULL;
void Disp_Task(void *pvParameters);

#if AX_USE_FLASH
#define HEARTBEAT_TASK_PRIO	4
#else
#define HEARTBEAT_TASK_PRIO	2
#endif
#define HEARTBEAT_STK_SIZE	128
TaskHandle_t Heartbeat_Task_Handle = NULL;
void Heartbeat_Task(void *pvParameters);


int main(void)
{
	NVIC_PriorityGroupConfig(NVIC_PriorityGroup_4);

	AX_MOTOR_Init();                          /* TB6612, motors held stopped */

	AX_DELAY_Init();

	AX_CFG_Load();   /* if a tuned config was saved (BT 'W'), load it over the code defaults */

	/* Cold-boot settle: let the 3.3V rail + MPU6050 finish powering up before we
	   init OLED/MPU. Without this settling delay, a cold battery start
	   runs MPU init too early -> it fails -> the DMP never loads -> the balance ISR
	   never fires and only the breadboard heartbeat blinks (a manual RESET "fixes" it
	   because the rails are already up). */
	AX_Delayms(1500);

	AX_JTAG_Set(JTAG_SWD_DISABLE);            /* free PA15/PB3/PB4 before the encoders and the PB4 probe are set up ... */
	AX_JTAG_Set(SWD_ENABLE);                  /* ... but keep SWD for flashing */

	AX_LED_Init();

	AX_UART1_Init(230400);                    /* debug printf */
#if AX_BT_LINK
	AX_UART2_Init(ax_bt_baud);                /* HC-05 Bluetooth, at the rate its setup below has saved */
#else
	AX_UART2_Init(AX_BT_BAUD);                /* HC-05 Bluetooth (9600 unless the module was changed) */
#endif

	AX_URSC_Init();                           /* HC-SR04 (TRIG PB0 / ECHO PA12) */

	AX_ENCODER_A_Init();                       /* TIM2 remap PA15/PB3 (after JTAG off) */
	AX_ENCODER_B_Init();

	OLED_Init();

#if AX_BT_LINK
	AX_LINK_SetupModule();                    /* only acts on an HC-05 started with its button held */
#endif

#if AX_TIMING_PROBE
	AX_TIMING_Init();
#endif

	/* Hold the output off during sensor setup. The ICM path waits for PutDown. */
	ax_robot_move_enable = 0;
#if AX_USE_EXTRAS
	AX_VIN_Init();
	AX_VIN_ReadMillivolts();
#endif
#if AX_USE_CURRENT
	ax_zeroing = !AX_VIN_BatteryPresent();   /* USB boot: hold off rearming until the first retry */
	zeroed = !ax_zeroing && !AX_CURRENT_Init() && !AX_CURRENT_Calibrate();
#endif
#if AX_USE_ICM42688
	AX_ICM42688_Init();
#else
	AX_MPU6050_Init();
	AX_MPU6050_DMP_Init();
	AX_Delayms(50);
#if AX_USE_CURRENT
	ax_robot_move_enable = !ax_zeroing && AX_VIN_BatteryPresent();
#else
	ax_robot_move_enable = 1;
#endif
#endif

	xTaskCreate((TaskFunction_t )Start_Task,
				(const char*    )"Start_Task",
				(uint16_t       )START_STK_SIZE,
				(void*          )NULL,
				(UBaseType_t    )START_TASK_PRIO,
				(TaskHandle_t*  )&StartTask_Handler);

	vTaskStartScheduler();

	while (1);
}


void Start_Task(void *pvParameters)
{
	AX_LED_On();

	OLED_Clear();
	OLED_ShowString(1, 1, " Balance  Cart  ");
	OLED_ShowString(2, 1, "  C8T6  STM32   ");
	OLED_ShowString(3, 1, " starting ...   ");

	taskENTER_CRITICAL();

	xTaskCreate((TaskFunction_t )Control_Task,
			(const char*    )"Control_Task",
			(uint16_t       )CONTROL_STK_SIZE,
			(void*          )NULL,
			(UBaseType_t    )CONTROL_TASK_PRIO,
			(TaskHandle_t*  )&Control_Task_Handle);

	xTaskCreate((TaskFunction_t )Ultra_Task,
			(const char*    )"Ultra_Task",
			(uint16_t       )ULTRA_STK_SIZE,
			(void*          )NULL,
			(UBaseType_t    )ULTRA_TASK_PRIO,
			(TaskHandle_t*  )&Ultra_Task_Handle);

	xTaskCreate((TaskFunction_t )Disp_Task,
			(const char*    )"Disp_Task",
			(uint16_t       )DISP_STK_SIZE,
			(void*          )NULL,
			(UBaseType_t    )DISP_TASK_PRIO,
			(TaskHandle_t*  )&Disp_Task_Handle);

	xTaskCreate((TaskFunction_t )Heartbeat_Task,
			(const char*    )"Heartbeat_Task",
			(uint16_t       )HEARTBEAT_STK_SIZE,
			(void*          )NULL,
			(UBaseType_t    )HEARTBEAT_TASK_PRIO,
			(TaskHandle_t*  )&Heartbeat_Task_Handle);

#if AX_USE_CURRENT || AX_USE_ICM42688
	taskEXIT_CRITICAL();
	/* Keep the long startup waits out of the 20 ms command task. */
	while (1)
	{
		if (!ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(200))) continue;
#if AX_USE_CURRENT
		if (!AX_VIN_BatteryPresent()) zeroed = 0;
		if (!zeroed && AX_VIN_BatteryPresent())
		{
			/* PutDown and the side test can both start the wheels. */
			taskENTER_CRITICAL();
			ax_zeroing = !ax_robot_move_enable && !ax_motors_on;
			taskEXIT_CRITICAL();
			if (ax_zeroing)
			{
				zeroed = !AX_CURRENT_Init() && !AX_CURRENT_Calibrate();
				ax_zeroing = 0;
			}
		}
#endif
#if AX_USE_ICM42688
		if (!ax_icm_ready && !ax_robot_move_enable && AX_VIN_BatteryPresent())
			AX_ICM42688_Init();
#endif
	}
#else
	vTaskDelete(StartTask_Handler);

	taskEXIT_CRITICAL();
#endif
}
