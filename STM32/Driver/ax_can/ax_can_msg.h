#ifndef AX_CAN_MSG_H
#define AX_CAN_MSG_H

#include <stdint.h>

enum {
	AX_CAN_DRIVE = 0x100,
	AX_CAN_MOTION = 0x200,
	AX_CAN_MOTORS,
	AX_CAN_POWER,
	AX_CAN_HEARTBEAT
};

/* Raw integers on the wire. The DBC applies the physical scales, including encoder B's sign. */
typedef struct {
	int16_t tilt, gyro, enc_a, enc_b;
} AX_CAN_Motion;

typedef struct {
	int16_t left, right;
	uint8_t armed, fell, test;
} AX_CAN_Motors;

typedef struct {
	uint16_t mv;
	int16_t ma_a, ma_b;
} AX_CAN_Power;

typedef struct {
	uint32_t seconds;
	uint8_t tec, rec, lec, bus_off;
	uint16_t dropped;
} AX_CAN_Heartbeat;

typedef struct {
	int16_t forward, turn;
	uint8_t counter;
} AX_CAN_Drive;

void AX_CAN_PackMotion(uint8_t *p, const AX_CAN_Motion *m);
void AX_CAN_UnpackMotion(const uint8_t *p, AX_CAN_Motion *m);
void AX_CAN_PackMotors(uint8_t *p, const AX_CAN_Motors *m);
void AX_CAN_UnpackMotors(const uint8_t *p, AX_CAN_Motors *m);
void AX_CAN_PackPower(uint8_t *p, const AX_CAN_Power *m);
void AX_CAN_UnpackPower(const uint8_t *p, AX_CAN_Power *m);
void AX_CAN_PackHeartbeat(uint8_t *p, const AX_CAN_Heartbeat *m);
void AX_CAN_UnpackHeartbeat(const uint8_t *p, AX_CAN_Heartbeat *m);
void AX_CAN_PackDrive(uint8_t *p, const AX_CAN_Drive *m);
void AX_CAN_UnpackDrive(const uint8_t *p, AX_CAN_Drive *m);

typedef struct {
	uint16_t prescaler;
	uint8_t bs1, bs2;
} AX_CAN_Timing;

/* Actual counts, SJW = 1 tq. Returns 1 on an exact match at 36 MHz. */
uint8_t AX_CAN_BitTiming(uint32_t rate, AX_CAN_Timing *t);

/* Port boundary. RX has one producer (FIFO0) and one consumer (control task). */
void AX_CAN_Receive(const uint8_t *p, uint8_t dlc);
void AX_CAN_Flush(void);
uint8_t AX_CAN_PollTx(uint8_t cancel, uint16_t *dropped);
void AX_CAN_StartTx(unsigned i, uint16_t id, const uint8_t *p);
void AX_CAN_ReadErrors(AX_CAN_Heartbeat *m);

#endif
