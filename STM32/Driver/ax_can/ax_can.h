#ifndef AX_CAN_H
#define AX_CAN_H

#include "ax_can_msg.h"

/* Call again with each VIN update. Zero means ready. Select silent loopback at startup. */
uint8_t AX_CAN_Init(uint8_t loopback);

/* From SysTick, including when the control task is late. */
void AX_CAN_Tick1ms(volatile int16_t *vx, volatile int16_t *vw);

/* From the end of the balance step. */
void AX_CAN_Record(AX_CAN_Motion motion, AX_CAN_Motors motors);

/* One task owns all sends and target changes. Drain before Bluetooth and avoidance. */
void AX_CAN_Control(uint8_t allow, volatile int16_t *vx, volatile int16_t *vw);
enum { AX_CAN_FORWARD = 1, AX_CAN_TURN = 2 };
void AX_CAN_Release(uint8_t axes);   /* before another source writes even the same value */
void AX_CAN_Send(uint16_t id, const uint8_t *p);
void AX_CAN_GetStatus(AX_CAN_Heartbeat *m);
void AX_CAN_SendState(void);
void AX_CAN_SendPower(uint16_t mv, int16_t ma_a, int16_t ma_b);
void AX_CAN_SendHeartbeat(void);

#endif
