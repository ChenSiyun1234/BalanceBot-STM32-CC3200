/* ax_task.c - FreeRTOS tasks for the STM32F103C8T6 balance cart.
 *
 * The self-balancing loop does NOT live here - it runs in the IMU
 * data-ready interrupt (EXTI9_5_IRQHandler in ax_balance.c) at the IMU's hardware-timed
 * 200 Hz, so it keeps balancing regardless of task scheduling. These tasks are
 * the slower "supervisor" layer:
 *
 *   Control_Task   - HC-05 commands -> vx/vw targets + obstacle avoidance
 *   Ultra_Task     - ping the HC-SR04 and publish the distance
 *   Disp_Task      - update the OLED
 *   Heartbeat_Task - blink the breadboard LED or service the Rev A recorder
 */

/* Includes ------------------------------------------------------------------*/
#include "ax_task.h"
#include "ax_robot.h"

#include "ax_control.h"
#include "ax_avoid.h"
#include "ax_timing.h"
#include "ax_sysid.h"
#include "ax_board.h"
#ifdef AX_VIN_PIN
#include "ax_vin.h"
#endif

#if AX_USE_EXTRAS || AX_BT_LINK
static volatile uint16_t vin_mv;
#endif
#if AX_BT_LINK
#include "ax_link.h"
#endif
#if AX_USE_FLASH || AX_USE_ICM42688
#include "ax_spi.h"
#endif
#if AX_USE_CAN
#include "ax_can.h"
#endif
#if AX_USE_FLASH
volatile uint8_t ax_log_state;

/* Only Control prints. Heartbeat hands over the idle log until FE. */
static void dump_log(void)
{
	static uint32_t last_session, records;
	AX_SYSID_Sample s;
	uint32_t session;

	/* Skip empty sectors faster than we print records. */
	for (unsigned reads = 0, lines = 0; reads < 16 && lines < 3; ++reads)
	{
		int rc = AX_LOG_Next(&session, &s);
		if (rc == AX_LOG_PENDING) continue;
		if (rc != AX_LOG_RECORD)
		{
			printf("FE %lu %lu\r\n", (unsigned long)records, (unsigned long)AX_LOG_Dropped());
			records = 0;
			ax_log_state = rc < 0 ? LOG_OFF : LOG_RECORDING;
			break;
		}
		if (!records || session != last_session)
		{
			printf("FS %lu\r\n", (unsigned long)session);
			last_session = session;
		}
		printf("SL %u %d %d %d %d %d %d %u %d %d\r\n", (unsigned)s.seq,
		       s.tilt, s.gyro, s.enc_a, s.enc_b, s.pwm_l, s.pwm_r, (unsigned)s.flags, s.vx, s.vw);
		++records;
		++lines;
	}
}
#endif

