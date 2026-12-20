#include "ax_board.h"
#if AX_USE_CAN
#include "ax_can.h"
#include <stdatomic.h>
#include <string.h>

static void put16(uint8_t *p, uint16_t n)
{
	p[0] = (uint8_t)n;
	p[1] = (uint8_t)(n >> 8);
}

static uint16_t get16(const uint8_t *p)
{
	return p[0] | ((uint16_t)p[1] << 8);
}

void AX_CAN_PackMotion(uint8_t *p, const AX_CAN_Motion *m)
{
	put16(p, m->tilt);
	put16(p + 2, m->gyro);
	put16(p + 4, m->enc_a);
	put16(p + 6, m->enc_b);
}

void AX_CAN_UnpackMotion(const uint8_t *p, AX_CAN_Motion *m)
{
	m->tilt = (int16_t)get16(p);
	m->gyro = (int16_t)get16(p + 2);
	m->enc_a = (int16_t)get16(p + 4);
	m->enc_b = (int16_t)get16(p + 6);
}

void AX_CAN_PackMotors(uint8_t *p, const AX_CAN_Motors *m)
{
	put16(p, m->left);
	put16(p + 2, m->right);
	p[4] = m->armed | (m->fell << 1) | (m->test << 2);
	p[5] = p[6] = p[7] = 0;
}

void AX_CAN_UnpackMotors(const uint8_t *p, AX_CAN_Motors *m)
{
	m->left = (int16_t)get16(p);
	m->right = (int16_t)get16(p + 2);
	m->armed = p[4] & 1;
	m->fell = (p[4] >> 1) & 1;
	m->test = (p[4] >> 2) & 1;
}

void AX_CAN_PackPower(uint8_t *p, const AX_CAN_Power *m)
{
	put16(p, m->mv);
	put16(p + 2, m->ma_a);
	put16(p + 4, m->ma_b);
	p[6] = p[7] = 0;
}

void AX_CAN_UnpackPower(const uint8_t *p, AX_CAN_Power *m)
{
	m->mv = get16(p);
	m->ma_a = (int16_t)get16(p + 2);
	m->ma_b = (int16_t)get16(p + 4);
}

void AX_CAN_PackHeartbeat(uint8_t *p, const AX_CAN_Heartbeat *m)
{
	put16(p, (uint16_t)m->seconds);
	p[2] = (uint8_t)(m->seconds >> 16);
	p[3] = m->tec;
	p[4] = m->rec;
	p[5] = m->lec | (m->bus_off << 3);
	put16(p + 6, m->dropped);
}

void AX_CAN_UnpackHeartbeat(const uint8_t *p, AX_CAN_Heartbeat *m)
{
	m->seconds = get16(p) | ((uint32_t)p[2] << 16);
	m->tec = p[3];
	m->rec = p[4];
	m->lec = p[5] & 7;
	m->bus_off = (p[5] >> 3) & 1;
	m->dropped = get16(p + 6);
}

void AX_CAN_PackDrive(uint8_t *p, const AX_CAN_Drive *m)
{
	put16(p, m->forward);
	put16(p + 2, m->turn);
	p[4] = m->counter;
	p[5] = p[6] = p[7] = 0;
}

void AX_CAN_UnpackDrive(const uint8_t *p, AX_CAN_Drive *m)
{
	m->forward = (int16_t)get16(p);
	m->turn = (int16_t)get16(p + 2);
	m->counter = p[4];
}

uint8_t AX_CAN_BitTiming(uint32_t rate, AX_CAN_Timing *t)
{
	/* 14/18 = 77.8%, with the same split at all four bus rates. */
	const uint32_t clock = 36000000u / 18u;
	if (!rate || rate > 1000000u || clock % rate || clock / rate > 1024u)
		return 0;
	t->prescaler = clock / rate;
	t->bs1 = 13;
	t->bs2 = 4;
	return 1;
}

static volatile uint32_t ms, seconds, accepted_ms;
static volatile uint8_t own_forward, own_turn;
static volatile uint16_t overflow;

void AX_CAN_Tick1ms(volatile int16_t *vx, volatile int16_t *vw)
{
	static uint16_t subsecond;
	++ms;
	if (++subsecond == 1000)
	{
		subsecond = 0;
		++seconds;
	}
	if ((own_forward || own_turn) && ms - accepted_ms >= 200u)
	{
		if (own_forward) *vx = 0;
		if (own_turn) *vw = 0;
		own_forward = own_turn = 0;
	}
}

