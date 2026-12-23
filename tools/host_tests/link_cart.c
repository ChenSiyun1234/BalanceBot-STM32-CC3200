/* The cart's end of the Bluetooth link on a PC: the real ax_link.c, ax_control.c and ax_robot.c on a
 * stand-in serial port. test_cart_link.py builds it as a shared library and talks to it.
 */
#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>

typedef uint32_t TickType_t;
#define taskENTER_CRITICAL() ((void)0)
#define taskEXIT_CRITICAL()  ((void)0)
TickType_t xTaskGetTickCount(void);
extern volatile uint8_t ax_uart2_errors;
uint8_t AX_UART2_GetCmd(void);
uint16_t AX_UART2_Room(void);
void AX_UART2_Write(const void *data, uint16_t len);
void AX_UART2_Send(void);
void AX_UART2_SetBaud(uint32_t baud);
void AX_Delayms(uint16_t ms);
void OLED_Clear(void);
void OLED_ShowString(uint8_t line, uint8_t column, char *text);
void OLED_ShowNum(uint8_t line, uint8_t column, uint32_t number, uint8_t length);

#include "ax_robot.c"
#include "ax_control.c"
#include "ax_link.c"

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

uint16_t flash_page[512];
volatile uint8_t ax_uart2_errors, ax_log_state = LOG_RECORDING;
volatile char ax_sysid_request;
volatile int16_t ax_sysid_test = 1;
API uint32_t cart_baud = AX_BT_BAUD, cart_ms;
API uint32_t flash_left, flash_dropped = 3;
API char oled[5][17];
static uint8_t rx[128], rx_head, rx_tail, tx[2][224], half, avoiding;
static uint16_t queued, sending;
static double sent;                         /* bytes of the other half already on the wire */
static uint16_t seq, tail_seq;
API uint16_t samples_lost;
static jmp_buf power_cycle;

TickType_t xTaskGetTickCount(void) { return cart_ms; }
uint8_t AX_AVOID_IsActive(void) { return avoiding; }
void AX_AVOID_Toggle(void) { avoiding = !avoiding; }

/* What the DMA and the USART do on the cart. The other side reads out one byte per character time. */
uint16_t AX_UART2_Room(void) { return sizeof tx[0] - queued; }
void AX_UART2_Write(const void *data, uint16_t len)
{
	if (len > AX_UART2_Room()) return;
	memcpy(tx[half] + queued, data, len);
	queued += len;
}
void AX_UART2_Send(void)
{
	if (!queued || sending) return;
	sending = queued;
	sent = queued = 0;
	half ^= 1;
}
void AX_UART2_SetBaud(uint32_t baud)
{
	cart_baud = baud;
	queued = sending = 0;
	rx_tail = rx_head;
	ax_uart2_errors = 0;
}
uint8_t AX_UART2_GetCmd(void)
{
	uint8_t c;
	if (rx_head == rx_tail) return 0;
	c = rx[rx_tail];
	rx_tail = (rx_tail + 1) % sizeof rx;
	return c;
}

/* The filter of USART2_IRQHandler. */
API void receive(uint8_t c, int framing_error)
{
	uint8_t next = (rx_head + 1) % sizeof rx;
	if (framing_error)
	{
		if (ax_uart2_errors < 255) ++ax_uart2_errors;
		return;
	}
	if (!c || c & 0x80 || next == rx_tail) return;
	rx[rx_head] = c;
	rx_head = next;
}

/* Bytes that left the cart during this many seconds. */
API int transmit(double seconds, uint8_t *out)
{
	int first = (int)sent, last;
	if (!sending) return 0;
	sent += seconds * cart_baud / 10;
	if (sent > sending) sent = sending;
	last = (int)sent;
	memcpy(out, tx[half ^ 1] + first, last - first);
	if (last == sending) sending = 0;
	return last - first;
}