/* Remote control + obstacle avoidance. Runs every 20 ms (AV_TICK in ax_avoid). */
void Control_Task(void* parameter)
{
#if AX_USE_EXTRAS
	TickType_t wake = xTaskGetTickCount();
	uint8_t phase = 0;
#endif
#if AX_USE_CAN
	uint8_t online = 0;
#endif
	while(1)
	{
#if AX_USE_EXTRAS
		if (phase % 5 == 0)
		{
			vin_mv = AX_VIN_ReadMillivolts();
#if AX_USE_FLASH || AX_USE_ICM42688
			AX_SPI_Init();   /* also releases the pins on battery loss */
#endif
#if AX_USE_FLASH
			if (ax_log_state == LOG_OFF && vin_mv > AX_VIN_PRESENT_MV)
				ax_log_state = LOG_MOUNT_REQUEST;
#endif
#if AX_USE_CAN
			online = !AX_CAN_Init(0);
#endif
#if AX_USE_CURRENT || AX_USE_ICM42688
			xTaskNotifyGive(StartTask_Handler);
#endif
		}
#endif
#if AX_USE_CAN
		AX_CAN_Control(online && ax_robot_move_enable && !AX_AVOID_IsActive() && !AX_SYSID_EXCITE,
		               &ax_robot_vx, &ax_robot_vw);
#endif
		AX_CTL_Cmd();        /* apply HC-05 commands (drive / toggle avoid / arm) */

		AX_AVOID_Update();   /* if avoidance is on + triggered, it drives vx/vw */

#if AX_USE_CAN
		if (AX_AVOID_IsActive()) AX_CAN_Release(AX_CAN_FORWARD | AX_CAN_TURN);
#endif
		/* Basic obstacle stop (always on, any mode): block forward when too close */
		if(ax_ultra_distance != 0 && ax_ultra_distance < 20 && ax_robot_vx > 0)
			ax_robot_vx = 0;

#if AX_USE_CAN
		if (online)
		{
			AX_CAN_SendState();
			if (phase % 5 == 0)
			{
#if AX_USE_CURRENT
				taskENTER_CRITICAL();
				int16_t ma_a = ax_current_ma_a, ma_b = ax_current_ma_b;
				taskEXIT_CRITICAL();
				AX_CAN_SendPower(vin_mv, ma_a, ma_b);
#else
				AX_CAN_SendPower(vin_mv, 0, 0);
#endif
			}
			if (phase == 1) AX_CAN_SendHeartbeat();
		}
#endif
#if AX_USE_FLASH
		if (ax_log_state == LOG_DUMPING)
		{
#if AX_BT_LINK
			if (!AX_LINK_Fetching())
#endif
			dump_log();
			AX_TIMING_Drain()
		}
		else
		{
#endif
		/* Serial PLOT stream over USART1 @230400 (~50 Hz): 6 numbers/line for a PC
		   serial plotter (Arduino Serial Plotter / SerialPlot).
		   ch1 = angle error from midpoint (0.01 deg; 0 = balanced)
		   ch2 = tilt rate (deg/s)
		   ch3 = left  wheel speed (mm/s)   ch4 = right wheel speed (mm/s)
		   ch5 = velocity-loop output       ch6 = turn-loop output (PWM counts)
		   VERIFY VELOCITY SIGN (V-only mode, vKi=0): push a wheel by hand -> ch5
		   (velocity_out) must OPPOSE the push and the motor must brake/fight you. If it
		   assists (runs away in the push direction), flip BOTH encoder signs in
		   ax_balance.c. ch3/ch4 are raw wheel speed; ch6 = turn-loop output. */
		printf("%d %d %d %d %d %d\r\n",
		       (int)(ax_balance_angle - ax_middle_angle),
		       (int)(ax_balance_gyro * 0.061f),
		       (int)(ax_wheel_vel_l * 1000),
		       (int)(ax_wheel_vel_r * 1000),
		       (int)ax_velocity_out,
		       (int)ax_turn_out);
		AX_TIMING_Drain()
#if AX_BT_LINK
		if (!AX_LINK_TakesLog())
#endif
		{ AX_SYSID_Drain() }
#if AX_USE_FLASH
		}
#endif
#if AX_BT_LINK
		AX_LINK_Tick(vin_mv);
#endif
#if AX_USE_EXTRAS
		phase = (phase + 1) % 50;
		vTaskDelayUntil(&wake, pdMS_TO_TICKS(20));
#else
		vTaskDelay(20);
#endif
	}
}


/* Ultrasonic ranging - ping the HC-SR04 and publish the distance (cm). */
void Ultra_Task(void* parameter)
{
	while(1)
	{
		ax_ultra_distance = (uint16_t)AX_URSC_GetDistance();  //trigger + time echo (bounded-blocking), cm
		vTaskDelay(50);                                       //~20 Hz (fresher for stop + scan)
	}
}


/* OLED status display - two views (BT 'D' toggles ax_disp_mode):
   RUN  = avoidance / distance / drive  (default for the operating phase)
   TUNE = the PID gains. */
