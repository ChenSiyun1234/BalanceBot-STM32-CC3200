/* ax_link.c - two-way Bluetooth link, see ax_link.h. Everything here runs in Control_Task,
 * apart from AX_LINK_SetupModule, which runs before the scheduler.
 */
#include "ax_robot.h"
#include "ax_link.h"

#if AX_BT_LINK
#include "ax_avoid.h"
#include "ax_sysid.h"

#define FAST_BAUD    115200
#define RECORD_LINE  34u    /* 'S', 27 of base64, '*', CRC, newline */
#define REPLY_ROOM   40u    /* kept free of samples so that an answer fits */
#define QUIET_TICKS  250u   /* 5 s */

typedef struct
{
	const char *name;
	void *at;
	uint8_t bytes;
	int16_t min, max;
} Param;

static int16_t state_hz, log_mode;

/* The gain limits are the ones the +/- keys use. */
static const Param params[] = {
	{ "bKp",    &ax_balance_kp,      2, 0, 9999 },
	{ "bKd",    &ax_balance_kd,      2, 0, 999 },
	{ "vKp",    &ax_velocity_kp,     2, 0, 20000 },
	{ "vKi",    &ax_velocity_ki,     2, 0, 20000 },
	{ "tKp",    &ax_turn_kp,         2, 0, 20000 },
	{ "tKd",    &ax_turn_kd,         2, 0, 20000 },
	{ "dead",   &ax_deadzone,        2, 0, 2000 },
	{ "mid",    &ax_middle_angle,    2, -1000, 1000 },
	{ "vOn",    &ax_velocity_enable, 1, 0, 1 },
	{ "tOn",    &ax_turn_enable,     1, 0, 1 },
	{ "vSign",  &ax_vel_sign,        1, -1, 1 },
	{ "midcal", &ax_midcal_enable,   1, 0, 1 },
#if AX_CMD_SHAPE
	{ "shape",  &ax_cmd_shape,       2, 0, 1 },
	{ "accel",  &ax_cmd_accel,       2, 0, 5000 },
	{ "tau",    &ax_cmd_tau_ms,      2, 0, 1000 },
	{ "ffA",    &ax_ff_accel,        2, -10000, 10000 },
	{ "ffV",    &ax_ff_vel,          2, -10000, 10000 },
#endif
#if AX_SYSID_EXCITE
	{ "test",   (void *)&ax_sysid_test, 2, 0, 1 },
#endif
	{ "state",  &state_hz,           2, 0, 50 },
	{ "log",    &log_mode,           2, 0, AX_USE_FLASH ? 2 : AX_SYSID_LOG },
};
#define PARAMS  (sizeof params / sizeof *params)

static char request[32];
static uint8_t used, open, age;       /* request being received, age in ticks */
static uint8_t quiet = QUIET_TICKS;   /* ticks since the last good request */
static uint8_t list = 255;            /* next parameter of a listing */

static uint16_t crc16(const char *text, unsigned n)
{
	uint16_t crc = 0xFFFF;
	while (n--)
	{
		crc ^= (uint16_t)((uint8_t)*text++ << 8);
		for (int i = 0; i < 8; ++i)
			crc = (uint16_t)(crc << 1 ^ (crc & 0x8000 ? 0x1021 : 0));
	}
	return crc;
}

/* line needs room for the CRC as well: six characters and the terminator. */
static void send(char *line)
{
	unsigned n = strlen(line);
	n += sprintf(line + n, "*%04X\n", crc16(line, n));
	AX_UART2_Write(line, n);
}