void AX_CAN_Release(uint8_t axes)
{
	if (axes & AX_CAN_FORWARD) own_forward = 0;
	if (axes & AX_CAN_TURN) own_turn = 0;
}

#define RX_COUNT 8u
static struct {
	uint32_t stamp;
	uint8_t data[8];
} rx[RX_COUNT];
static atomic_uint head, tail;
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "CAN queue needs lock-free indices");

void AX_CAN_Receive(const uint8_t *p, uint8_t dlc)
{
	unsigned h = atomic_load_explicit(&head, memory_order_relaxed);
	if (dlc != 8) return;
	if (h - atomic_load_explicit(&tail, memory_order_acquire) == RX_COUNT)
	{
		++overflow;
		return;
	}
	rx[h % RX_COUNT].stamp = ms;
	memcpy(rx[h % RX_COUNT].data, p, 8);
	atomic_store_explicit(&head, h + 1, memory_order_release);
}

void AX_CAN_Flush(void)
{
	atomic_store(&tail, atomic_load(&head));
}

void AX_CAN_Control(uint8_t allow, volatile int16_t *vx, volatile int16_t *vw)
{
	static uint8_t seen, last;
	unsigned end = atomic_load_explicit(&head, memory_order_acquire);
	unsigned i = atomic_load_explicit(&tail, memory_order_relaxed);

	/* Stop at this snapshot even if a faulty sender keeps filling FIFO0. */
	for (; i != end; ++i)
	{
		const uint8_t *p = rx[i % RX_COUNT].data;
		uint32_t stamp = rx[i % RX_COUNT].stamp;
		AX_CAN_Drive d;
		AX_CAN_UnpackDrive(p, &d);
		uint8_t delta = (uint8_t)(d.counter - last);
		if (!allow || p[5] || p[6] || p[7] || d.forward < -700 || d.forward > 700
			|| d.turn < -60 || d.turn > 60 || (seen && (!delta || delta >= 128))
			|| ms - stamp >= 200u)
			continue;

		seen = 1;
		last = d.counter;
		accepted_ms = stamp;
		*vx = d.forward;
		*vw = d.turn;
		own_forward = own_turn = 1;
	}
	atomic_store_explicit(&tail, end, memory_order_release);
}

static volatile AX_CAN_Motion latest_motion;
static volatile AX_CAN_Motors latest_motors;
static volatile uint32_t step;

void AX_CAN_Record(AX_CAN_Motion motion, AX_CAN_Motors motors)
{
	latest_motion = motion;
	latest_motors = motors;
	++step;
}

static uint16_t tx_dropped;

void AX_CAN_Send(uint16_t id, const uint8_t *p)
{
	/* Motion opens a new 20 ms batch. Abort anything still waiting from the last one. */
	uint8_t available = AX_CAN_PollTx(id == AX_CAN_MOTION, &tx_dropped);
	for (unsigned i = 0; i < 3; ++i)
	{
		if (available & (1u << i))
		{
			AX_CAN_StartTx(i, id, p);
			return;
		}
	}
	++tx_dropped;
}

void AX_CAN_GetStatus(AX_CAN_Heartbeat *m)
{
	AX_CAN_PollTx(0, &tx_dropped);
	m->seconds = seconds;
	m->dropped = tx_dropped + overflow;
	AX_CAN_ReadErrors(m);
}

void AX_CAN_SendState(void)
{
	uint8_t p[8];
	/* Retry once if the balance interrupt ran between the two copies. */
	for (unsigned attempt = 0; attempt < 2; ++attempt)
	{
		uint32_t before = step;
		AX_CAN_Motion motion = latest_motion;
		AX_CAN_Motors motors = latest_motors;
		if (step != before) continue;
		AX_CAN_PackMotion(p, &motion);
		AX_CAN_Send(AX_CAN_MOTION, p);
		AX_CAN_PackMotors(p, &motors);
		AX_CAN_Send(AX_CAN_MOTORS, p);
		return;
	}
	tx_dropped += 2;
}

void AX_CAN_SendPower(uint16_t mv, int16_t ma_a, int16_t ma_b)
{
	uint8_t p[8];
	AX_CAN_Power power = {mv, ma_a, ma_b};
	AX_CAN_PackPower(p, &power);
	AX_CAN_Send(AX_CAN_POWER, p);
}

void AX_CAN_SendHeartbeat(void)
{
	uint8_t p[8];
	AX_CAN_Heartbeat m;
	AX_CAN_GetStatus(&m);
	AX_CAN_PackHeartbeat(p, &m);
	AX_CAN_Send(AX_CAN_HEARTBEAT, p);
}
#endif