void Disp_Task(void* parameter)
{
#if defined(AX_VIN_PIN) && !AX_USE_EXTRAS
	TickType_t last_read = xTaskGetTickCount() - configTICK_RATE_HZ;
	uint16_t tenths = 0;
	AX_VIN_Init();
#endif
	OLED_Clear();

	while (1)
	{
		static uint8_t last_mode = 0xFF;
#if AX_USE_EXTRAS
		uint16_t tenths = (vin_mv + 50u) / 100u;
#elif defined(AX_VIN_PIN)
		TickType_t now = xTaskGetTickCount();
		if (now - last_read >= configTICK_RATE_HZ)
		{
#if AX_BT_LINK
			vin_mv = AX_VIN_ReadMillivolts();
			tenths = (vin_mv + 50u) / 100u;
#else
			tenths = (AX_VIN_ReadMillivolts() + 50u) / 100u;
#endif
			last_read = now;
		}
#endif
		if (ax_disp_mode != last_mode) { OLED_Clear(); last_mode = ax_disp_mode; }  /* wipe stale chars on switch */

		if (ax_disp_mode == 0)
		{
			/* ---- RUN view: avoidance + ultrasonic + remote drive ---- */
			/* L1: avoidance state (4-char) + armed/fallen */
			OLED_ShowString(1, 1, "AV:");
			OLED_ShowString(1, 4, (char *)AX_AVOID_StateStr());   /* OLED API wants char*; the string isn't modified */
			OLED_ShowString(1, 9, ax_robot_move_enable ? "ARM " : "FALL");
			OLED_ShowString(1, 13, "    ");

			/* L2: ultrasonic distance (cm) */
			OLED_ShowString(2, 1, "Dist:");
			OLED_ShowNum(2, 6, ax_ultra_distance, 4);
#ifdef AX_VIN_PIN
			OLED_ShowString(2, 10, "cm ");
			OLED_ShowNum(2, 13, tenths / 10, 1);
			OLED_ShowChar(2, 14, '.');
			OLED_ShowNum(2, 15, tenths % 10, 1);
			OLED_ShowChar(2, 16, 'V');
#else
			OLED_ShowString(2, 10, "cm   ");
#endif

			/* L3: remote drive targets */
			OLED_ShowString(3, 1, "Vx:");
			OLED_ShowSignedNum(3, 4, ax_robot_vx, 3);
			OLED_ShowString(3, 8, " Vw:");
			OLED_ShowSignedNum(3, 12, ax_robot_vw, 3);

			/* L4: balance angle (deg) + loop state + flash status (L/S/X) */
			OLED_ShowString(4, 1, "A:");
			OLED_ShowSignedNum(4, 3, ax_balance_angle / 100, 3);
			OLED_ShowString(4, 8, ax_velocity_enable ? (ax_vel_sign > 0 ? "V+" : "V-") : "V0");
			OLED_ShowString(4, 11, ax_turn_enable ? "T1" : "T0");
			OLED_ShowString(4, 14, "  ");
			OLED_ShowString(4, 16, g_cfg_state == 1 ? "L" : g_cfg_state == 2 ? "S" : g_cfg_state == 3 ? "X" : " ");
		}
		else
		{
			/* ---- TUNE view: PID gains ---- */
			OLED_ShowString(1, 1, ax_velocity_enable ? (ax_vel_sign > 0 ? "V+" : "V-") : "V0");
			OLED_ShowString(1, 4, ax_turn_enable ? "T1" : "T0");
			OLED_ShowString(1, 7, ax_robot_move_enable ? "ARM " : "FALL");
			OLED_ShowString(1, 11, "Z:");
			OLED_ShowNum(1, 13, ax_deadzone, 4);

			OLED_ShowString(2, 1, "A:");
			OLED_ShowSignedNum(2, 3, ax_balance_angle / 100, 3);
			OLED_ShowString(2, 8, "M:");
			OLED_ShowSignedNum(2, 10, ax_middle_angle, 4);
			OLED_ShowString(2, 15, ax_midcal_enable ? "C" : " ");
			OLED_ShowString(2, 16, g_cfg_state == 1 ? "L" : g_cfg_state == 2 ? "S" : g_cfg_state == 3 ? "X" : " ");

			OLED_ShowString(3, 1, "P:");
			OLED_ShowNum(3, 3, ax_balance_kp, 4);
			OLED_ShowString(3, 8, "D:");
			OLED_ShowNum(3, 10, ax_balance_kd, 3);
			OLED_ShowString(3, 13, "   ");

			OLED_ShowString(4, 1, "vP:");
			OLED_ShowNum(4, 4, ax_velocity_kp, 5);
			OLED_ShowString(4, 9, "vI:");
			OLED_ShowNum(4, 12, ax_velocity_ki, 5);
		}

		vTaskDelay(100);
	}
}


#if AX_USE_FLASH
static void service_log(void)
{
	/* Only act on requests seen before draining the producer queue. */
	uint8_t state = ax_log_state;
	if (state == LOG_OFF || state == LOG_DUMPING) return;
	if (!AX_VIN_BatteryPresent())
	{
		ax_log_state = LOG_OFF;
		return;
	}
	if (state == LOG_MOUNT_REQUEST)
	{
		int rc = AX_LOG_Mount(sizeof(AX_SYSID_Sample), xTaskGetTickCount());
		ax_log_state = rc < 0 ? LOG_OFF : LOG_MOUNTING;
		return;
	}

	for (unsigned left = 8; left; )
	{
		unsigned cost = AX_LOG_ServiceCost();
		if (cost > left) break;
		left -= cost;
		int rc = AX_LOG_Service(xTaskGetTickCount());
		if (rc == AX_LOG_PENDING) continue;
		if (rc < 0)
			ax_log_state = LOG_OFF;
		else if (state == LOG_READ_REQUEST)
		{
			AX_LOG_Rewind();
			ax_log_state = LOG_DUMPING;
		}
		else if (state == LOG_ERASE_REQUEST)
			ax_log_state = AX_LOG_EraseAll() < 0 ? LOG_OFF : LOG_ERASING;
		else if (state == LOG_MOUNTING || state == LOG_ERASING)
			ax_log_state = LOG_RECORDING;
		break;
	}
}
#endif

/* Blink the breadboard LED (PC13) so it's obvious the firmware is running, or look after the
   Rev A recorder. No serial printing here: only Control_Task prints on USART1. */
void Heartbeat_Task(void* parameter)
{
#if AX_USE_FLASH
	TickType_t wake = xTaskGetTickCount();
	while (1)
	{
		service_log();
		vTaskDelayUntil(&wake, pdMS_TO_TICKS(2));
	}
#else
	while (1)
	{
		AX_LED_Toggle();
		vTaskDelay(500);
	}
#endif
}