static void send_record(char kind, const void *record, unsigned n)
{
	static const char digit[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
	const uint8_t *in = record;
	char line[48], *out = line;
	uint32_t bits = 0;
	unsigned left = 0;

	*out++ = kind;
	while (n--)
	{
		bits = bits << 8 | *in++;
		for (left += 8; left >= 6; left -= 6)
			*out++ = digit[bits >> (left - 6) & 63];
	}
	if (left) *out++ = digit[bits << (6 - left) & 63];
	*out = 0;
	send(line);
}

static void send_param(const Param *p)
{
	char line[48];
	int value = p->bytes == 1 ? *(int8_t *)p->at : *(int16_t *)p->at;
	sprintf(line, "P %s %d %d %d", p->name, value, p->min, p->max);
	send(line);
}

static void refuse(const char *name, const char *why)
{
	char line[48];
	sprintf(line, "E %.12s %s", name, why);
	send(line);
}

static void answer(void)
{
	char *name = request + 1, *equals;
	char crc[8];
	const Param *p = params;

	if (used < 6) return;
	sprintf(crc, "*%04X", crc16(request, used - 5u));
	if (memcmp(request + used - 5, crc, 5))
	{
		refuse("?", "crc");
		return;
	}
	request[used - 5] = 0;
	quiet = 0;
	ax_uart2_errors = 0;

	if (!strcmp(name, "?"))
	{
		list = 0;
		return;
	}
	equals = strchr(name, '=');
	if (equals) *equals = 0;
	while (strcmp(p->name, name))
		if (++p == params + PARAMS)
		{
			refuse(name, "unknown");
			return;
		}
	if (equals)
	{
		char *end;
		long value = strtol(equals + 1, &end, 10);
		if (end == equals + 1 || *end || value < p->min || value > p->max
		    || (p->at == &ax_vel_sign && !value))
		{
			refuse(name, "range");
			return;
		}
		if (p->bytes == 1) *(int8_t *)p->at = (int8_t)value;
		else *(int16_t *)p->at = (int16_t)value;
	}
	send_param(p);
}

uint8_t AX_LINK_Byte(uint8_t c)
{
	if (c == '$')
	{
		open = 1;
		used = age = 0;
	}
	else if (!open) return ax_uart2_errors && c != 'S' && c != 's';   /* a letter in a burst of errors is noise */

	if (c == '\n')
	{
		open = 0;
		answer();
	}
	else if (used < sizeof request) request[used++] = (char)c;   /* an overlong line fails its CRC */
	return 1;
}

static void send_state(uint16_t vin_mv)
{
	AX_LINK_State s = { .vin_mv = vin_mv, .mid = ax_middle_angle, .vx = ax_robot_vx, .vw = ax_robot_vw,
	                    .distance = ax_ultra_distance };
	double left, right;

	taskENTER_CRITICAL();   /* keep the numbers of one control step together */
	s.tilt = ax_balance_angle;
	s.gyro = ax_balance_gyro;
	s.pwm_l = ax_pwm_l;
	s.pwm_r = ax_pwm_r;
	left = ax_wheel_vel_l;
	right = ax_wheel_vel_r;
	taskEXIT_CRITICAL();
	s.ms = (uint16_t)xTaskGetTickCount();
	s.vel_l = (int16_t)(left * 1000);
	s.vel_r = (int16_t)(right * 1000);
	s.flags = (ax_robot_move_enable ? AX_LINK_ARMED : 0) | (ax_velocity_enable ? AX_LINK_VELOCITY : 0)
	        | (ax_turn_enable ? AX_LINK_TURN : 0) | (ax_midcal_enable ? AX_LINK_MIDCAL : 0)
	        | (AX_AVOID_IsActive() ? AX_LINK_AVOIDING : 0) | (uint16_t)(g_cfg_state << AX_LINK_CONFIG);
#if AX_CMD_SHAPE
	if (ax_cmd_shape) s.flags |= AX_LINK_SHAPING;
#endif
#if AX_USE_FLASH
	s.flags |= (uint16_t)(ax_log_state << AX_LINK_RECORDER);
#endif
#if AX_SYSID_LOG
	s.dropped = AX_SYSID_Dropped();
#endif
	send_record('T', &s, sizeof s);
}

uint8_t AX_LINK_TakesLog(void) { return log_mode == 1; }

#if AX_USE_FLASH
static uint8_t fetching;

uint8_t AX_LINK_Fetching(void) { return fetching; }

/* Same handover as the K key: Heartbeat drains the recorder, then this task reads it. */
static void fetch(void)
{
	static uint32_t records, last_session;
	AX_SYSID_Sample s;
	uint32_t session;

	if (!fetching)
	{
		if (log_mode != 2 || ax_log_state != LOG_RECORDING) return;
		records = 0;
		fetching = 1;
		ax_log_state = LOG_READ_REQUEST;
		return;
	}
	if (ax_log_state == LOG_DUMPING && log_mode == 2)
	{
		/* 20 more for a session line. The fast rate empties the buffer every tick, so answers have room.
		   Empty sectors are skipped without sending anything, all 2048 of them in under a second. */
		unsigned room = RECORD_LINE + 20 + (ax_bt_baud == FAST_BAUD ? 0 : REPLY_ROOM);
		for (unsigned reads = 0; reads < 48 && AX_UART2_Room() >= room; ++reads)
		{
			char line[32];
			int rc = AX_LOG_Next(&session, &s);
			if (rc == AX_LOG_PENDING) continue;
			if (rc != AX_LOG_RECORD)
			{
				sprintf(line, "L %lu %lu", (unsigned long)records, (unsigned long)AX_LOG_Dropped());
				send(line);
				ax_log_state = rc < 0 ? LOG_OFF : LOG_RECORDING;
				log_mode = fetching = 0;
				return;
			}
			if (!records || session != last_session)
			{
				sprintf(line, "F %lu", (unsigned long)session);
				send(line);
				last_session = session;
			}
			send_record('S', &s, sizeof s);
			++records;
		}
		return;
	}
	if (ax_log_state == LOG_DUMPING) ax_log_state = LOG_RECORDING;   /* stopped by the PC */
	else if (ax_log_state == LOG_READ_REQUEST) return;
	log_mode = fetching = 0;
}
#else
uint8_t AX_LINK_Fetching(void) { return 0; }
#endif

void AX_LINK_Tick(uint16_t vin_mv)
{
	static uint8_t wait, seen, calm;

	if (open && ++age > 10) open = 0;   /* half a request, 200 ms old */
	if (quiet < 255) ++quiet;
	if (quiet == QUIET_TICKS) state_hz = log_mode = 0;

	/* The wrong rate shows up as framing errors. Try the other one after a burst of them, unless the
	   link was just working. */
	if (ax_uart2_errors != seen)
	{
		seen = ax_uart2_errors;
		calm = 0;
	}
	else if (++calm == 50) seen = calm = ax_uart2_errors = 0;
	if (ax_uart2_errors >= 4 && quiet > 50)
	{
		ax_bt_baud = ax_bt_baud != AX_BT_BAUD ? AX_BT_BAUD : AX_BT_BAUD == FAST_BAUD ? 9600 : FAST_BAUD;
		AX_UART2_SetBaud(ax_bt_baud);
		ax_uart2_errors = 1;   /* the rest of a request may still arrive, without its '$' */
		open = 0;
	}

	while (list <= PARAMS && AX_UART2_Room() >= 64)
	{
		if (list < PARAMS) send_param(&params[list]);
		else
		{
			char line[64];
			sprintf(line, "I link=1 board=%d baud=%lu hz=%d cfg=%d flash=%d", AX_BOARD,
			        (unsigned long)ax_bt_baud, PID_RATE, g_cfg_state, AX_USE_FLASH);
			send(line);
		}
		++list;
	}
	if (state_hz && ++wait >= 50 / state_hz && AX_UART2_Room() >= 48 + REPLY_ROOM)
	{
		wait = 0;
		send_state(vin_mv);
	}
#if AX_SYSID_LOG
	AX_SYSID_Sample s;
	while (log_mode == 1 && AX_UART2_Room() >= RECORD_LINE + REPLY_ROOM && AX_SYSID_Take(&s))
		send_record('S', &s, sizeof s);
#endif
#if AX_USE_FLASH
	fetch();
#endif
	AX_UART2_Send();
}

/* Send one AT command and wait for its OK. reply keeps everything the module said. */
static uint8_t at(const char *command, char *reply, unsigned size)
{
	unsigned n = 0;
	uint8_t c;

	AX_UART2_Write(command, strlen(command));
	AX_UART2_Send();
	memset(reply, 0, size);
	for (int ms = 0; ms < 100; ++ms)
	{
		AX_Delayms(1);
		while ((c = AX_UART2_GetCmd()) != 0)
			if (n < size - 1) reply[n++] = (char)c;
		if (strstr(reply, "OK\r\n")) return 1;
	}
	return 0;
}

void AX_LINK_SetupModule(void)
{
	char reply[48], command[32], *rate;
	uint32_t next = FAST_BAUD;
	uint8_t ok = 0;

	AX_UART2_SetBaud(38400);   /* the module's rate in AT mode, whatever its data rate */
	for (int i = 0; i < 3 && !ok; ++i)
		ok = at("AT\r\n", reply, sizeof reply);
	if (!ok)
	{
		AX_UART2_SetBaud(ax_bt_baud);
		return;
	}
	at("AT+UART?\r\n", reply, sizeof reply);
	rate = strstr(reply, "UART:");
	if (rate && strtol(rate + 5, NULL, 10) == FAST_BAUD) next = 9600;
	sprintf(command, "AT+UART=%lu,0,0\r\n", (unsigned long)next);
	ok = at(command, reply, sizeof reply);
	if (ok) AX_CFG_SaveBaud(next);

	OLED_Clear();
	OLED_ShowString(1, 1, ok ? "HC-05 is now at " : "HC-05 refused   ");
	OLED_ShowNum(2, 1, next, 6);
	OLED_ShowString(2, 8, "baud");
	OLED_ShowString(3, 1, "Switch off, then");
	OLED_ShowString(4, 1, "on, no button.  ");
	while (1) { }
}
#endif