/* Four control steps every 20 ms, numbered so that a gap shows. */
uint8_t AX_SYSID_Take(AX_SYSID_Sample *s)
{
	if (seq == tail_seq) return 0;
	*s = (AX_SYSID_Sample){ .seq = tail_seq, .tilt = -tail_seq, .gyro = 1000, .enc_a = -1, .enc_b = 2,
	                        .pwm_l = -3600, .pwm_r = 3600, .flags = 35, .vx = -250, .vw = 60 };
	++tail_seq;
	return 1;
}
uint16_t AX_SYSID_Dropped(void) { return samples_lost; }
void AX_SYSID_PrintSamples(void) { tail_seq = seq; }

/* A recorder holding two sessions, with an empty sector after every fifth record. */
static uint32_t read_index;
int AX_LOG_Next(uint32_t *session, void *record)
{
	static uint8_t gap;
	if (read_index == flash_left) return AX_LOG_IDLE;
	if (read_index % 5 == 4 && (gap = !gap)) return AX_LOG_PENDING;
	*session = read_index < flash_left / 2 ? 7 : 8;
	*(AX_SYSID_Sample *)record = (AX_SYSID_Sample){ .seq = read_index * 3, .tilt = read_index };
	++read_index;
	return AX_LOG_RECORD;
}
uint32_t AX_LOG_Dropped(void) { return flash_dropped; }

API void tick(void)
{
	cart_ms += 20;
	seq += 4;
	if ((uint16_t)(seq - tail_seq) > 128)
	{
		samples_lost += (uint16_t)(seq - tail_seq) - 128;
		tail_seq = seq - 128;
	}
	if (ax_log_state == LOG_READ_REQUEST)       /* Heartbeat_Task */
	{
		read_index = 0;
		ax_log_state = LOG_DUMPING;
	}
	AX_CTL_Cmd();
	if (ax_log_state != LOG_DUMPING && !AX_LINK_TakesLog()) AX_SYSID_PrintSamples();
	AX_LINK_Tick(7400);
}

/* The cart comes out of a reset at this rate. */
API void restart(uint32_t rate)
{
	if (rate) ax_bt_baud = rate;
	else AX_CFG_Load();                         /* or at the one it has saved */
	AX_UART2_SetBaud(ax_bt_baud);
	state_hz = log_mode = open = 0;
	quiet = QUIET_TICKS;
}

API void store(int slot, int value) { flash_page[slot] = (uint16_t)value; }

/* Python answers as the module while the setup waits. */
static void (*module)(void);
void AX_Delayms(uint16_t ms) { cart_ms += ms; module(); }
void OLED_Clear(void) { memset(oled, ' ', sizeof oled); }
void OLED_ShowString(uint8_t line, uint8_t column, char *text)
{
	memcpy(oled[line] + column - 1, text, strlen(text));
	if (line == 4) longjmp(power_cycle, 1);     /* the cart stays here until it is switched off */
}
void OLED_ShowNum(uint8_t line, uint8_t column, uint32_t number, uint8_t length)
{
	char text[12];
	sprintf(text, "%0*u", length, (unsigned)number);
	OLED_ShowString(line, column, text);
}
API int setup_module(void (*step)(void))
{
	module = step;
	if (setjmp(power_cycle)) return 1;
	AX_LINK_SetupModule();
	return 0;
}

API int get(const char *name)
{
	return !strcmp(name, "vKp") ? ax_velocity_kp : !strcmp(name, "mid") ? ax_middle_angle
	     : !strcmp(name, "vSign") ? ax_vel_sign : !strcmp(name, "vx") ? ax_robot_vx
	     : !strcmp(name, "test") ? ax_sysid_test
	     : !strcmp(name, "saved_rate") ? flash_page[10] : !strcmp(name, "saved_magic") ? flash_page[0]
	     : !strcmp(name, "log_state") ? ax_log_state : !strcmp(name, "saved_vKp") ? (int16_t)flash_page[3] : -1;
}
